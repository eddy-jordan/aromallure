"""
The 3D Featured collection at the top of the home page.

The owner ticks "Feature on the home page" on the perfumes to show. The section
needs at least MIN_FEATURED of them with a photo (a corridor with one or two
bottles looks empty), and shows the newest MAX_FEATURED.
"""
from .models import Product

MIN_FEATURED = 3
MAX_FEATURED = 8


def featured_products():
    """The perfumes for the Featured collection, newest first, or an empty list
    when there are too few to make a good section."""
    ticked = (
        Product.objects.filter(is_active=True, is_featured=True, box__isnull=True, is_combo=False)
        .order_by('-created_at')
    )
    with_photo = [product for product in ticked if product.photos][:MAX_FEATURED]
    return with_photo if len(with_photo) >= MIN_FEATURED else []
