import logging
from datetime import timedelta

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import Q
from django.conf import settings
from django.http import Http404, JsonResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from . import moolre, payments
from .banner import banner_photos
from .boxes import box_cards, box_summary
from .combos import active_combos, strip_combos
from .diffusers import active_diffusers, strip_diffusers
from .brands import brand_groups, category_chips
from .catalog import CATALOG_PARAMS, catalog_context
from .sharing import box_share, brand_share, combo_share, diffuser_share, product_share
from .forms import SignUpForm, CheckoutForm
from .maintenance import maintenance_response
from .models import MysteryBox, Product, Order, OrderItem, PaymentAttempt
from .cart import Cart
from .emails import send_order_confirmation_email, send_owner_alert

logger = logging.getLogger(__name__)


def signup_view(request):
    """Customer signup — separate system from the admin login.
    On success, logs the new user in immediately and sends them home."""
    if request.user.is_authenticated:
        return redirect('product_list')

    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome, {user.username}! Your account has been created.")
            return redirect('product_list')
    else:
        form = SignUpForm()

    return render(request, 'registration/signup.html', {'form': form})


def product_list_view(request):
    """Product catalog with search, sorting, filters and numbered pages."""
    from django.db.models import Q

    query    = request.GET.get('q', '').strip()
    products_qs = Product.objects.filter(is_active=True, box__isnull=True, is_combo=False, is_diffuser=False)

    if query:
        products_qs = products_qs.filter(
            Q(name__icontains=query) |
            Q(brand__icontains=query) |
            Q(scent_notes__icontains=query) |
            Q(description__icontains=query)
        )

    context = catalog_context(request, products_qs, query=query)
    context.update({
        # Entrance animation only on a true first visit, not when searching,
        # sorting, filtering or paging through the collection.
        'is_home':  not (set(request.GET) & CATALOG_PARAMS),
        'query':    query,
        'brands':   [] if query else brand_groups(),
        'category_chips': [] if query else category_chips(),
        'current_brand': None,
        'banner_photos': banner_photos(),
        # The mystery box leads the grid. It has no perfume type, so it steps
        # aside while a type filter is on.
        'boxes':    [] if context['filtering'] else box_cards(query),
        # A short row of perfume combos above the collection on the plain homepage.
        'combo_strip': [] if (query or context['filtering'] or request.GET.get('page')) else strip_combos(),
        # And a row of diffusers under it, on the same terms.
        'diffuser_strip': [] if (query or context['filtering'] or request.GET.get('page')) else strip_diffusers(),
    })
    return render(request, 'shop/product_list.html', context)


def brand_view(request, slug):
    """Every active perfume of one brand, using the same grid, filters and paging
    as the collection. 404s for a brand with no active products."""
    brands  = brand_groups()
    current = next((b for b in brands if b['slug'] == slug), None)
    if current is None:
        raise Http404("No such brand")

    products_qs = Product.objects.filter(is_active=True, is_combo=False, is_diffuser=False, category='', brand__in=current['raw'])

    # Show the brand being viewed first in the strip so it is always in the
    # visible rows (the rest stay A to Z), even when the strip is collapsed.
    strip = [current] + [b for b in brands if b['slug'] != slug]

    context = catalog_context(request, products_qs, allow_category=False)
    context.update({
        'is_home':  False,
        'query':    '',
        'brands':   strip,
        'category_chips': category_chips(),
        'current_brand': current,
        'share':    brand_share(request, current, context['total']),
    })
    return render(request, 'shop/product_list.html', context)


def product_detail_view(request, slug):
    """A single perfume's full detail page. 404s for inactive/missing products
    rather than leaking that a hidden product's slug exists."""
    product = get_object_or_404(Product, slug=slug, is_active=True)
    if product.box_id:
        return redirect(product.box)
    if product.is_combo or product.is_diffuser:
        return redirect(product)
    # Related: other active products from the same brand, or if none,
    # any other active products — capped at 3 so the grid stays clean
    related = (
        Product.objects
        .filter(is_active=True, box__isnull=True, is_combo=False, is_diffuser=False)
        .exclude(pk=product.pk)
        .order_by('?')[:3]
    )
    return render(request, 'shop/product_detail.html', {
        'product': product,
        'related': related,
        'share':   product_share(request, product),
    })


def combo_list_view(request):
    """Every perfume combo that is switched on."""
    combos = active_combos()
    return render(request, 'shop/combo_list.html', {
        'combos': combos,
        'share': {
            'type': 'website',
            'title': f'Perfume combos from {settings.SITE_NAME}',
            'description': 'Perfume combos at great prices, from Aromallure. Your vibe, your scent.',
            'url': request.build_absolute_uri(request.path),
        },
    })


def combo_detail_view(request, slug):
    """One combo: its photo, what is inside, its price, and Add to Cart."""
    combo = get_object_or_404(Product, slug=slug, is_active=True, is_combo=True)
    others = [c for c in active_combos() if c.pk != combo.pk][:3]
    return render(request, 'shop/combo_detail.html', {
        'combo': combo,
        'others': others,
        'share': combo_share(request, combo),
    })


def diffuser_list_view(request):
    """Every diffuser that is switched on."""
    return render(request, 'shop/diffuser_list.html', {
        'diffusers': active_diffusers(),
        'share': {
            'type': 'website',
            'title': f'Diffusers from {settings.SITE_NAME}',
            'description': 'Diffusers in a range of flavours, from Aromallure. Your vibe, your scent.',
            'url': request.build_absolute_uri(request.path),
        },
    })


def diffuser_detail_view(request, slug):
    """One diffuser: its photo, description, price, and Add to Cart."""
    diffuser = get_object_or_404(Product, slug=slug, is_active=True, is_diffuser=True)
    return render(request, 'shop/diffuser_detail.html', {
        'diffuser': diffuser,
        'others': [d for d in active_diffusers() if d.pk != diffuser.pk][:3],
        'share': diffuser_share(request, diffuser),
    })


def mystery_box_view(request, slug):
    """The mystery box page: every price together, pick one and add it."""
    box = get_object_or_404(MysteryBox, slug=slug, is_active=True)
    summary = box_summary(box)
    if summary is None:
        raise Http404("This box has no prices yet")
    return render(request, 'shop/mystery_box.html', {
        'box':     box,
        'summary': summary,
        'share':   box_share(request, summary),
    })


# ════════════════════════════════════════════════════════════
# PHASE 4 — Cart & Checkout
# ════════════════════════════════════════════════════════════

@require_POST
def add_to_cart(request, slug):
    """Anyone can add to cart, even anonymous visitors — the cart lives in
    their session. No account is needed, here or at checkout."""
    product = get_object_or_404(Product, slug=slug, is_active=True)
    return _add_to_cart(request, product)


@require_POST
def add_box_to_cart(request, slug):
    """Adds whichever box price the customer picked."""
    box = get_object_or_404(MysteryBox, slug=slug, is_active=True)
    choice = request.POST.get('option', '')
    option = box.options.filter(pk=choice, is_active=True).first() if choice.isdecimal() else None
    if option is None:
        messages.error(request, "Please choose a box price first.")
        return redirect(box)
    return _add_to_cart(request, option)


def _add_to_cart(request, product):
    """Add to the cart and say what happened. The buttons on the cards ask with
    XMLHttpRequest and get the answer back, so the customer stays where they are;
    everything else is sent on with the same words as a message."""
    cart = Cart(request)
    in_page = request.headers.get('x-requested-with') == 'XMLHttpRequest'
    name = product.order_name

    try:
        quantity = int(request.POST.get('quantity', 1))
    except ValueError:
        quantity = 1
    quantity = max(1, quantity)

    notes = []
    if not product.in_stock:
        notes.append(('error', f"Sorry, {name} is currently sold out."))
        destination = product
    else:
        # Cap at available stock so the cart can never hold more than exists
        current_qty_in_cart = cart.cart.get(str(product.id), {}).get('quantity', 0)
        allowed_to_add = max(0, product.stock - current_qty_in_cart)
        quantity_to_add = min(quantity, allowed_to_add)
        destination = 'cart_detail'

        if quantity_to_add == 0:
            notes.append(('warning', f"You already have all {product.stock} available units of {name} in your cart."))
        else:
            cart.add(product, quantity_to_add)
            notes.append(('success', f"Added {quantity_to_add} x {name} to your cart."))
            if quantity_to_add < quantity:
                notes.append(('warning', f"Only {product.stock} units of {name} are in stock — added the maximum available."))

    if in_page:
        return JsonResponse({'level': notes[0][0], 'message': ' '.join(text for _, text in notes), 'count': len(cart)})
    for level, text in notes:
        getattr(messages, level)(request, text)
    return redirect(destination)


def cart_detail(request):
    cart = Cart(request)
    return render(request, 'shop/cart_detail.html',
                  {'cart': cart, 'unpaid_orders': _unpaid_orders(request)})


@require_POST
def cart_update(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    try:
        quantity = int(request.POST.get('quantity', 1))
    except ValueError:
        quantity = 1

    quantity = min(quantity, product.stock) if quantity > 0 else quantity
    cart.update(product_id, quantity)
    return redirect('cart_detail')


@require_POST
def cart_remove(request, product_id):
    cart = Cart(request)
    cart.remove(product_id)
    return redirect('cart_detail')


# The orders a visitor placed without an account, kept in their session.
GUEST_ORDERS_KEY = 'guest_orders'
# How long the cart page keeps reminding them about an unpaid order.
UNPAID_REMINDER_DAYS = 7


def _remember_guest_order(request, order):
    mine = request.session.get(GUEST_ORDERS_KEY, [])
    if order.pk not in mine:
        request.session[GUEST_ORDERS_KEY] = mine + [order.pk]


def _order_for(request, order_id, key=None):
    """The order, if this visitor may see it: it is on their account, or they
    placed it as a guest in this browser, or they have its secret link. Returns
    None for a visitor who should be asked to log in."""
    order = Order.objects.filter(pk=order_id).first()
    if order is not None:
        if order.user_id is None:
            if key and constant_time_compare(key, order.guest_key()):
                _remember_guest_order(request, order)
                return order
            if order.pk in request.session.get(GUEST_ORDERS_KEY, []):
                return order
        elif order.user_id == request.user.pk:
            return order
    if not request.user.is_authenticated:
        return None
    raise Http404


def _unpaid_orders(request):
    """This visitor's recent orders that still need paying: those on their account
    and those they placed as a guest in this browser. The cart is emptied when an
    order is placed, so this is where they find their way back."""
    mine = Q(user=None, pk__in=request.session.get(GUEST_ORDERS_KEY, []))
    if request.user.is_authenticated:
        mine |= Q(user=request.user)
    since = timezone.now() - timedelta(days=UNPAID_REMINDER_DAYS)
    orders = Order.objects.filter(mine, status='PENDING', created_at__gte=since).order_by('-created_at')
    return [order for order in orders[:3] if order.can_pay]


def checkout(request):
    cart = Cart(request)

    if cart.is_empty():
        messages.info(request, "Your cart is empty — add something from the collection first.")
        return redirect('product_list')

    # Re-validate stock at checkout time
    stock_issues = []
    for line in cart:
        if line['quantity'] > line['product'].stock:
            stock_issues.append(
                f"Only {line['product'].stock} of {line['product'].name} left "
                f"(you have {line['quantity']} in your cart)"
            )
    if stock_issues:
        for issue in stock_issues:
            messages.error(request, issue)
        return redirect('cart_detail')

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                order = form.save(commit=False)
                order.user   = request.user if request.user.is_authenticated else None
                order.status = 'PENDING'
                order.save()

                for line in cart:
                    # Lock the product row so no other transaction can
                    # modify stock until this transaction completes.
                    # This prevents two customers from buying the last
                    # item simultaneously (race condition).
                    try:
                        product = Product.objects.select_for_update().get(
                            pk=line['product'].pk, is_active=True
                        )
                    except Product.DoesNotExist:
                        order.delete()
                        messages.error(request, f"{line['product'].name} is no longer available.")
                        return redirect('cart_detail')

                    if product.stock < line['quantity']:
                        order.delete()
                        messages.error(
                            request,
                            f"Sorry — only {product.stock} of {product.name} "
                            f"left. Please update your cart."
                        )
                        return redirect('cart_detail')

                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        product_name=product.order_name,
                        quantity=line['quantity'],
                        unit_price=product.current_price,
                    )
                    product.stock -= line['quantity']
                    product.save(update_fields=['stock'])

                order.recalculate_total()
                request.session['pending_order_id'] = order.id
                if order.user is None:
                    _remember_guest_order(request, order)

            send_owner_alert(order, 'placed')

            # Clear the cart immediately after the order is placed —
            # for manual MoMo, payment happens offline so we can't
            # wait for a webhook to clear it.
            cart.clear()

            return redirect('payment_initiate', order_id=order.id)
    else:
        initial = {}
        if request.user.is_authenticated:
            initial = {'full_name': request.user.get_full_name() or request.user.username,
                       'email': request.user.email}
        form = CheckoutForm(initial=initial)

    return render(request, 'shop/checkout.html', {'form': form, 'cart': cart})


def payment_initiate(request, order_id):
    """Shows the payment page: online payment through Moolre when its keys are
    set (with manual MoMo kept underneath as a backup), else Paystack's popup
    when PAYSTACK_PUBLIC_KEY is set, else the manual MoMo instructions. Orders
    are only ever marked Paid after the server has confirmed the payment with
    the gateway, or by the store owner in the admin ("Mark as Paid"), never by
    a customer-reachable URL."""
    import os
    order = _order_for(request, order_id)
    if order is None:
        return redirect_to_login(request.get_full_path())

    if order.status == 'PENDING':
        # They may be coming back to pay again: first make sure they haven't already.
        payments.check_unconfirmed(order)
        if order.status == 'PAID':
            messages.success(request, f"Payment confirmed! Order #{order.id} is already paid.")
    if not order.can_pay:
        return redirect('order_confirmation', order_id=order.id)

    paystack_public_key = os.environ.get('PAYSTACK_PUBLIC_KEY', '')
    # Amount in pesewas (Ghana cedis × 100) — adjust currency when you
    # configure Paystack for GHS in the dashboard
    amount_pesewas = int(order.total_price * 100)

    from django.conf import settings as django_settings
    # Already typed into WhatsApp for someone paying from a bank account.
    how = "I'll pick it up." if order.fulfilment == 'PICKUP' else "It's for delivery."
    bank_message = (f"Hi Aromallure, I'd like to pay for Order #{order.id} "
                    f"(GH₵{order.total_price}) by bank transfer. My name is {order.full_name}. {how}")
    context = {
        'order': order,
        'bank_message': bank_message,
        'paystack_public_key': paystack_public_key,
        'amount_pesewas': amount_pesewas,
        # Paystack insists on an address; a guest may not have given one.
        'user_email': order.contact_email or f'order{order.id}@aromallure.store',
        'moolre_enabled': moolre.is_enabled(),
        'momo_number':  django_settings.MOMO_NUMBER,
        'momo_name':    django_settings.MOMO_NAME,
        'momo_network': django_settings.MOMO_NETWORK,
    }
    return render(request, 'shop/payment.html', context)


import json
import hmac
import hashlib
import logging
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse


@csrf_exempt
def paystack_webhook(request):
    """Receives Paystack's server-to-server webhook after a successful
    payment. This is the authoritative source of payment confirmation —
    we never trust the browser's return URL alone.

    Security: Paystack signs every webhook with your secret key.
    We verify the signature before doing anything with the payload."""
    import os

    if request.method != 'POST':
        return HttpResponse(status=405)

    paystack_secret = os.environ.get('PAYSTACK_SECRET_KEY', '')
    if not paystack_secret:
        # No secret key configured — skip in test/simulation mode
        return HttpResponse(status=200)

    # Verify the webhook signature
    signature = request.headers.get('X-Paystack-Signature', '')
    expected = hmac.new(
        paystack_secret.encode('utf-8'),
        msg=request.body,
        digestmod=hashlib.sha512
    ).hexdigest()

    if not hmac.compare_digest(signature, expected):
        return HttpResponse(status=400)

    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        return HttpResponse(status=400)

    event = payload.get('event')
    data  = payload.get('data', {})

    if event == 'charge.success':
        reference = data.get('reference', '')
        # Find the order by its payment reference stored during initiation
        try:
            order = Order.objects.get(payment_reference=reference, status='PENDING')
            order.status = 'PAID'
            order.save(update_fields=['status'])
            try:
                send_order_confirmation_email(order)
            except Exception:
                pass
        except Order.DoesNotExist:
            pass  # Already paid or reference not found — safe to ignore

    return HttpResponse(status=200)


def _set_payment_method(order, method):
    if order.payment_method != method:
        order.payment_method = method
        order.save(update_fields=['payment_method', 'updated_at'])


@require_POST
def choose_bank(request, order_id):
    """Notes that the customer is paying from a bank, so the owner can tell which
    orders to expect on WhatsApp. It changes nothing about the money: the order
    stays Pending until the owner marks it Paid."""
    order = _order_for(request, order_id)
    if order is None or order.status != 'PENDING':
        return HttpResponse(status=403)
    if order.payment_method != 'BANK':
        _set_payment_method(order, 'BANK')
        send_owner_alert(order, 'bank')     # once, however often the button is tapped
    return HttpResponse(status=204)


def maintenance_preview(request):
    # "Not found" rather than a login page: that would show a stranger where the
    # admin lives.
    if not request.user.is_staff:
        raise Http404
    return maintenance_response(status=200)


@require_POST
def moolre_start(request, order_id):
    """Sends the customer to Moolre's secure checkout page for this order. The
    amount always comes from the order in our database, never from the browser."""
    order = _order_for(request, order_id)
    if order is None:
        return redirect_to_login(request.get_full_path())
    if order.status == 'PAID':
        return redirect('order_confirmation', order_id=order.id)
    if order.status != 'PENDING':
        messages.error(request, "This order can't be paid any more.")
        return redirect('order_history' if request.user.is_authenticated else 'product_list')
    if not moolre.is_enabled():
        messages.error(request, "Online payment isn't available right now. "
                                "Please pay manually using the instructions below.")
        return redirect('payment_initiate', order_id=order.id)
    _set_payment_method(order, 'MOMO')
    try:
        url = payments.checkout_url_for(request, order)
    except moolre.MoolreError:
        messages.error(request, "We couldn't start the online payment just now. Please try again "
                                "in a moment, or pay manually using the instructions below.")
        return redirect('payment_initiate', order_id=order.id)
    return redirect(url)


def moolre_return(request, order_id, key=None):
    """Where Moolre sends the customer back to after the checkout page. Coming
    back proves nothing, so we ask Moolre what happened before saying anything."""
    order = _order_for(request, order_id, key)
    if order is None:
        return redirect_to_login(request.get_full_path())
    payments.check_unconfirmed(order)

    if order.status == 'PAID':
        messages.success(request, f"Payment confirmed! Order #{order.id} is now paid.")
    elif (order.payment_attempts.filter(status='FAILED').exists()
          and not order.payment_attempts.filter(status='STARTED').exists()):
        messages.error(request, "The payment didn't go through. You can try again, "
                                "or pay manually using the instructions below.")
        return redirect('payment_initiate', order_id=order.id)
    else:
        messages.info(request, "Thank you! We're confirming your payment. Your order is reserved, "
                               "and this page will show it as paid as soon as the payment is confirmed.")
    return redirect('order_confirmation', order_id=order.id)


@csrf_exempt
@require_POST
def moolre_callback(request):
    """Moolre's notification that a payment succeeded or failed.

    It is not trusted: if it is signed we check the signature, but whatever it
    claims, an order is only marked paid after we have asked Moolre ourselves
    (see payments.confirm_attempt). Answering 200 tells Moolre we are done;
    503 asks it to try again later (it retries over several days). It must be
    answered directly at this exact address: Moolre refuses redirects."""
    raw = request.body
    secret = moolre.webhook_secret()
    if secret:
        if not moolre.verify_signature(raw, request.headers.get('X-Moolre-Signature', ''), secret):
            logger.warning('Moolre callback refused: bad or missing signature')
            return HttpResponse(status=400)
    else:
        logger.info('Moolre callback accepted without a signature check (MOOLRE_WEBHOOK_SECRET is not set)')

    try:
        payload = json.loads(raw)
    except ValueError:
        return HttpResponse(status=400)
    if not isinstance(payload, dict):
        return HttpResponse(status=400)

    if payload.get('event') == 'webhook.test' or payload.get('code') == 'WHT00':
        return HttpResponse(status=200)              # a test sent from Moolre's dashboard

    data = payload.get('data') if isinstance(payload.get('data'), dict) else {}
    reference = str(data.get('externalref') or '')
    attempt = PaymentAttempt.objects.filter(reference=reference).first() if reference else None
    if attempt is None:
        return HttpResponse(status=200)              # not one of ours; nothing to do

    if not moolre.is_configured():
        return HttpResponse(status=503)
    try:
        result = payments.confirm_attempt(attempt)
    except moolre.MoolreError:
        return HttpResponse(status=503)
    return HttpResponse(status=503 if result == 'pending' else 200)


def payment_callback(request):
    """Handles Paystack's redirect back to our site after the customer
    completes payment on Paystack's hosted page. We don't trust this
    URL alone for payment confirmation — the webhook above is the
    authoritative source. This view just shows the right page."""
    import os
    reference = request.GET.get('reference', '')
    trxref    = request.GET.get('trxref', reference)

    if reference:
        order = Order.objects.filter(payment_reference=reference).first()
        if order and (order.user_id == request.user.pk if order.user_id
                      else order.pk in request.session.get(GUEST_ORDERS_KEY, [])):
            if order.status == 'PAID':
                cart = Cart(request)
                cart.clear()
                messages.success(request, f"Payment confirmed! Order #{order.id} is now paid.")
                return redirect('order_confirmation', order_id=order.id)
            else:
                # Webhook may not have arrived yet — show pending page
                messages.info(
                    request,
                    f"Payment received. Your order #{order.id} is being confirmed — "
                    f"please check back shortly."
                )
                return redirect('order_confirmation', order_id=order.id)

    messages.error(request, "We couldn't verify your payment. Please contact us if money was deducted.")
    return redirect('order_history' if request.user.is_authenticated else 'product_list')


def order_confirmation(request, order_id, key=None):
    order = _order_for(request, order_id, key)
    if order is None:
        return redirect_to_login(request.get_full_path())
    return render(request, 'shop/order_confirmation.html', {'order': order})


@login_required
def order_history(request):
    orders = Order.objects.filter(user=request.user)
    return render(request, 'shop/order_history.html', {'orders': orders})
