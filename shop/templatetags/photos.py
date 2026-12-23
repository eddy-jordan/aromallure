"""
Product photos at the size they are shown. An original can be 2000 pixels
across, which takes about 16 MB of a phone's memory once opened; with a page of
a hundred perfumes that was enough to crash Safari on an iPhone.
"""
from django import template

from ..banner import sized_url

register = template.Library()


@register.filter
def card_photo(url):
    """For a card in a grid."""
    return sized_url(url, 600)


@register.filter
def page_photo(url):
    """For the big photo on a product's own page."""
    return sized_url(url, 1400)


@register.filter
def thumb_photo(url):
    """For the small pictures under the big one."""
    return sized_url(url, 200)
