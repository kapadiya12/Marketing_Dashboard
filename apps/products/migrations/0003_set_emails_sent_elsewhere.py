from django.db import migrations

# Cold emails these products sent from other tools before using the email system.
SENT_ELSEWHERE = {"proceaze": 1000, "veracity": 1000, "rcsl": 800}


def set_counts(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    for slug, count in SENT_ELSEWHERE.items():
        Product.objects.filter(slug=slug).update(emails_sent_elsewhere=count)


def clear_counts(apps, schema_editor):
    apps.get_model("products", "Product").objects.filter(slug__in=SENT_ELSEWHERE).update(emails_sent_elsewhere=0)


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0002_emails_sent_elsewhere"),
    ]

    operations = [
        migrations.RunPython(set_counts, clear_counts),
    ]
