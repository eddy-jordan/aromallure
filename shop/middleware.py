from django.conf import settings

from .reminders import check_in_background


class PaymentReminderMiddleware:
    """Lets ordinary visits set off the payment reminder check (see reminders.py).
    The check runs on its own thread, so no visitor waits for it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, 'PAYMENT_REMINDERS_AUTO', False):
            check_in_background()
        return self.get_response(request)
