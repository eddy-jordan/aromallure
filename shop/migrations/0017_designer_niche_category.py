"""
Adds a Category to perfumes (for now just "Designer / Niche"), then:

1. moves every existing perfume whose name contains "tester" into Designer / Niche;
2. adds the 21 designer and niche perfumes the owner listed, each with 5 in stock
   and a 100ml bottle (CK One is the 200ml). They are added HIDDEN, because they
   have no photos yet: add each photo, then tick Active (the list under
   Perfumes in the admin has an Active column you can tick and Save in one go).

Safe to run more than once: a perfume that already exists (same name and brand,
any capitals) is left alone, and existing brand spellings are reused.
"""
from decimal import Decimal

from django.db import migrations, models
from django.utils.text import slugify

# (brand, other spellings the shop may already use, name, concentration, price, ml)
NEW_PERFUMES = [
    ('Burberry', [], 'Goddess', 'EDP', '2150', 100),
    ('Essential Parfums', [], 'Bois Imperial', 'EDP', '2000', 100),
    ('Valentino', [], 'Donna Born in Roma EDP', 'EDP', '2115', 100),
    ('Valentino', [], 'Donna Born in Roma Intense', 'EDP', '2380', 100),
    ('Gucci', [], 'Intense Oud', 'EDP', '2630', 100),
    ('Gucci', [], 'Flora Gorgeous Gardenia Intense', 'EDP', '2425', 100),
    ('Jimmy Choo', [], 'I Want Choo Forever', 'EDP', '1200', 100),
    ('Hugo Boss', ['Boss'], 'Bottled Beyond EDTI', 'EDT', '2585', 100),
    ('Hugo Boss', ['Boss'], 'Bottled Absolu EDP', 'EDP', '2000', 100),
    ('Paco Rabanne', ['Rabanne'], 'Million Gold For Her', 'EDP', '1960', 100),
    ('Tom Ford', ['Tomford'], 'Ombré Leather EDP', 'EDP', '2700', 100),
    ('YSL', ['Yves Saint Laurent', 'Saint Laurent'], 'Myself EDP', 'EDP', '2200', 100),
    ('Montale', [], 'Arabians Tonka', 'EDP', '1750', 100),
    ('Gucci', [], 'Flora Gorgeous Jasmine', 'EDP', '2150', 100),
    ('YSL', ['Yves Saint Laurent', 'Saint Laurent'], 'Y EDP Intense', 'EDP', '2295', 100),
    ('YSL', ['Yves Saint Laurent', 'Saint Laurent'], 'Libre EDP Intense', 'EDP', '2200', 100),
    ('Carolina Herrera', ['CH'], 'La Bomba', 'EDP', '1980', 100),
    ('Calvin Klein', ['CK'], 'CK One EDT', 'EDT', '900', 200),
    ('Amouage', [], 'Guidance 46', 'EDP', '6020', 100),
    ('Matière Première', ['Matiere Premiere'], 'Falcon Leather', 'EDP', '3200', 100),
    ('YSL', ['Yves Saint Laurent', 'Saint Laurent'], 'Babycat Raw Bourbon', 'EDP', '4000', 100),
]

CATEGORY = 'designer_niche'


def forwards(apps, schema_editor):
    Product = apps.get_model('shop', 'Product')

    # 1. testers
    Product.objects.filter(name__icontains='tester', box__isnull=True, is_combo=False).update(category=CATEGORY)

    # 2. the new perfumes
    existing_brands = {}
    for brand in Product.objects.exclude(brand='').values_list('brand', flat=True).distinct():
        existing_brands.setdefault(brand.strip().lower(), brand.strip())

    taken_slugs = set(Product.objects.values_list('slug', flat=True))
    known = {(p.brand.strip().lower(), p.name.strip().lower())
             for p in Product.objects.filter(box__isnull=True, is_combo=False)}

    for canonical, others, name, concentration, price, volume in NEW_PERFUMES:
        brand = next((existing_brands[b.lower()] for b in [canonical] + others if b.lower() in existing_brands), canonical)
        if (brand.lower(), name.lower()) in known:
            continue
        base = slugify(f'{brand}-{name}') or 'perfume'
        slug, counter = base, 1
        while slug in taken_slugs:
            slug, counter = f'{base}-{counter}', counter + 1
        taken_slugs.add(slug)
        Product.objects.create(
            name=name,
            slug=slug,
            brand=brand,
            category=CATEGORY,
            description=f'{brand} {name}, {volume}ml.',
            concentration=concentration,
            volume_ml=volume,
            price=Decimal(price),
            stock=5,
            is_active=False,
        )
        known.add((brand.lower(), name.lower()))


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0016_perfume_combos'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='category',
            field=models.CharField(
                blank=True, choices=[('designer_niche', 'Designer / Niche')], default='',
                help_text='Pick Designer / Niche to include this perfume when customers filter by that category '
                          '(testers belong here too). Leave empty for no category.',
                max_length=20),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
