from django.db import migrations

# PayEaze does not track customer meetings, expert consultants or investor meetings (modules 7-9); they can be
# switched back on in Admin panel -> Products -> PayEaze.
SLUG, MODULES_OFF = "payeaze", ("meetings", "consultants", "investors")


def disable(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    Config = apps.get_model("products", "ProductModuleConfiguration")
    for product in Product.objects.filter(slug=SLUG):
        for module in MODULES_OFF:
            Config.objects.update_or_create(product=product, module=module, defaults={"is_enabled": False})


def enable(apps, schema_editor):
    apps.get_model("products", "ProductModuleConfiguration").objects.filter(
        product__slug=SLUG, module__in=MODULES_OFF).update(is_enabled=True)


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0006_ricroot_december_update"),
    ]

    operations = [
        migrations.RunPython(disable, enable),
    ]
