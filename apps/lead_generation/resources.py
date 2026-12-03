from apps.core import metrics as m
from apps.core.registry import Resource, registry

from .models import GeneratedLead


def contacted(qs):
    return qs.exclude(status__in=m.keys_in_state("leadgen", "open")[:1])


PRESETS = {
    "contacted": ("Contacted or beyond", contacted),
}


def kpis(qs, ctx):
    return [
        m.kpi("Leads", qs.count(), "bi-person-plus", "success", link={}),
        m.kpi("Contacted", contacted(qs).count(), "bi-chat-dots", "info", link={"preset": "contacted"}),
        m.kpi("Qualified", qs.filter(status="qualified").count(), "bi-patch-check", "warning",
              link={"status": "qualified"}),
        m.kpi("Converted", qs.filter(m.completed_q("leadgen")).count(), "bi-trophy", "primary",
              link={"state": "completed"}),
        m.kpi("Follow-ups overdue", qs.filter(m.overdue_q(registry.get("leadgen"))).count(), "bi-alarm", "danger",
              link={"overdue": "1"}),
    ]


def charts(qs, ctx):
    return [
        m.choice_breakdown(qs, "source", GeneratedLead.Source.choices, "leadgen_source", "Leads by source",
                           kind="doughnut"),
        m.monthly_trend(qs, "lead_date", "leadgen_trend", "Leads per month"),
        m.status_breakdown_chart(qs, registry.get("leadgen"), "leadgen_status", "Lead stage", kind="bar"),
    ]


registry.register(Resource(
    key="leadgen",
    module="leadgen",
    model_path="lead_generation.GeneratedLead",
    label="Lead",
    label_plural="Lead Generation",
    icon="bi-person-plus",
    primary=True,
    form_fields=["product", "contact_name", "company", "job_title", "phone", "email", "profile_url", "city",
                 "source", "requirement", "lead_date", "status", "follow_up_date", "assigned_to", "notes"],
    list_columns=["contact_name", "company", "product", "source", "phone", "lead_date", "status",
                  "follow_up_date"],
    search_fields=["contact_name", "company", "phone", "email", "profile_url", "city", "requirement", "notes"],
    sort_fields=["contact_name", "company", "lead_date", "follow_up_date", "created_at"],
    filter_fields=["source"],
    default_statuses=[
        ("new", "New", "open", "secondary"),
        ("contacted", "Contacted", "open", "info"),
        ("qualified", "Qualified", "open", "warning"),
        ("converted", "Converted", "completed", "success"),
        ("lost", "Lost", "closed", "dark"),
    ],
    date_field="lead_date",
    due_field="follow_up_date",
    calendar_field="follow_up_date",
    presets=PRESETS,
    kpis=kpis,
    charts=charts,
))
