from django.conf import settings

from .maintenance import maintenance_response
from .models import Maintenance
from .reminders import check_in_background

# Still open while the shop is closed: the admin, files, and what a customer who
# had already started paying needs (Moolre's notice, and the way back to their order).
OPEN_DURING_MAINTENANCE = (
    '/static/', '/media/', '/robots.txt', '/orders/',
    '/payments/moolre/callback/', '/payments/moolre/return/',
    '/payment/webhook/', '/payment/callback/',
)


class PaymentReminderMiddleware:
    """Lets ordinary visits set off the payment reminder check (see reminders.py).
    The check runs on its own thread, so no visitor waits for it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, 'PAYMENT_REMINDERS_AUTO', False):
            check_in_background()
        return self.get_response(request)


class MaintenanceMiddleware:
    """Shows visitors the maintenance page while the owner has it switched on.
    Staff still see the shop, with a reminder across the top that it is closed."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        admin = f'/{settings.ADMIN_PATH}'
        is_admin = request.path == admin or request.path.startswith(admin + '/')
        if not is_admin and not request.path.startswith(OPEN_DURING_MAINTENANCE):
            page = Maintenance.current()
            if page and page.is_on:
                if not request.user.is_staff:
                    return maintenance_response(page)
                request.maintenance_on = True
        return self.get_response(request)
