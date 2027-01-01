from django.db import migrations, models

RUPEE_PRICES = {'starter': (3000, 30000), 'standard': (6000, 60000), 'premium': (12000, 120000)}


def seed(apps, schema_editor):
    Plan = apps.get_model('core_billing', 'Plan')
    for code, (monthly, yearly) in RUPEE_PRICES.items():
        Plan.objects.filter(code=code).update(price_monthly_pkr=monthly, price_yearly_pkr=yearly)


class Migration(migrations.Migration):
    dependencies = [('core_billing', '0003_taxrule_platforminvoice')]
    operations = [
        migrations.AddField('plan', 'price_monthly_pkr', models.DecimalField(decimal_places=2, default=0, max_digits=10)),
        migrations.AddField('plan', 'price_yearly_pkr', models.DecimalField(decimal_places=2, default=0, max_digits=10)),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
