"""
Django database backend for Turso (libSQL), built on Django's SQLite backend.

Turso speaks SQLite's SQL dialect, so Django's SQLite backend does almost everything. This module bridges
the differences of Turso's Python driver (``libsql``) from the stdlib ``sqlite3`` module:

* no Python functions on the connection: date/time SQL is native instead (see ``operations.py``);
* only ``?`` placeholders and plain values: parameters are converted and adapted here;
* errors are raised as ``ValueError``: they are re-raised as the DB-API exceptions Django expects;
* the connection always autocommits: ``atomic()`` opens transactions with an explicit BEGIN, as on SQLite.

Configure with ``ENGINE: "config.turso_backend"``, ``NAME`` set to the ``libsql://`` URL (or a local file
path) and ``OPTIONS: {"auth_token": ...}``; other driver arguments (``timeout``) also go in OPTIONS.

Remote mode costs several network round trips per query. With ``OPTIONS["replica_dir"]`` set, each connection
instead keeps an embedded replica in that directory: reads are local, writes are forwarded to Turso, and the
replica syncs at the start of a request when another connection has written since its last sync, so their
changes are visible. Writes touch a marker file in the replica directory (every worker process on the server
shares it); a sync costs a network round trip during which the driver holds the whole process, so requests
that follow only reads skip it. Writes from elsewhere (another server, a script) show within ``SYNC_EVERY``.
"""
import datetime
import decimal
import logging
import os
import re
import sqlite3
import threading
import time
import uuid
from collections.abc import Mapping

import libsql
from django.core.exceptions import ImproperlyConfigured
from django.core.signals import request_started
from django.db.backends.sqlite3 import base as sqlite_base
from django.utils.asyncio import async_unsafe

from .operations import DatabaseOperations

logger = logging.getLogger(__name__)


class Database:
    """Module-like namespace: libsql's connect() plus the exception classes Django maps errors from."""

    Warning = sqlite3.Warning
    Error = sqlite3.Error
    InterfaceError = sqlite3.InterfaceError
    DatabaseError = sqlite3.DatabaseError
    DataError = sqlite3.DataError
    OperationalError = sqlite3.OperationalError
    IntegrityError = sqlite3.IntegrityError
    InternalError = sqlite3.InternalError
    ProgrammingError = sqlite3.ProgrammingError
    NotSupportedError = sqlite3.NotSupportedError
    sqlite_version_info = libsql.sqlite_version_info
    connect = staticmethod(libsql.connect)


_DRIVER_ERRORS = (ValueError, libsql.Error)


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except _DRIVER_ERRORS as exc:
        message = str(exc)
        if "constraint failed" in message:  # UNIQUE / NOT NULL / FOREIGN KEY / CHECK / PRIMARY KEY
            cls = Database.IntegrityError
        elif "parameter" in message.lower():
            cls = Database.InterfaceError
        else:
            cls = Database.OperationalError
        raise cls(message) from exc


_EXACT_INT = 2**53  # the driver passes integers through a float; larger ones go as text (integer affinity restores them)


def adapt(value):
    """A query parameter in a type the driver accepts, stored the way Django's SQLite backend stores it."""
    if value is None or isinstance(value, (str, float, bytes)):
        return value
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value if -_EXACT_INT <= value <= _EXACT_INT else str(value)
    if isinstance(value, datetime.datetime):
        return value.isoformat(" ")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, (memoryview, bytearray)):
        return bytes(value)
    if isinstance(value, uuid.UUID):
        return value.hex
    return value


_FORMAT = re.compile(r"(?<!%)%s")
_PYFORMAT = re.compile(r"(?<!%)%\((\w+)\)s")


def _convert(query, params):
    """Django's "format"/"pyformat" placeholders -> "?" with positional values."""
    if isinstance(params, Mapping):
        names = []
        query = _PYFORMAT.sub(lambda m: names.append(m.group(1)) or "?", query)
        params = [params[name] for name in names]
    else:
        query = _FORMAT.sub("?", query)
    return query.replace("%%", "%"), tuple(adapt(v) for v in params)


SYNC_EVERY = 30  # seconds: the longest a replica goes without a sync, for writes the marker can't see
WRITE_MARKER = ".last-write"
_READS = ("SELECT", "PRAGMA", "EXPLAIN", "BEGIN", "SAVEPOINT", "RELEASE", "ROLLBACK")


def _writes(query):
    return not query.lstrip().upper().startswith(_READS)


class CursorWrapper:
    def __init__(self, cursor, on_write=None):
        self.cursor = cursor
        self.on_write = on_write

    def execute(self, query, params=None):
        if params is None:
            _call(self.cursor.execute, query)
        else:
            _call(self.cursor.execute, *_convert(query, params))
        if self.on_write and _writes(query):
            self.on_write()
        return self

    def executemany(self, query, param_list):
        converted = [_convert(query, params) for params in param_list]
        if converted:
            _call(self.cursor.executemany, converted[0][0], [values for _, values in converted])
            if self.on_write:
                self.on_write()
        return self

    def __iter__(self):
        return iter(self.cursor.fetchone, None)

    def __getattr__(self, name):
        return getattr(self.cursor, name)


class Connection:
    def __init__(self, connection, on_write=None):
        self.connection = connection
        self.on_write = on_write

    def cursor(self):
        return CursorWrapper(_call(self.connection.cursor), self.on_write)

    def execute(self, query, params=None):
        return self.cursor().execute(query, params)

    # atomic() opens a transaction with an SQL BEGIN, which an embedded replica sends to Turso; the driver's
    # commit() decides from the local copy whether one is open, so it can skip the COMMIT and leave the rows
    # uncommitted on the server. End it the same way it began.
    def commit(self):
        self._end("COMMIT")
        if self.on_write:
            self.on_write()

    def rollback(self):
        self._end("ROLLBACK")

    def _end(self, statement):
        try:
            _call(self.connection.execute, statement)
        except Database.Error as exc:
            if "no transaction" not in str(exc).lower():
                raise

    def __getattr__(self, name):
        return getattr(self.connection, name)


class DatabaseWrapper(sqlite_base.DatabaseWrapper):
    # vendor stays "sqlite" so Django keeps generating SQLite SQL (as_sqlite() methods, feature checks).
    display_name = "Turso (libSQL)"
    Database = Database
    ops_class = DatabaseOperations

    @property
    def is_replica(self):
        return bool(self.settings_dict["OPTIONS"].get("replica_dir"))

    @property
    def is_remote(self):
        """Talks to a Turso server, directly or through an embedded replica."""
        return self.is_replica or str(self.settings_dict["NAME"]).startswith(
            ("libsql://", "https://", "http://", "wss://", "ws://"))

    def get_connection_params(self):
        settings_dict = self.settings_dict
        if not settings_dict["NAME"]:
            raise ImproperlyConfigured("settings.DATABASES is improperly configured. Please supply the NAME value.")
        options = dict(settings_dict["OPTIONS"])
        mode = options.pop("transaction_mode", None)
        if mode is not None and mode.upper() not in self.transaction_modes:
            raise ImproperlyConfigured(f"Unknown transaction_mode {mode!r}.")
        self.transaction_mode = mode.upper() if mode else None
        self.init_commands = options.pop("init_command", "").split(";")
        database = str(settings_dict["NAME"])
        replica_dir = options.pop("replica_dir", None)
        if replica_dir:
            # One replica file per process and thread: a replica must not be shared between connections.
            os.makedirs(replica_dir, exist_ok=True)
            options["sync_url"] = database
            database = os.path.join(replica_dir, f"{self.alias}-{os.getpid()}-{threading.get_ident()}.db")
        return {"database": database, "isolation_level": None, "_check_same_thread": False, **options}

    @property
    def write_marker(self):
        return os.path.join(self.settings_dict["OPTIONS"]["replica_dir"], WRITE_MARKER)

    def mark_write(self):
        """Tell the other connections on this server that the database changed."""
        try:
            with open(self.write_marker, "a"):
                os.utime(self.write_marker, None)
        except OSError:
            logger.warning("Could not touch the Turso write marker; other workers sync on their timer.")

    @async_unsafe
    def get_new_connection(self, conn_params):
        conn = Connection(_call(Database.connect, **conn_params), self.mark_write if self.is_replica else None)
        if self.is_replica:
            self._sync(conn)
        conn.execute("PRAGMA foreign_keys = ON")
        if not self.is_remote:  # a Turso server rejects this PRAGMA; it already behaves as OFF
            conn.execute("PRAGMA legacy_alter_table = OFF")
        for init_command in self.init_commands:
            if init_command := init_command.strip():
                conn.execute(init_command)
        return conn

    def create_cursor(self, name=None):
        return self.connection.cursor()

    def _set_autocommit(self, autocommit):
        """The driver always autocommits; atomic() starts transactions with an explicit BEGIN."""

    def disable_constraint_checking(self):
        # Django's SQLite schema editor turns foreign keys off for each migration and refuses to run when they stay
        # on. Through Turso they can stay on: after a migration's COMMIT, the next migration's PRAGMA foreign_keys
        # = OFF did not take ("SQLite schema editor cannot be used while foreign key constraint checks are
        # enabled"). Django's SQLite foreign keys are DEFERRABLE INITIALLY DEFERRED, checked only at COMMIT when a
        # migration's changes are complete, so migrations are safe with them on.
        return super().disable_constraint_checking() or self.is_remote

    def is_usable(self):
        try:
            self.connection.execute("SELECT 1")
        except Database.Error:
            return False
        return True

    def _sync(self, conn):
        # A write that lands during the sync makes the next request sync again. File times are only accurate to a
        # clock tick (a few ms on Linux), hence the margin.
        started = time.time_ns() - 50_000_000
        _call(conn.connection.sync)
        self._synced_ns, self._synced_at = started, time.monotonic()

    def needs_sync(self):
        if time.monotonic() - getattr(self, "_synced_at", 0) >= SYNC_EVERY:
            return True
        try:
            return os.stat(self.write_marker).st_mtime_ns >= self._synced_ns
        except OSError:  # no write on this server yet
            return False

    def sync_replica(self, force=False):
        """Pull changes made through other connections into this connection's replica, when there are any."""
        if not self.is_replica or self.in_atomic_block:
            return
        if force:
            self.ensure_connection()
        if self.connection is not None and (force or self.needs_sync()):
            self._sync(self.connection)


def _sync_replicas(sender, environ=None, **kwargs):
    from django.conf import settings
    from django.db import connections

    path = (environ or {}).get("PATH_INFO", "")
    if path.startswith(settings.STATIC_URL) or path == "/healthz":
        return
    for conn in connections.all(initialized_only=True):
        if isinstance(conn, DatabaseWrapper):
            try:
                conn.sync_replica()
            except Database.Error:
                logger.warning("Turso replica sync failed; this request may see slightly old data.", exc_info=True)


request_started.connect(_sync_replicas)
