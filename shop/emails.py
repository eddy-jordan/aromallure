"""
Emails: order confirmations via Resend HTTP API.

Uses Resend's HTTP API over port 443 (HTTPS) — works on all networks
including those that block SMTP ports.

Set RESEND_API_KEY and EMAIL_FROM in your .env file locally,
and in Render's environment variables dashboard for production.
"""
import logging
import os
import resend
from django.template.loader import render_to_string
from django.conf import settings
from django.urls import NoReverseMatch, reverse

logger = logging.getLogger('shop')


def send_order_confirmation_email(order):
    if not order.contact_email:
        return

    api_key = os.environ.get('RESEND_API_KEY', '')
    if not api_key:
        print(f"[EMAIL] No RESEND_API_KEY set — skipping confirmation email for order #{order.id}")
        return

    resend.api_key = api_key

    # A guest has no "My Orders", so their email carries the link to this one.
    order_url = ''
    if not order.user_id:
        order_url = (getattr(settings, 'SITE_URL', '').rstrip('/')
                     + reverse('guest_order', args=[order.pk, order.guest_key()]))
    context   = {'order': order, 'store_name': settings.SITE_NAME, 'order_url': order_url}
    subject   = f"Your {settings.SITE_NAME} order #{order.id} is confirmed"
    text_body = render_to_string('shop/email/order_confirmation_email.txt', context)
    html_body = render_to_string('shop/email/order_confirmation_email.html', context)

    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL',
                         f'{settings.SITE_NAME} <hello@aromallure.store>')

    resend.Emails.send({
        "from":    from_email,
        "to":      [order.contact_email],
        "subject": subject,
        "text":    text_body,
        "html":    html_body,
    })


# What each owner alert says. Kept in one place so the wording is easy to change.
_ALERTS = {
    'placed': ('New order', 'A customer has placed an order.'),
    'paid': ('Paid', 'This order has been paid online and is ready to prepare.'),
    'review': ('Payment needs checking',
               'Money arrived for this order, but it could not be marked Paid '
               'automatically (the amount or the order status did not match). '
               'Please check it in the admin and in the Moolre wallet.'),
    'bank': ('Bank payment on WhatsApp',
             'This customer chose to pay from a bank and was sent to WhatsApp. Look out for '
             'their message; if none arrives, contact them on the number below. Mark the order '
             'Paid only once you have seen the money.'),
}


def send_owner_alert(order, kind):
    """Email the shop owner(s) about an order, so nobody has to keep the admin
    open. kind is 'placed' (a new order), 'paid' (paid online), 'review' (a
    payment that needs a human look) or 'bank' (gone to WhatsApp to pay from a
    bank).

    This must never get in the way of the customer: it does nothing when no
    addresses are set, and any failure is logged and swallowed."""
    try:
        recipients = list(getattr(settings, 'ORDER_ALERT_EMAILS', []))
        api_key = os.environ.get('RESEND_API_KEY', '')
        if not recipients or not api_key or kind not in _ALERTS:
            return

        label, message = _ALERTS[kind]
        lines = [f'{item.quantity} x {item.product_name}  (GH₵{item.subtotal})'
                 for item in order.items.all()]
        method = order.get_payment_method_display()
        if kind == 'placed':
            method = 'Chosen at the next step'
            message += (' If they pay by Mobile Money online, you will get a separate "Paid" '
                        'email once it goes through. If they pay from a bank they will message '
                        'you on WhatsApp: check the money arrived before marking it Paid. The same '
                        'for Mobile Money sent directly (check the MoMo app).')

        admin_path = ''
        try:
            admin_path = reverse('aromallure_admin:shop_order_change', args=[order.pk])
        except NoReverseMatch:
            pass
        link = (getattr(settings, 'SITE_URL', '').rstrip('/') + admin_path) if admin_path else ''

        body = '\n'.join([
            f'{label}: order #{order.pk}',
            '=' * 40,
            message,
            '',
            'ITEMS',
            *lines,
            f'TOTAL: GH₵{order.total_price}',
            '',
            f'Status: {order.get_status_display()}   Payment: {method}',
            '',
            'CUSTOMER',
            order.full_name,
            order.phone_number,
            *([f'Chat on WhatsApp: {order.whatsapp_link}'] if kind == 'bank' and order.whatsapp_link else []),
            'PICKUP: they will collect it' if order.fulfilment == 'PICKUP'
            else f'DELIVERY to: {order.shipping_address}',
            *([order.contact_email] if order.contact_email else []),
            *([] if order.user_id else ['(Bought as a guest, without an account.)']),
            *(['', f'Open the order: {link}'] if link else []),
        ])

        resend.api_key = api_key
        resend.Emails.send({
            'from': settings.DEFAULT_FROM_EMAIL,
            'to': recipients,
            'subject': f'{label}: order #{order.pk} · GH₵{order.total_price} · {order.get_fulfilment_display()}',
            'text': body,
        })
    except Exception:
        logger.exception('Could not send the "%s" alert for order #%s', kind, getattr(order, 'pk', '?'))
