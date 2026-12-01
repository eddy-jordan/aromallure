"""
Switches the Christmas look on from 1 to 26 December 2026 (UTC, which is the
same as Ghana time). The owner can change or switch it off under Seasonal looks
in the admin.
"""
from datetime import datetime, timezone

from django.db import migrations


def seed(apps, schema_editor):
    Season = apps.get_model('shop', 'Season')
    if Season.objects.filter(theme='christmas').exists():
        return
    Season.objects.create(
        name='Christmas 2026',
        theme='christmas',
        start=datetime(2026, 12, 1, tzinfo=timezone.utc),
        end=datetime(2026, 12, 27, tzinfo=timezone.utc),
        is_active=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0011_season'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
