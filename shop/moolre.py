"""
Moolre payment gateway client (https://docs.moolre.com).

Three things happen here:
  * create_payment_link()  asks Moolre for a hosted checkout page for one order;
  * fetch_status()         asks Moolre whether a payment really went through;
  * verify_signature()     checks that a callback was signed by Moolre.

The shop owner's keys live in environment variables (set in Render's
dashboard), never in the code, and are never written to logs or pages:

  MOOLRE_USERNAME        her Moolre username
  MOOLRE_PUBLIC_KEY      the public API key from her Moolre profile
  MOOLRE_ACCOUNT_NUMBER  the number of the wallet that receives the money
  MOOLRE_EMAIL           optional: the business email on her Moolre account
                         (defaults to the store's own email address)
  MOOLRE_WEBHOOK_SECRET  optional but recommended: the wallet secret, used to
                         check the signature on callbacks
  MOOLRE_ENABLED         the on/off switch: set it to "true" to offer online
                         payment to customers. Anything else, or leaving it out,
                         keeps the Pay button hidden.

Customers are offered online payment only when the first three are set AND
MOOLRE_ENABLED is true. The keys alone are never enough, so a payment method
can't go live by accident. Payments that were already started are still
settled while it is off: the callback and the return page need only the keys.
"""
import hashlib
import hmac
import logging
import os
import time
from decimal import Decimal, InvalidOperation
from email.utils import parseaddr
from typing import NamedTuple

import requests
from django.conf import settings

logger = logging.getLogger('shop')

API_BASE = 'https://api.moolre.com'
LINK_URL = f'{API_BASE}/embed/link'
STATUS_URL = f'{API_BASE}/open/transact/status'

TIMEOUT_SECONDS = 15          # Moolre gives up on our callback after 20 seconds
LINK_MINUTES = 60             # how long a checkout link stays valid
SIGNATURE_TOLERANCE = 300     # seconds a callback's timestamp may be off


class MoolreError(Exception):
    """Moolre could not be reached, or answered in a way we can't use."""


class PaymentStatus(NamedTuple):
    state: str                # 'paid', 'failed' or 'pending'
    amount: Decimal           # what Moolre says was paid (0 if unknown)
    transaction_id: str


def _env(name):
    return os.environ.get(name, '').strip()


def is_configured():
    return all(_env(name) for name in ('MOOLRE_USERNAME', 'MOOLRE_PUBLIC_KEY', 'MOOLRE_ACCOUNT_NUMBER'))


def is_enabled():
    """Whether customers are offered online payment: the keys are set and the
    owner has switched it on with MOOLRE_ENABLED=true."""
    return is_configured() and _env('MOOLRE_ENABLED').lower() in ('1', 'true', 'yes', 'on')


def webhook_secret():
    return _env('MOOLRE_WEBHOOK_SECRET')


def _business_email():
    return _env('MOOLRE_EMAIL') or parseaddr(getattr(settings, 'DEFAULT_FROM_EMAIL', ''))[1]


def _post(url, body):
    headers = {
        'X-API-USER': _env('MOOLRE_USERNAME'),
        'X-API-PUBKEY': _env('MOOLRE_PUBLIC_KEY'),
        'Content-Type': 'application/json',
    }
    try:
        response = requests.post(url, json=body, headers=headers, timeout=TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        # Only the kind of failure is logged: never the request, which holds keys.
        logger.warning('Moolre request failed (%s)', type(exc).__name__)
        raise MoolreError('Moolre could not be reached') from exc
    try:
        data = response.json()
    except ValueError as exc:
        logger.warning('Moolre answered with something that is not JSON (HTTP %s)', response.status_code)
        raise MoolreError('Moolre sent an unreadable answer') from exc
    if not isinstance(data, dict):
        raise MoolreError('Moolre sent an unexpected answer')
    return data


def create_payment_link(*, reference, amount, callback_url, redirect_url, order_id):
    """A hosted checkout link for one payment. `reference` must be unique."""
    body = {
        'type': 1,
        'amount': f'{amount:.2f}',
        'email': _business_email(),
        'externalref': reference,
        'callback': callback_url,
        'redirect': redirect_url,
        'reusable': '0',
        'expiration_time': LINK_MINUTES,
        'currency': 'GHS',
        'accountnumber': _env('MOOLRE_ACCOUNT_NUMBER'),
        'metadata': {'order_id': str(order_id)},
    }
    data = _post(LINK_URL, body)
    info = data.get('data') if isinstance(data.get('data'), dict) else {}
    url = str(info.get('authorization_url') or '')
    if data.get('status') != 1 or not url.startswith('https://'):
        logger.warning('Moolre did not give a checkout link (code %s: %s)', data.get('code'), data.get('message'))
        raise MoolreError('Moolre did not give a checkout link')
    return url


def fetch_status(reference):
    """Ask Moolre what happened to the payment with this reference. The answer
    is only 'paid' when Moolre itself says the transaction succeeded for this
    exact reference."""
    data = _post(STATUS_URL, {
        'type': 1,
        'idtype': 1,                      # 1 = look up by our own reference
        'id': reference,
        'accountnumber': _env('MOOLRE_ACCOUNT_NUMBER'),
    })
    info = data.get('data') if isinstance(data.get('data'), dict) else {}
    try:
        txstatus = int(info.get('txstatus'))
    except (TypeError, ValueError):
        txstatus = None
    try:
        amount = Decimal(str(info.get('amount')))
    except (InvalidOperation, TypeError):
        amount = Decimal('0')
    transaction_id = str(info.get('transactionid') or '')

    if data.get('status') == 1 and txstatus == 1 and info.get('externalref') == reference:
        return PaymentStatus('paid', amount, transaction_id)
    if txstatus == 2:
        return PaymentStatus('failed', amount, transaction_id)
    return PaymentStatus('pending', amount, transaction_id)


def verify_signature(raw_body, header, secret, now=None):
    """True if `header` (X-Moolre-Signature, 't=<unix seconds>,v1=<hex>') is a
    valid HMAC-SHA256 of '<t>.<raw body>' made with the wallet secret, and
    recent enough. Compared in constant time."""
    parts = dict(p.strip().split('=', 1) for p in (header or '').split(',') if '=' in p)
    stamp, given = parts.get('t', ''), parts.get('v1', '')
    if not stamp.isdigit() or not given or not secret:
        return False
    if abs((now if now is not None else time.time()) - int(stamp)) > SIGNATURE_TOLERANCE:
        return False
    expected = hmac.new(secret.encode(), stamp.encode() + b'.' + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, given)
