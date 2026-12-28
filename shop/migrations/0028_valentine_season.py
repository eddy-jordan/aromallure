"""
Adds the Valentine's look as a choice under Seasonal looks, and switches it on
from 1 February 2027 to the end of Valentine's Day (UTC, which is the same as
Ghana time). The owner can change the dates or switch it off in the admin.
"""
from datetime import datetime, timezone

from django.db import migrations, models


def seed(apps, schema_editor):
    Season = apps.get_model('shop', 'Season')
    if Season.objects.filter(theme='valentine').exists():
        return
    Season.objects.create(
        name="Valentine's 2027",
        theme='valentine',
        start=datetime(2027, 2, 1, tzinfo=timezone.utc),
        end=datetime(2027, 2, 15, tzinfo=timezone.utc),
        is_active=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0027_pickup_or_delivery'),
    ]

    operations = [
        migrations.AlterField(
            model_name='season',
            name='theme',
            field=models.CharField(
                choices=[('christmas', 'Christmas (green and gold)'),
                         ('newyear', 'New Year (midnight and gold)'),
                         ('valentine', "Valentine's (wine and rose)")],
                default='christmas', max_length=20),
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
