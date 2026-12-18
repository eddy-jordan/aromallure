"""
Floating bottles: photos with the background taken out.

Cloudinary can remove a photo's background by itself: put e_background_removal in
the image address and ask for a PNG. Nothing is uploaded or stored by us; the
cutout is made from the photo the owner already added, the first time it is asked
for, and Cloudinary keeps it after that.

The first request for a new cutout answers "423, still processing" for a few
seconds, so a customer who happens to be first sees the normal photo (the page
swaps back to it) and the cutout from their next visit on. To spare customers
that, a perfume's cutout is requested in the background when it is saved, and the
admin has "Prepare floating photos now" for the perfumes that already exist.
"""
import logging
import re
import threading
import time
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

# https://res.cloudinary.com/<cloud>/image/upload/v123/<public id>.<ext>
_UPLOADED = re.compile(r'^(https://res\.cloudinary\.com/[^/]+/image/upload/)(v\d+/.+?)(?:\.[A-Za-z0-9]{2,5})?$')

# Background removal first, then the empty edges are trimmed off (so the bottle fills the card),
# then a size that is plenty for a card on a phone.
_STEPS = 'e_background_removal/e_trim/w_600,c_limit,q_auto/'


def cutout_url(photo_url):
    """The background-free (PNG) version of a Cloudinary photo, or '' when the
    photo is not one we can ask Cloudinary about."""
    if not photo_url or not getattr(settings, 'FLOATING_BOTTLES', True):
        return ''
    found = _UPLOADED.match(photo_url.strip())
    if not found:
        return ''
    head, rest = found.groups()
    return f'{head}{_STEPS}{rest}.png'


def _fetch(url):
    """The status code Cloudinary answers with (423 while it is still working)."""
    try:
        with urllib.request.urlopen(url, timeout=45) as answer:
            answer.read(1)
            return answer.status
    except urllib.error.HTTPError as error:
        return error.code
    except Exception as error:          # no network, timeout, ...
        logger.warning('Could not prepare a floating photo: %s', error)
        return 0


def prepare(urls, tries=8, pause=6):
    """Ask for each cutout until it is ready (or it clearly will not be)."""
    for url in urls:
        for _ in range(tries):
            if _fetch(url) != 423:
                break
            time.sleep(pause)


def prepare_in_background(urls):
    """Do prepare() without keeping the admin waiting."""
    urls = [url for url in urls if url]
    if urls:
        threading.Thread(target=prepare, args=(urls,), daemon=True).start()
