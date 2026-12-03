from django.db import migrations

# RicRoot only: 770 cold emails sent from other tools (the live 344 becomes 1,114), with the open rate over all of
# them, and Customer Meetings and Expert Consultants switched off (Investor Meetings is off since 0004). Each can
# be changed back in Admin panel -> Products -> RicRoot.
SLUG, SENT_ELSEWHERE, MODULES_OFF = "ricroot", 770, ("meetings", "consultants", "investors")


def apply(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    Config = apps.get_model("products", "ProductModuleConfiguration")
    for product in Product.objects.filter(slug=SLUG):
        Product.objects.filter(pk=product.pk).update(emails_sent_elsewhere=SENT_ELSEWHERE,
                                                     email_rates_over_all_sent=True)
        for module in MODULES_OFF:
            Config.objects.update_or_create(product=product, module=module, defaults={"is_enabled": False})


def revert(apps, schema_editor):
    apps.get_model("products", "Product").objects.filter(slug=SLUG).update(
        emails_sent_elsewhere=0, email_rates_over_all_sent=False)
    apps.get_model("products", "ProductModuleConfiguration").objects.filter(
        product__slug=SLUG, module__in=("meetings", "consultants")).update(is_enabled=True)


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0005_email_rates_over_all_sent"),
    ]

    operations = [
        migrations.RunPython(apply, revert),
    ]
