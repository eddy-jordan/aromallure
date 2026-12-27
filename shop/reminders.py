"""
Payment reminders: emails 5 days before, 3 days before and on the day each
subscription (see Subscription in models.py) is due.

There is no timer on the server. The first visit to the site after 8am each day
(Accra is on UTC) checks what is due, in the background; ReminderSent makes sure
each email goes out once, however many visits or server processes there are.
A missed day is caught up on the next visit, as long as the date has not passed.
"""
import calendar
import logging
import os
import threading

import resend
from django.conf import settings
from django.urls import reverse
from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from .models import ReminderSent, Subscription

logger = logging.getLogger('shop')

STAGES = (5, 3, 0)          # days before the due date
SEND_FROM_HOUR = 8
CHECK_EVERY_SECONDS = 15 * 60
CHECK_KEY = 'shop:reminders_checked'


def add_months(day, months):
    """The same day `months` later, or that month's last day if it is shorter."""
    year, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + year, month + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def next_due(subscription, today):
    """The due date being counted down to: the first one from today on. A one-off
    payment keeps its date even after it has passed."""
    due, step = subscription.due_date, 0
    while subscription.repeat_months and due < today:
        step += 1
        due = add_months(subscription.due_date, step * subscription.repeat_months)
    return due


def stage_for(days_left):
    """Which reminder belongs to this many days before the date, or None."""
    if days_left < 0:
        return None
    return min((stage for stage in STAGES if stage >= days_left), default=None)


def recipients():
    return list(getattr(settings, 'REMINDER_EMAILS', []))


def compose(subscription, due, days_left):
    if days_left == 0:
        when = 'today'
    elif days_left == 1:
        when = 'tomorrow'
    else:
        when = f'in {days_left} days'
    date = f'{due:%A} {due.day} {due:%B %Y}'
    lines = [
        f'Hello {settings.SITE_NAME},',
        '',
        f'This is a reminder that the {subscription.name} payment is due {when}, on {date}.',
        '',
    ]
    if subscription.amount is not None:
        lines.append(f'Amount: ${subscription.amount:,.2f}')
    if subscription.used_for:
        lines.append(f'What it is for: {subscription.used_for}')
    lines += ['', 'If it has already been paid, you can ignore this email.']
    site = getattr(settings, 'SITE_URL', '').rstrip('/')
    if site:
        lines += ['', f'Manage these reminders: {site}{reverse("aromallure_admin:shop_subscription_changelist")}']
    return f'Payment due {when}: {subscription.name} ({due.day} {due:%B %Y})', '\n'.join(lines)


def deliver(subject, body):
    """Send one reminder. Raises if it cannot be sent, saying why."""
    api_key = os.environ.get('RESEND_API_KEY', '')
    if not recipients():
        raise RuntimeError('No address to send to: set ORDER_ALERT_EMAILS (or REMINDER_EMAILS) in Render.')
    if not api_key:
        raise RuntimeError('RESEND_API_KEY is not set.')
    resend.api_key = api_key
    resend.Emails.send({'from': settings.DEFAULT_FROM_EMAIL, 'to': recipients(), 'subject': subject, 'text': body})


def send_due_reminders(today=None):
    """Send whatever is due today and not yet sent. Returns how many went out."""
    today = today or timezone.localdate()
    if not recipients() or not os.environ.get('RESEND_API_KEY', ''):
        return 0
    sent = 0
    for subscription in Subscription.objects.filter(is_active=True):
        due = next_due(subscription, today)
        days_left = (due - today).days
        stage = stage_for(days_left)
        if stage is None:
            continue
        try:
            # Claim it first, so two visits at the same moment cannot both send it.
            with transaction.atomic():
                claim = ReminderSent.objects.create(subscription=subscription, due_date=due, days_before=stage)
        except IntegrityError:
            continue
        try:
            deliver(*compose(subscription, due, days_left))
            sent += 1
        except Exception:
            claim.delete()          # so it is tried again at the next check
            logger.exception('Could not send the reminder for %s', subscription.name)
    return sent


def _run():
    try:
        send_due_reminders()
    except Exception:
        logger.exception('The payment reminder check failed')
    finally:
        connection.close()


def check_in_background():
    """Called on each visit; does a real check at most every few minutes."""
    if timezone.localtime().hour < SEND_FROM_HOUR:
        return
    if cache.add(CHECK_KEY, True, CHECK_EVERY_SECONDS):
        threading.Thread(target=_run, daemon=True).start()
