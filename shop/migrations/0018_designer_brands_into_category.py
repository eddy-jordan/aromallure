"""
Moves the perfumes already in the shop from brands that are designer or niche
houses into the Designer / Niche category, so those brands no longer show
under "Shop by brand": Jimmy Choo, Kay Ali, Sol de Janeiro and Yves Saint
Laurent (also written YSL or Saint Laurent). Capitals and extra spaces do not
matter. Mystery boxes and combos are left alone.

From now on the owner moves any other perfume with the Category box on its
page, or with "Add selected perfumes to Designer / Niche" in the Perfumes list.
"""
from django.db import migrations

BRANDS = ['jimmy choo', 'kay ali', 'sol de janeiro', 'yves saint laurent', 'ysl', 'saint laurent']


def forwards(apps, schema_editor):
    Product = apps.get_model('shop', 'Product')
    ids = [
        p.pk for p in Product.objects.filter(box__isnull=True, is_combo=False, category='')
        if ' '.join(p.brand.split()).lower() in BRANDS
    ]
    Product.objects.filter(pk__in=ids).update(category='designer_niche')


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0017_designer_niche_category'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
