"""The "We'll be back soon" page visitors get while the shop is closed."""
from django.http import HttpResponse
from django.template.loader import render_to_string

from .models import Maintenance


def maintenance_response(page=None, status=503):
    page = page or Maintenance.current() or Maintenance()
    # No request is passed, so the page needs nothing from the cart, sales or menus.
    response = HttpResponse(render_to_string('maintenance.html', {'message': page.message}), status=status)
    response['Cache-Control'] = 'no-store'
    if status == 503:
        response['Retry-After'] = '3600'
    return response
