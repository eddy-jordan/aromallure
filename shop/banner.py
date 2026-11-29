"""
Perfume photos that slide through the homepage banner. The shop owner picks
them by ticking "Show in banner" on a perfume.
"""
from django.db.models import Q

from .models import Product

MAX_SLIDES = 8
_CLOUDINARY_UPLOAD = '/image/upload/'


def _slide_image(product):
    """The same photo the product card uses. Cloudinary photos are asked for at
    banner size (never enlarged or cropped) so phones don't download originals."""
    url = product.image_url
    if not url and product.image:
        url = product.image.url
    if 'res.cloudinary.com' in url and _CLOUDINARY_UPLOAD in url:
        url = url.replace(_CLOUDINARY_UPLOAD, f'{_CLOUDINARY_UPLOAD}c_limit,w_800,h_1000,q_auto,f_auto/', 1)
    return url


def banner_slides():
    """Ticked perfumes that can actually be shown: on the site, in stock and
    with a photo. Newest first, at most MAX_SLIDES."""
    products = (
        Product.objects
        .filter(show_in_banner=True, is_active=True, box__isnull=True, stock__gt=0)
        .filter(Q(image_url__gt='') | Q(image__gt=''))
        .order_by('-created_at', '-id')[:MAX_SLIDES]
    )
    return [{'product': p, 'image': _slide_image(p)} for p in products]
