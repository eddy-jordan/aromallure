"""
The photos that slide behind the homepage banner. The shop owner manages them
under "Banner images" in the admin (see BannerImage in models.py); none of
them has to be a perfume from the shop.
"""
from .models import BannerImage

MAX_PHOTOS = 8
_CLOUDINARY_UPLOAD = '/image/upload/'
WIDTHS = (800, 1600, 2400)


def sized_url(url, width):
    """Cloudinary photos are asked for at a given width (never enlarged), as
    modern formats and automatic quality, so phones don't download originals.
    Other links are used as they are."""
    if 'res.cloudinary.com' in url and _CLOUDINARY_UPLOAD in url:
        return url.replace(_CLOUDINARY_UPLOAD, f'{_CLOUDINARY_UPLOAD}c_limit,w_{width},q_auto,f_auto/', 1)
    return url


def banner_photos():
    """The active banner photos in the owner's order, at most MAX_PHOTOS, as
    {src, srcset}. `srcset` is empty for links that can't be resized."""
    photos = []
    for row in BannerImage.objects.filter(is_active=True)[:MAX_PHOTOS]:
        url = row.image_url
        resizable = sized_url(url, WIDTHS[0]) != url
        photos.append({
            'src': sized_url(url, 1600),
            'srcset': ', '.join(f'{sized_url(url, w)} {w}w' for w in WIDTHS) if resizable else '',
        })
    return photos
