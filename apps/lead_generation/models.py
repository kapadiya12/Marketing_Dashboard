from django.db import models
from django.utils import timezone

from apps.core.models import BaseRecord


class GeneratedLead(BaseRecord):
    """One prospect found for a product, from any channel (LinkedIn, Instagram, referral, website, event…)."""

    RESOURCE_KEY = "leadgen"

    class Source(models.TextChoices):
        LINKEDIN = "linkedin", "LinkedIn"
        INSTAGRAM = "instagram", "Instagram"
        FACEBOOK = "facebook", "Facebook"
        WHATSAPP = "whatsapp", "WhatsApp"
        WEBSITE = "website", "Website / inbound"
        REFERRAL = "referral", "Referral"
        COLD_CALL = "cold_call", "Cold call"
        COLD_EMAIL = "cold_email", "Cold email"
        EVENT = "event", "Event / demo day"
        ADS = "ads", "Ads"
        DIRECTORY = "directory", "Directory / listing"
        OTHER = "other", "Other"

    contact_name = models.CharField("Contact", max_length=150)
    company = models.CharField(max_length=200, blank=True)
    job_title = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    profile_url = models.CharField("Profile / link", max_length=255, blank=True,
                                   help_text="LinkedIn, Instagram or website link.")
    city = models.CharField(max_length=100, blank=True)
    source = models.CharField(max_length=15, choices=Source.choices, default=Source.LINKEDIN)
    requirement = models.CharField("What they need", max_length=255, blank=True)
    lead_date = models.DateField("Date", default=timezone.localdate)
    follow_up_date = models.DateField(null=True, blank=True)

    class Meta(BaseRecord.Meta):
        verbose_name = "lead"
        verbose_name_plural = "lead generation"
        ordering = ["-lead_date", "-created_at"]

    def __str__(self):
        return f"{self.contact_name}{f' ({self.company})' if self.company else ''}"
