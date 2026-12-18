"""
Diffusers: what the storefront shows for them (see Diffuser in models.py).

A diffuser flavour is a Product with is_diffuser set, so it is bought, stocked
and paid for like any perfume. These helpers keep it out of the perfume
collection and feed the Diffusers page, the homepage strip and the menu link.
"""
from django.core.cache import cache
from django.db import OperationalError, ProgrammingError

from .models import Product

HAS_DIFFUSERS_KEY = 'shop:has_diffusers'
HAS_DIFFUSERS_SECONDS = 30
STRIP_SIZE = 4


def active_diffusers():
    """Every diffuser that is switched on: available ones first, then sold-out
    ones, each group newest first."""
    diffusers = Product.objects.filter(is_active=True, is_diffuser=True).order_by('-created_at')
    return sorted(diffusers, key=lambda diffuser: not diffuser.in_stock)


def strip_diffusers():
    """The few diffusers shown on the homepage."""
    return active_diffusers()[:STRIP_SIZE]


def has_diffusers():
    """Whether there is any diffuser to show, so the menu only links to the
    Diffusers page once there is something on it. Cached for a few seconds."""
    found = cache.get(HAS_DIFFUSERS_KEY)
    if found is None:
        try:
            found = Product.objects.filter(is_active=True, is_diffuser=True).exists()
        except (OperationalError, ProgrammingError):
            return False   # table not migrated yet (mid-deploy)
        cache.set(HAS_DIFFUSERS_KEY, found, HAS_DIFFUSERS_SECONDS)
    return found
