"""
Perfume combos: what the storefront shows for them (see Combo in models.py).

A combo is a Product with is_combo set, so it is bought, stocked and paid for
like any perfume. These helpers keep it out of the perfume collection and feed
the Combos page, the homepage strip and the "Combos" link in the menu.
"""
from django.core.cache import cache
from django.db import OperationalError, ProgrammingError

from .models import Product

HAS_COMBOS_KEY = 'shop:has_combos'
HAS_COMBOS_SECONDS = 30
STRIP_SIZE = 4


def active_combos():
    """Every combo that is switched on: available ones first, then sold-out ones,
    each group newest first."""
    combos = Product.objects.filter(is_active=True, is_combo=True).order_by('-created_at')
    return sorted(combos, key=lambda combo: not combo.in_stock)


def strip_combos():
    """The few combos shown on the homepage."""
    return active_combos()[:STRIP_SIZE]


def has_combos():
    """Whether there is any combo to show, so the menu only links to the Combos
    page once there is something on it. Cached for a few seconds."""
    found = cache.get(HAS_COMBOS_KEY)
    if found is None:
        try:
            found = Product.objects.filter(is_active=True, is_combo=True).exists()
        except (OperationalError, ProgrammingError):
            return False   # table not migrated yet (mid-deploy)
        cache.set(HAS_COMBOS_KEY, found, HAS_COMBOS_SECONDS)
    return found
