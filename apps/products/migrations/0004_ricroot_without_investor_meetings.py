from django.db import migrations


def disable(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    Config = apps.get_model("products", "ProductModuleConfiguration")
    for product in Product.objects.filter(slug="ricroot"):
        Config.objects.update_or_create(product=product, module="investors", defaults={"is_enabled": False})


def enable(apps, schema_editor):
    apps.get_model("products", "ProductModuleConfiguration").objects.filter(
        product__slug="ricroot", module="investors").update(is_enabled=True)


class Migration(migrations.Migration):
    """RicRoot does not track investor meetings (the module can be switched back on in Admin panel -> Products)."""

    dependencies = [
        ("products", "0003_set_emails_sent_elsewhere"),
    ]

    operations = [
        migrations.RunPython(disable, enable),
    ]
