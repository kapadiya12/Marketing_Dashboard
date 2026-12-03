from django.contrib import admin

from apps.core.admin_base import RecordAdmin

from .models import GeneratedLead


@admin.register(GeneratedLead)
class GeneratedLeadAdmin(RecordAdmin):
    list_display = ("contact_name", "company", "product", "source", "lead_date", "status")
    search_fields = ("contact_name", "company", "phone", "email")
