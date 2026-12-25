"""
Moolre payments, from the shop's side: starting a payment for an order and
settling the order once Moolre confirms the money arrived.

The rule that protects the shop: an order is marked Paid only after OUR server
has asked Moolre about that payment and Moolre itself says it succeeded for the
right amount. A callback (or a customer coming back from the checkout page)
only prompts us to ask; on its own it proves nothing.
"""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from . import moolre
from .emails import send_order_confirmation_email, send_owner_alert
from .models import Order, PaymentAttempt

logger = logging.getLogger('shop')

MAX_ATTEMPTS_PER_ORDER = 10


def public_base(request):
    """The site's public address, used for the callback and the return link."""
    configured = getattr(settings, 'SITE_URL', '').rstrip('/')
    return configured or request.build_absolute_uri('/').rstrip('/')


def checkout_url_for(request, order):
    """A Moolre checkout link for this order. A recent unused link for the same
    amount is reused, so pressing the button twice doesn't create two."""
    fresh_after = timezone.now() - timedelta(minutes=moolre.LINK_MINUTES - 5)
    recent = (
        order.payment_attempts
        .filter(status='STARTED', created_at__gte=fresh_after, amount=order.total_price)
        .exclude(checkout_url='')
        .order_by('-created_at').first()
    )
    if recent:
        return recent.checkout_url

    if order.payment_attempts.count() >= MAX_ATTEMPTS_PER_ORDER:
        raise moolre.MoolreError('Too many payment attempts for this order')

    base = public_base(request)
    reference = f'AROMA-{order.id}-{secrets.token_hex(4).upper()}'
    back = (reverse('moolre_return', args=[order.id]) if order.user_id
            else reverse('guest_moolre_return', args=[order.id, order.guest_key()]))
    url = moolre.create_payment_link(
        reference=reference,
        amount=order.total_price,
        callback_url=base + reverse('moolre_callback'),
        redirect_url=base + back,
        order_id=order.id,
    )
    PaymentAttempt.objects.create(
        order=order, reference=reference, amount=order.total_price, checkout_url=url)
    return url


def check_unconfirmed(order):
    """Ask Moolre about payments that were started but never confirmed, so money
    that arrived without us hearing of it is recorded before the customer is
    offered the chance to pay again."""
    if order.status != 'PENDING' or not moolre.is_configured():
        return
    for attempt in order.payment_attempts.filter(status='STARTED')[:3]:
        try:
            if confirm_attempt(attempt) == 'paid':
                break
        except moolre.MoolreError:
            break   # can't be reached: don't keep the customer waiting on the rest
    order.refresh_from_db()


def confirm_attempt(attempt):
    """Ask Moolre about one payment attempt and update our records.

    Returns 'paid', 'failed', 'pending' or 'review' (money arrived but the
    order can't simply be marked paid, so the owner should look).
    Raises MoolreError if Moolre couldn't be asked.
    """
    status = moolre.fetch_status(attempt.reference)

    if status.state == 'failed':
        if attempt.status == 'STARTED':
            attempt.status = 'FAILED'
            attempt.save(update_fields=['status', 'updated_at'])
        return 'failed'
    if status.state != 'paid':
        return 'pending'

    just_paid = False
    review_order = None
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=attempt.order_id)
        attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)

        if order.status == 'PAID':
            # Already settled (a repeat callback, or two attempts both paid).
            if attempt.status != 'PAID':
                attempt.status = 'PAID'
                attempt.provider_transaction_id = status.transaction_id
                attempt.save(update_fields=['status', 'provider_transaction_id', 'updated_at'])
            return 'paid'

        if order.status != 'PENDING' or status.amount < order.total_price:
            reason = (f'order is {order.status}' if order.status != 'PENDING'
                      else f'paid {status.amount} but the order total is {order.total_price}')
            logger.error('Moolre payment %s needs review: %s (order #%s)', attempt.reference, reason, order.id)
            if attempt.status != 'REVIEW':
                review_order = order   # tell the owner once, not on every repeat callback
            attempt.status = 'REVIEW'
            attempt.provider_transaction_id = status.transaction_id
            attempt.save(update_fields=['status', 'provider_transaction_id', 'updated_at'])
            outcome = 'review'
        else:
            order.status = 'PAID'
            order.payment_reference = f'MOOLRE-{status.transaction_id or attempt.reference}'[:100]
            order.save(update_fields=['status', 'payment_reference', 'updated_at'])
            attempt.status = 'PAID'
            attempt.provider_transaction_id = status.transaction_id
            attempt.save(update_fields=['status', 'provider_transaction_id', 'updated_at'])
            just_paid = True
            outcome = 'paid'

    # Emails go out after the database work is finished and the row lock released.
    if review_order is not None:
        send_owner_alert(review_order, 'review')
    if just_paid:
        try:
            send_order_confirmation_email(order)
        except Exception:
            logger.exception('Order #%s is paid but its confirmation email failed', order.id)
        send_owner_alert(order, 'paid')
    return outcome
