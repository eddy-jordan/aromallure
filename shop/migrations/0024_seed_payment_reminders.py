import datetime
from decimal import Decimal

from django.db import migrations

# name, what it is for, US$, next due date, repeats every N months
REMINDERS = [
    ('Resend', "Sending the shop's emails", Decimal('20.00'), datetime.date(2027, 1, 9), 1),
    ('Cloudinary', 'Product photos', Decimal('52.00'), datetime.date(2027, 2, 18), 2),
    ('Render', 'Website hosting', Decimal('21.00'), datetime.date(2027, 2, 26), 3),
]


def add_reminders(apps, schema_editor):
    Subscription = apps.get_model('shop', 'Subscription')
    for name, used_for, amount, due_date, repeat_months in REMINDERS:
        Subscription.objects.get_or_create(name=name, defaults={
            'used_for': used_for, 'amount': amount, 'due_date': due_date, 'repeat_months': repeat_months})


class Migration(migrations.Migration):

    dependencies = [('shop', '0023_payment_reminders')]

    operations = [migrations.RunPython(add_reminders, migrations.RunPython.noop)]
