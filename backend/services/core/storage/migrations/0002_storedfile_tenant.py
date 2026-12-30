import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core_storage', '0001_initial'),
        ('core_tenants', '0003_assign_unowned_rows'),
    ]

    operations = [
        migrations.AddField(
            model_name='storedfile',
            name='tenant',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='stored_files', to='core_tenants.school'),
        ),
    ]
