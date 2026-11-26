"""
Sets up the Mystery Box with the nine prices the shop asked for. It starts
hidden with no stock: the owner adds the photo and stock numbers in the admin,
then ticks "Show on the site".
"""
from decimal import Decimal

from django.db import migrations

PRICES = [2000, 2500, 3000, 3500, 4000, 5000, 6000, 7000, 10000]


def seed(apps, schema_editor):
    MysteryBox = apps.get_model('shop', 'MysteryBox')
    Product = apps.get_model('shop', 'Product')
    if MysteryBox.objects.exists():
        return

    slug = 'mystery-box'
    box = MysteryBox.objects.create(
        name='Mystery Box',
        slug=slug,
        description='Choose the price that suits you and let Aromallure surprise you.',
        is_active=False,
    )
    # Migrations don't run the models' own save(), so names and slugs are set here.
    for price in PRICES:
        option_slug = f'{slug}-gh{price}'
        counter = 1
        while Product.objects.filter(slug=option_slug).exists():
            option_slug = f'{slug}-gh{price}-{counter}'
            counter += 1
        Product.objects.create(
            box=box,
            name=f'Mystery Box (GH₵{price:,})',
            slug=option_slug,
            brand='',
            description='',
            price=Decimal(price),
            stock=0,
            is_active=False,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0008_mystery_box'),
    ]

    operations = [
        # Reversing leaves the data alone; removing 0008 drops it with the table.
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
