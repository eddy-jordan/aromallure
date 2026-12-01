"""
Seasonal look: which colour theme the whole storefront wears right now.

Seasons are rows in the admin-editable Season model (name, theme, start, end,
on/off). A season changes the site's colours, adds light touches such as gentle
snow, and supplies the greeting banner whenever no sale is running. It is
independent of a Sale (see shop/sale.py), so a sale can run inside a season and
keeps its own banner.

The active seasons are cached briefly, like sales; the cache holds only the
rows, so start and end times stay exact and admin edits show up within
CACHE_SECONDS.
"""
from django.core.cache import cache
from django.db import OperationalError, ProgrammingError
from django.utils import timezone

CACHE_KEY = 'shop:active_seasons'
CACHE_SECONDS = 30


def clear_season_cache():
    cache.delete(CACHE_KEY)


def _active_seasons():
    seasons = cache.get(CACHE_KEY)
    if seasons is None:
        from .models import Season
        try:
            seasons = list(Season.objects.filter(is_active=True).values('theme', 'start', 'end'))
        except (OperationalError, ProgrammingError):
            # Table not created yet (mid-deploy before migrate): no seasonal look.
            return []
        cache.set(CACHE_KEY, seasons, CACHE_SECONDS)
    return seasons


def get_current_season(now=None):
    """The theme name (for example 'christmas') of the season that is on right
    now, or None. If several overlap, the most recently started one wins."""
    now = now or timezone.now()
    live = [s for s in _active_seasons() if s['start'] <= now < s['end']]
    if not live:
        return None
    return max(live, key=lambda s: s['start'])['theme']
