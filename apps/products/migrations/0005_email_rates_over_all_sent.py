from django.db import migrations, models

# Added with a plain ADD COLUMN, not Django's SQLite table rebuild (see 0002_emails_sent_elsewhere).
TABLE, COLUMN = "products_product", "email_rates_over_all_sent"


def add_column(apps, schema_editor):
    conn = schema_editor.connection
    with conn.cursor() as cursor:
        columns = {c.name for c in conn.introspection.get_table_description(cursor, TABLE)}
    if COLUMN not in columns:
        schema_editor.execute(f"ALTER TABLE {TABLE} ADD COLUMN {COLUMN} boolean DEFAULT false NOT NULL")


def drop_column(apps, schema_editor):
    schema_editor.execute(f"ALTER TABLE {TABLE} DROP COLUMN {COLUMN}")


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0004_ricroot_without_investor_meetings"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(add_column, drop_column)],
            state_operations=[
                migrations.AddField(
                    model_name="product",
                    name=COLUMN,
                    field=models.BooleanField(default=False, help_text="Divide opens and clicks by every email sent, including those from other tools (which have no open tracking). Off: only by the emails the email system tracked.", verbose_name="Open / click rate over all sent emails"),
                ),
            ],
        ),
    ]
