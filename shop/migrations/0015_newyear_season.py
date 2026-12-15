"""
Adds the New Year look as a choice under Seasonal looks, and switches it on from
1 to 11 January 2027 (UTC, which is the same as Ghana time). The owner can change
the dates or switch it off under Seasonal looks in the admin.
"""
from datetime import datetime, timezone

from django.db import migrations, models


def seed(apps, schema_editor):
    Season = apps.get_model('shop', 'Season')
    if Season.objects.filter(theme='newyear').exists():
        return
    Season.objects.create(
        name='New Year 2027',
        theme='newyear',
        start=datetime(2027, 1, 1, tzinfo=timezone.utc),
        end=datetime(2027, 1, 11, tzinfo=timezone.utc),
        is_active=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0014_payment_attempt'),
    ]

    operations = [
        migrations.AlterField(
            model_name='season',
            name='theme',
            field=models.CharField(
                choices=[('christmas', 'Christmas (green and gold)'),
                         ('newyear', 'New Year (midnight and gold)')],
                default='christmas', max_length=20),
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
