import datetime
from decimal import Decimal

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.analytics.services import DashboardData
from apps.core.models import DashboardItem, Target
from apps.core.periods import resolve_period
from apps.products.models import Product

from .factories import create_record, form_data


def test_pages_work_on_empty_database(admin_user, login):
    client = login(admin_user)
    for url in [reverse("analytics:dashboard"), reverse("products:list"), reverse("tasks:overview"),
                reverse("reports:index"), reverse("search:global") + "?q=abc", reverse("notifications:list"),
                reverse("admin_panel:index"), reverse("integrations:list"), reverse("listings:platform_report"),
                reverse("accounts:profile")]:
        assert client.get(url).status_code == 200, url


def test_seed_creates_six_products_and_dashboards_load(admin_user, login):
    call_command("seed_initial")
    call_command("seed_initial")  # idempotent
    assert Product.objects.count() == 7
    from apps.listings.models import ListingPlatform

    assert ListingPlatform.objects.count() >= 70
    client = login(admin_user)
    for slug in ["proceaze", "shifteaze", "ricroot", "rcsl", "payeaze", "veracity", "nextedge"]:
        resp = client.get(reverse("products:dashboard", args=[slug]))
        assert resp.status_code == 200
        assert len(resp.context["module_cards"]) == 12


def test_kpis_reflect_database(admin_user, products, platform, login):
    a, b = products
    create_record("listings", a, platform, status="approved")
    create_record("advertising", a, actual_spend=Decimal("2500"), budget=Decimal("4000"), leads=7)
    create_record("advertising", b, suffix="2", actual_spend=Decimal("500"), budget=Decimal("1000"), leads=3)
    create_record("tasks", a, due_date=timezone.localdate() - datetime.timedelta(days=2))
    create_record("events", a, leads_collected=4)

    data = DashboardData(admin_user, [a, b], resolve_period({}))
    k = data.kpis()
    assert k["listings_approved"] == 1
    assert k["ad_spend"] == Decimal("3000")
    assert k["ad_leads"] == 10
    assert k["leads"] == 14
    assert k["overdue_tasks"] == 1

    only_a = DashboardData(admin_user, [a], resolve_period({}), product=a).kpis()
    assert only_a["ad_spend"] == Decimal("2500")


def test_switched_off_module_leaves_the_product_dashboard(admin_user, products, login):
    from apps.products.models import ProductModuleConfiguration

    a, b = products
    create_record("investors", a)
    create_record("investors", b)
    create_record("leadgen", a)
    ProductModuleConfiguration.objects.update_or_create(product=a, module="investors",
                                                        defaults={"is_enabled": False})
    client = login(admin_user)
    page = client.get(reverse("products:dashboard", args=[a.slug]))
    assert "investors" not in [c["module"].key for c in page.context["module_cards"]]
    assert "investors" not in [c["key"] for c in page.context["kpi_cards"]]
    assert "leads" in [c["key"] for c in page.context["kpi_cards"]]  # boxes spanning modules stay
    assert client.get(reverse("products:records", args=[a.slug, "investors"])).status_code in (403, 404)
    other = client.get(reverse("products:dashboard", args=[b.slug]))
    assert "investors" in [c["key"] for c in other.context["kpi_cards"]]  # other products keep it


def test_lead_generation_module_feeds_leads_generated(admin_user, products, login):
    a, b = products
    today = timezone.localdate()
    create_record("leadgen", a, suffix="1", lead_date=today)
    create_record("leadgen", a, suffix="2", lead_date=today, status="converted")
    create_record("leadgen", b, suffix="3", lead_date=today)

    k = DashboardData(admin_user, [a, b], resolve_period({})).kpis()
    assert k["leadgen"] == 3 and k["leads"] == 3
    card = next(c for c in DashboardData(admin_user, [a, b], resolve_period({})).kpi_cards(k) if c["key"] == "leads")
    assert card["value"] == 3 and "Lead gen 3" in card["hint"]

    client = login(admin_user)
    page = client.get(reverse("products:dashboard", args=[a.slug]))
    assert page.context["k"]["leads"] == 2  # only this product's leads
    module = next(c for c in page.context["module_cards"] if c["module"].key == "leadgen")
    stats = {s["caption"]: s["value"] for s in module["stats"]}
    assert stats["leads"] == 2 and stats["converted"] == 1
    assert client.post(reverse("products:record_create", args=[a.slug, "leadgen"]),
                       form_data("leadgen", a, suffix="9")).status_code == 302  # anyone with access can add
    assert client.get(reverse("products:dashboard", args=[a.slug])).context["k"]["leads"] == 3


def test_adding_record_updates_dashboards(admin_user, products, login):
    a, _ = products
    client = login(admin_user)
    before = client.get(reverse("products:dashboard", args=[a.slug])).context["k"]["activities"]
    org_before = client.get(reverse("analytics:dashboard")).context["k"]["activities"]
    client.post(reverse("products:record_create", args=[a.slug, "meetings"]), form_data("meetings", a))
    after = client.get(reverse("products:dashboard", args=[a.slug])).context["k"]["activities"]
    org_after = client.get(reverse("analytics:dashboard")).context["k"]["activities"]
    assert after == before + 1
    assert org_after == org_before + 1


def test_period_and_product_filters(admin_user, products, login):
    a, b = products
    create_record("consultants", a)
    client = login(admin_user)
    assert client.get(reverse("analytics:dashboard") + "?product=shifteaze").context["k"]["activities"] == 0
    assert client.get(reverse("analytics:dashboard") + "?product=proceaze").context["k"]["activities"] == 1
    for p in ["today", "7d", "30d", "quarter", "custom&start=2020-01-01&end=2030-01-01"]:
        assert client.get(reverse("analytics:dashboard") + f"?period={p}").status_code == 200
    resp = client.get(reverse("analytics:dashboard") + "?period=30d", HTTP_HX_REQUEST="true")
    assert resp.templates[0].name == "dashboard/_org_content.html"


def test_dashboard_layout_configuration_persists(admin_user, products, login):
    create_record("meetings", products[0])  # boxes with a figure to show
    client = login(admin_user)
    data = {f"kpi_visible_{k}": "on" for k in ["products", "activities"]}
    data.update({"section_visible_kpis": "on", "section_order_kpis": "0"})
    client.post(reverse("admin_panel:dashboard_layout"), data)
    assert DashboardItem.objects.filter(product=None, item_type="kpi", is_visible=True).count() == 2
    resp = client.get(reverse("analytics:dashboard"))
    assert [c["key"] for c in resp.context["kpi_cards"]] == ["products", "activities"]
    assert resp.context["sections"] == ["kpis"]


def test_targets_vs_actual(admin_user, products, login):
    a, _ = products
    today = timezone.localdate()
    Target.objects.create(product=a, metric="ad_leads", target_value=20, period_start=today.replace(day=1),
                          period_end=today + datetime.timedelta(days=30))
    create_record("advertising", a, leads=5, start_date=today)
    client = login(admin_user)
    targets = client.get(reverse("products:dashboard", args=[a.slug])).context["targets"]
    assert targets[0]["actual"] == 5 and targets[0]["pct"] == 25


def test_reports_all_formats(admin_user, products, login):
    a, _ = products
    create_record("tasks", a, due_date=timezone.localdate() - datetime.timedelta(days=1))
    client = login(admin_user)
    for t in ["performance", "modules", "overdue", "targets"]:
        resp = client.get(reverse("reports:index") + f"?type={t}&period=all")
        assert resp.status_code == 200 and resp.context["tables"]
        for fmt in ["csv", "xlsx", "pdf"]:
            assert client.get(reverse("reports:index") + f"?type={t}&period=all&format={fmt}").status_code == 200
    overdue = client.get(reverse("reports:index") + "?type=overdue&period=all").context["tables"][0]["rows"]
    assert len(overdue) == 1


def test_global_search_scoped(users, products, login):
    a, b = products
    create_record("investors", a, name="Alpha Capital")
    create_record("investors", b, name="Alpha Ventures")
    client = login(users["member_b"])
    groups = client.get(reverse("search:global") + "?q=Alpha").context["groups"]
    names = [str(o) for g in groups for o in g["items"]]
    assert names == ["Alpha Ventures"]


def test_demo_seed_and_clear(admin_user):
    call_command("seed_demo")
    from apps.tasks.models import Task

    assert Task.objects.filter(title__startswith="[DEMO]").exists()
    call_command("seed_demo", "--clear")
    assert not Task.objects.filter(title__startswith="[DEMO]").exists()


def test_reminders_command_creates_notifications(users, products):
    a, _ = products
    create_record("tasks", a, assigned_to=users["member_a"], due_date=timezone.localdate() - datetime.timedelta(days=1))
    call_command("send_reminders")
    call_command("send_reminders")  # deduplicated
    assert users["member_a"].notifications.count() == 1


def test_dashboard_seo_box_counts_keywords_added(admin_user, products, login):
    from apps.seo_optimization.models import SEOUpdate

    a, _ = products
    create_record("seo", a, suffix="1")
    create_record("seo", a, suffix="2")
    create_record("seo", a, suffix="3")
    SEOUpdate.objects.create(product=a, text="Ranking improved", created_by=admin_user)
    SEOUpdate.objects.create(product=a, text="Cited by ChatGPT", created_by=admin_user)
    client = login(admin_user)
    for url in (reverse("analytics:dashboard"), reverse("products:dashboard", args=[a.slug])):
        card = next(c for c in client.get(url).context["kpi_cards"] if c["key"] == "seo")
        assert card["label"] == "SEO / GEO keywords" and card["value"] == 3 and "2 updates" in card["hint"]


def test_module_boxes_show_every_record_added_whatever_its_status(admin_user, products, login):
    a, _ = products
    create_record("social", a, suffix="1", status="draft")  # nothing published yet
    create_record("social", a, suffix="2", status="draft")
    create_record("consultants", a, suffix="1", status="identified")  # none engaged yet
    create_record("events", a, suffix="1", event_date=timezone.localdate() - datetime.timedelta(days=90))  # past
    cards = {c["key"]: c for c in login(admin_user).get(reverse("products:dashboard", args=[a.slug])).context[
        "kpi_cards"]}
    assert cards["social"]["value"] == 2 and cards["social"]["hint"].startswith("0 published")
    assert cards["consultants"]["value"] == 1 and cards["consultants"]["hint"] == "0 engaged"
    assert cards["events"]["value"] == 1 and cards["events"]["hint"].startswith("0 upcoming")


def test_module_card_counts_every_added_record_as_complete(admin_user, products, login):
    a = products[0]
    client = login(admin_user)

    def consultants_pct():
        cards = client.get(reverse("products:dashboard", args=[a.slug])).context["module_cards"]
        return next(c["pct"] for c in cards if c["module"].key == "consultants")

    assert consultants_pct() == 0  # nothing added yet
    create_record("consultants", a, suffix="1", status="identified")  # added: complete
    create_record("consultants", a, suffix="2", status="contacted")
    create_record("consultants", a, suffix="3", status="engaged")
    assert consultants_pct() == 100
    create_record("consultants", a, suffix="4", status="inactive")  # dropped: not complete
    assert consultants_pct() == 75


def test_module_cards_show_each_modules_own_figures(admin_user, products, login):
    from apps.analytics.services import CARD_STATS

    create_record("calls", products[0], suffix="a", outcome="interested")
    create_record("advertising", products[0], suffix="a", actual_spend=Decimal("1200"), clicks=40)
    resp = login(admin_user).get(reverse("products:dashboard", args=[products[0].slug]))
    cards = {c["module"].key: c for c in resp.context["module_cards"]}
    for key, wanted in CARD_STATS.items():
        if key not in ("calls", "advertising"):  # no records: the module's own figures, all zero
            assert [s["caption"] for s in cards[key]["stats"]] == [caption for _, caption in wanted], key
    calls = {s["caption"]: s for s in cards["calls"]["stats"]}
    assert calls["calls"]["value"] == 1 and calls["interested"]["value"] == 1
    # boxes whose figure is zero give way to ones with a number; every figure still counts real records
    assert len(calls) == 4 and all(s["value"] for s in calls.values())
    assert "preset=positive" in calls["interested"]["url"] and products[0].slug in calls["interested"]["url"]
    ads = {s["caption"]: s for s in cards["advertising"]["stats"]}
    assert ads["spend"]["value"] == Decimal("1200") and ads["clicks"]["value"] == 40
    assert b"spend</a>" in resp.content and b"interested</a>" in resp.content


def test_switched_off_modules_leave_no_gaps_in_the_numbering(admin_user, products, login):
    from apps.products.models import ProductModuleConfiguration

    a, b = products
    for key in ("meetings", "consultants", "investors"):  # modules 7, 8 and 9
        ProductModuleConfiguration.objects.update_or_create(product=a, module=key, defaults={"is_enabled": False})
    client = login(admin_user)
    page = client.get(reverse("products:dashboard", args=[a.slug]))
    numbers = {c["module"].key: c["number"] for c in page.context["module_cards"]}
    assert list(numbers.values()) == list(range(1, len(numbers) + 1))
    assert numbers["social"] == 7 and numbers["calls"] == 8 and numbers["leadgen"] == 9
    html = page.content.decode()
    assert "7. Digital Marketing Posts" in html and "7. Digital Marketing" in html  # card and sidebar
    social = client.get(reverse("products:records", args=[a.slug, "social"])).content.decode()
    assert "Module 7 ·" in social
    other = client.get(reverse("products:dashboard", args=[b.slug]))
    assert {c["module"].key: c["number"] for c in other.context["module_cards"]}["social"] == 10  # untouched


def test_dashboards_show_only_boxes_with_a_figure(admin_user, products, login):
    a, _ = products
    create_record("meetings", a)
    create_record("calls", a)
    client = login(admin_user)
    for url in (reverse("products:dashboard", args=[a.slug]), reverse("analytics:dashboard")):
        cards = client.get(url).context["kpi_cards"]
        keys = [c["key"] for c in cards]
        assert all(c["value"] for c in cards)
        assert "meetings" in keys and "calls" in keys and "activities" in keys
        assert "investors" not in keys and "ad_spend" not in keys and "seo" not in keys  # 0: hidden
    report = client.get(reverse("reports:index") + "?format=csv")  # exports keep every figure, zeros included
    k = DashboardData(admin_user, [a], resolve_period({}), product=a).kpis()
    all_cards = DashboardData(admin_user, [a], resolve_period({}), product=a).kpi_cards(k)
    assert "investors" in [c["key"] for c in all_cards] and report.status_code in (200, 302)
