"""
What the storefront shows for a mystery box: all of its prices gathered into one
listing (see MysteryBox in models.py).
"""
from .models import MysteryBox, money_label


def box_summary(box):
    """The box with its prices, cheapest first, and the price range customers
    would actually pay. None if the box has no prices to offer."""
    options = sorted((o for o in box.options.all() if o.is_active), key=lambda o: o.price)
    if not options:
        return None
    for option in options:
        option.pay_label = money_label(option.current_price)
        option.was_label = money_label(option.price) if option.on_sale else ''

    low = min(o.current_price for o in options)
    high = max(o.current_price for o in options)
    price_label = f'GH₵{money_label(low)}'
    if high != low:
        price_label += f' – GH₵{money_label(high)}'

    return {
        'box': box,
        'options': options,
        'low': low,
        'price_label': price_label,
        'in_stock': any(o.in_stock for o in options),
    }


def box_cards(query=''):
    """The boxes to show in the collection grid. With a search term, only those
    whose name or description contains it."""
    boxes = MysteryBox.objects.filter(is_active=True).prefetch_related('options')
    if query:
        term = query.lower()
        boxes = [b for b in boxes if term in f'{b.name} {b.description}'.lower()]
    return [summary for summary in map(box_summary, boxes) if summary]
