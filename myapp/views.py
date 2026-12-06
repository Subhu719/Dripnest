from django.template.loader import render_to_string
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core import signing
from django.core.paginator import Paginator
from django.db import models, transaction, OperationalError
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from .order_email import send_order_confirmation
from .order_service import StockChanged, reserve_order_items
from . import razorpay
from .forms import CheckoutForm, ContactForm, ReviewForm, TrackingForm
from .models import Cart, CartItem, Category, ContactMessage, Coupon, Order, OrderItem, Product, ProductReview, ShippingSettings, HomepageSettings


def available_products():
    return Product.objects.filter(is_active=True).filter(
        Q(category__isnull=True) | Q(category__is_active=True)
    ).prefetch_related('images')


def cart_quantities(request):
    if request.user.is_authenticated:
        return {str(pk): qty for pk, qty in CartItem.objects.filter(
            cart__user=request.user
        ).values_list('product_id', 'quantity')}
    return {
        pk: entry['quantity'] if isinstance(entry, dict) else entry
        for pk, entry in request.session.get('cart', {}).items()
    }


def shipping_settings(request):
    if not hasattr(request, '_store_shipping'):
        request._store_shipping = ShippingSettings.objects.filter(pk=1).first() or ShippingSettings()
    return request._store_shipping


def cart_context(request, quantities=None):
    if quantities is None:
        quantities = cart_quantities(request)
    products = Product.objects.filter(pk__in=quantities).select_related('category').prefetch_related('images')
    items = []
    for product in products:
        quantity = quantities[str(product.pk)]
        unit_price = product.get_display_price()
        available = product.is_active and (product.category is None or product.category.is_active)
        items.append({
            'product': product, 'quantity': quantity, 'unit_price': unit_price,
            'total': unit_price * quantity, 'available': available and product.stock >= quantity,
        })
    subtotal = sum((item['total'] for item in items), Decimal('0.00'))
    rules = shipping_settings(request)
    shipping = rules.fee if items and subtotal <= rules.free_above else Decimal('0.00')
    return {
        'items': items, 'cart_count': sum(item['quantity'] for item in items),
        'cart_total': subtotal, 'shipping_cost': shipping, 'final_price': subtotal + shipping,
        'can_checkout': bool(items) and all(item['available'] for item in items),
    }


def hero_products():
    settings = HomepageSettings.objects.filter(pk=1).first() or HomepageSettings()
    candidates = available_products().filter(stock__gt=0, images__isnull=False).distinct()
    primary = candidates.filter(pk=settings.primary_product_id).first() if settings.primary_product_id else None
    secondary = candidates.filter(pk=settings.secondary_product_id).first() if settings.secondary_product_id else None
    tee_category = r'\b(t[- ]?shirts?|tees?)\b'
    if not primary:
        pool = candidates.exclude(pk=secondary.pk) if secondary else candidates
        primary = pool.filter(category__name__iregex=tee_category).first() or pool.first()
    if not secondary and primary:
        pool = candidates.exclude(pk=primary.pk)
        secondary = pool.filter(category__name__iregex=r'(^|\b)(shirts?|combos?)(\b|$)').exclude(
            category__name__iregex=tee_category
        ).first() or pool.first()
    return primary, secondary


def home(request):
    primary, secondary = hero_products()
    return render(request, 'index.html', {
        'hero_primary': primary, 'hero_secondary': secondary,
        'featured_products': available_products()[:8],
        'categories': Category.objects.filter(is_active=True),
    })


def products(request):
    catalog = available_products().annotate(sale_price=models.functions.Coalesce('discount_price', 'price'))
    categories = Category.objects.filter(is_active=True)
    category = request.GET.get('category') or request.GET.get('cat', '')
    selected_category = categories.filter(slug=category).first()
    if category.isascii() and category.isdecimal() and len(category) < 19:
        selected_category = categories.filter(pk=category).first() or selected_category
    if selected_category:
        catalog = catalog.filter(category=selected_category)
    search_query = request.GET.get('search', '').strip()
    if search_query:
        catalog = catalog.filter(Q(name__icontains=search_query) | Q(description__icontains=search_query))
    sort_by = request.GET.get('sort', '-created_at')
    sort_field = {'price': 'sale_price', '-price': '-sale_price', 'name': 'name'}.get(sort_by, '-created_at')
    page = Paginator(catalog.order_by(sort_field, 'pk'), 12).get_page(request.GET.get('page'))
    return render(request, 'products.html', {
        'products': page, 'categories': categories, 'selected_category': selected_category,
        'search_query': search_query, 'sort_by': sort_by,
    })


def product_detail(request, slug=None, product_id=None):
    catalog = available_products()
    product = get_object_or_404(catalog, slug=slug) if slug is not None else get_object_or_404(catalog, pk=product_id)
    return render(request, 'product_detail.html', {
        'product': product, 'images': product.images.all(),
        'reviews': ProductReview.objects.filter(order_item__product=product, is_approved=True).order_by('-created_at')[:20],
        'related_products': catalog.filter(category=product.category).exclude(pk=product.pk)[:4],
    })


def cart(request):
    return render(request, 'cart.html', cart_context(request))


def set_cart_quantity(request, product_id, quantity):
    if request.user.is_authenticated:
        if quantity:
            cart, _ = Cart.objects.get_or_create(user=request.user)
            CartItem.objects.update_or_create(cart=cart, product_id=product_id, defaults={'quantity': quantity})
        else:
            CartItem.objects.filter(cart__user=request.user, product_id=product_id).delete()
    else:
        quantities = cart_quantities(request)
        if quantity:
            quantities[str(product_id)] = quantity
        else:
            quantities.pop(str(product_id), None)
        request.session['cart'] = quantities
    request.session.pop('checkout_token', None)


def change_cart(request, product_id, add=False):
    product = get_object_or_404(available_products(), pk=product_id)
    current_quantity = cart_quantities(request).get(str(product_id), 0)
    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 0
    new_quantity = quantity + current_quantity if add else quantity
    reducing = not add and 0 < new_quantity < current_quantity
    if quantity < 1 or (new_quantity > product.stock and not reducing):
        if product.stock == 0:
            message = f'{product.name} is out of stock.'
        else:
            message = f'Only {product.stock} in stock for {product.name}. You have {current_quantity} in your cart.'
        success = False
    else:
        success = True
        if add or current_quantity:
            set_cart_quantity(request, product_id, new_quantity)
        message = f'{product.name} added to your cart.' if add else 'Cart updated.'

    if not add and request.headers.get('Accept') == 'application/json':
        context = cart_context(request)
        return JsonResponse({
            'message': message,
            'cart_count': context['cart_count'],
            'cart_html': render_to_string('cart_contents.html', context, request=request),
        }, status=200 if success else 400)

    if add and request.headers.get('Accept') == 'application/json':
        return JsonResponse({
            'message': message,
            'cart_count': sum(cart_quantities(request).values()),
        }, status=200 if success else 400)

    if success:
        messages.success(request, message)
    else:
        messages.error(request, message)
    if add:
        return return_to_product(request, product)
    return redirect('myapp:cart')


def return_to_product(request, product):
    return_to = request.POST.get('return_to', '')
    if return_to.startswith('/') and url_has_allowed_host_and_scheme(return_to, allowed_hosts=set()):
        return redirect(return_to)
    return redirect('myapp:product_detail', slug=product.slug)


@require_POST
def buy_now(request, product_id):
    product = get_object_or_404(available_products(), pk=product_id)
    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 0
    if not 1 <= quantity <= product.stock:
        messages.error(request, f'Choose a valid quantity. {product.name} has {product.stock} in stock.')
        return return_to_product(request, product)

    draft = request.session.get('buy_now')
    quantities = {str(product.pk): quantity}
    if not draft or draft['quantities'] != quantities:
        request.session['buy_now'] = {'reference': f'DNI-{uuid4().hex.upper()}', 'quantities': quantities}
    return redirect('myapp:buy_now_checkout')


@require_POST
def add_to_cart(request, product_id):
    return change_cart(request, product_id, add=True)


@require_POST
def update_cart_quantity(request, product_id):
    return change_cart(request, product_id)


@require_POST
def remove_from_cart(request, product_id):
    set_cart_quantity(request, product_id, 0)
    return redirect('myapp:cart')


def checkout(request, direct=False):
    draft = request.session.get('buy_now') if direct else None
    if direct and not draft:
        return redirect('myapp:products')
    context = cart_context(request, draft['quantities'] if draft else None)
    context['direct_checkout'] = direct
    if not context['can_checkout']:
        messages.warning(request, 'Check the availability of the items in your cart.')
        if direct:
            request.session.pop('buy_now', None)
            return redirect('myapp:products')
        return redirect('myapp:cart')
    owner = request.session.setdefault('checkout_owner', uuid4().hex)
    reference = draft['reference'] if draft else request.session.setdefault('checkout_token', f'DNI-{uuid4().hex.upper()}')
    context['token'] = signing.dumps(reference, salt=owner)
    context['quote'] = checkout_quote(context)
    context['online_payment_available'] = razorpay.configured() and context['final_price'] >= 1
    context['form'] = CheckoutForm(initial={
        'customer_name': request.user.get_full_name(), 'customer_email': request.user.email,
    } if request.user.is_authenticated else {})
    return render(request, 'checkout.html', context)


@require_POST
def place_order(request):
    owner = request.session.get('checkout_owner')
    token = request.POST.get('checkout_token', '')
    try:
        if not owner:
            raise signing.BadSignature
        reference = signing.loads(token, salt=owner)
    except signing.BadSignature:
        messages.error(request, 'Please reopen checkout and submit your order again.')
        return redirect('myapp:checkout')

    existing = Order.objects.filter(order_number=reference).first()
    if existing:
        remember_order(request, existing, token)
        return redirect('myapp:order_confirmation', order_id=existing.pk, token=token)
    draft = request.session.get('buy_now')
    direct = bool(draft and reference == draft['reference'])
    if not direct and reference != request.session.get('checkout_token'):
        messages.error(request, 'This checkout has expired. Please select your items again.')
        return redirect('myapp:products')
    context = cart_context(request, draft['quantities'] if direct else None)
    context['direct_checkout'] = direct
    if not context['can_checkout']:
        messages.error(request, 'Stock changed. Please review the available quantity.')
        return redirect('myapp:products' if direct else 'myapp:cart')
    form = CheckoutForm(request.POST)
    context.update(form=form, token=token, online_payment_available=razorpay.configured())
    payment_method = request.POST.get('payment_method', 'cash_on_delivery')
    context['selected_payment'] = payment_method
    valid = form.is_valid()
    code = form.cleaned_data.get('coupon_code', '').upper()
    coupon = None
    if code:
        coupon = Coupon.objects.filter(
            code=code, is_active=True, minimum_subtotal__lte=context['cart_total']
        ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).first()
        if not coupon:
            form.add_error('coupon_code', 'This coupon is unavailable for your cart.')
    discount = min(coupon.amount, context['cart_total']) if coupon else Decimal('0.00')
    context['discount'] = discount
    context['final_price'] -= discount
    context['quote'] = checkout_quote(context, coupon.code if coupon else '')
    context['online_payment_available'] = razorpay.configured() and context['final_price'] >= 1
    if request.POST.get('action') == 'apply_coupon':
        preview = CheckoutForm(initial={field: request.POST.get(field, '') for field in form.fields})
        context['form'] = preview
        context['coupon_error'] = form.errors.get('coupon_code')
        return render(request, 'checkout.html', context)
    if not valid or form.errors:
        return render(request, 'checkout.html', context, status=400)

    if request.POST.get('quote') != context['quote']:
        context['coupon_error'] = ['Review the updated order total, then place your order.']
        return render(request, 'checkout.html', context)

    if payment_method != 'cash_on_delivery' and (
        payment_method != 'razorpay' or not context['online_payment_available']
    ):
        context['payment_error'] = 'Select an available payment method.'
        return render(request, 'checkout.html', context, status=400)

    form.cleaned_data.pop('coupon_code')

    try:
        with transaction.atomic():
            order, created = Order.objects.get_or_create(order_number=reference, defaults={
                **form.cleaned_data,
                'user': request.user if request.user.is_authenticated else None,
                'total_price': context['cart_total'], 'shipping_cost': context['shipping_cost'],
                'final_price': context['final_price'], 'payment_method': payment_method,
                'discount_amount': discount, 'coupon_code': coupon.code if coupon else '',
                'stock_reserved': True,
            })
            if created:
                reserve_order_items(order, context['items'])
                if payment_method == 'cash_on_delivery':
                    transaction.on_commit(lambda: send_order_confirmation(order.pk), robust=True)
                if not direct and request.user.is_authenticated:
                    CartItem.objects.filter(cart__user=request.user).delete()
    except StockChanged:
        messages.error(request, 'Stock or prices changed. Review your cart and try again.')
        return redirect('myapp:products' if direct else 'myapp:cart')
    except OperationalError as error:
        if 'locked' not in str(error).lower():
            raise
        messages.error(request, 'Checkout is busy. Please try again.')
        return redirect('myapp:buy_now_checkout' if direct else 'myapp:checkout')

    if direct:
        request.session.pop('buy_now', None)
    else:
        request.session.pop('cart', None)
        request.session.pop('checkout_token', None)
    remember_order(request, order, token)
    return redirect('myapp:order_confirmation', order_id=order.pk, token=token)


def checkout_quote(context, coupon_code=''):
    return signing.Signer(salt='dripnest-checkout-quote').sign_object({
        'items': sorted((item['product'].pk, item['quantity'], str(item['unit_price'])) for item in context['items']),
        'coupon': coupon_code,
        'total': str(context['final_price']),
    })


def remember_order(request, order, token):
    if order.user_id is None:
        recent = request.session.get('guest_orders', {})
        recent[str(order.pk)] = token
        request.session['guest_orders'] = dict(list(recent.items())[-30:])


def tracking_steps(order):
    steps = [
        ('Order placed', order.created_at),
        ('Confirmed', order.confirmed_at),
        ('Shipped', order.shipped_at),
        ('Delivered', order.delivered_at),
    ]
    stages = {'pending': 0, 'confirmed': 1, 'shipped': 2, 'delivered': 3}
    current = stages.get(order.status)
    if current is None:
        recorded = max(index for index, (_, timestamp) in enumerate(steps) if timestamp)
        if order.status == 'returned':
            recorded = 3
        steps = steps[:recorded + 1] + [(order.get_status_display(), None)]
        current = len(steps) - 1
    return [
        {
            'label': label, 'timestamp': timestamp,
            'state': 'current' if index == current else 'complete' if index < current else 'upcoming',
        }
        for index, (label, timestamp) in enumerate(steps)
    ]


@never_cache
@require_http_methods(['GET', 'POST'])
def order_history(request):
    recent = request.session.get('guest_orders', {})
    owned = Q(pk__in=recent, user__isnull=True)
    if request.user.is_authenticated:
        owned |= Q(user=request.user)
    orders = Order.objects.filter(owned).prefetch_related('items')
    page = Paginator(orders, 8).get_page(request.GET.get('page'))
    form = TrackingForm(request.POST if request.method == 'POST' else None)
    tracked_order = None
    if request.method == 'POST' and form.is_valid():
        tracked_order = Order.objects.filter(
            order_number=form.cleaned_data['order_number'],
            customer_email__iexact=form.cleaned_data['email'],
        ).only(
            'order_number', 'status', 'created_at', 'confirmed_at', 'shipped_at', 'delivered_at',
            'courier_name', 'tracking_number', 'tracking_url',
        ).first()
        if not tracked_order:
            form.add_error(None, 'Order not found. Check your order number and checkout email.')
    return render(request, 'order_history.html', {
        'orders': [(order, recent.get(str(order.pk))) for order in page],
        'page': page, 'tracking_form': form, 'tracked_order': tracked_order,
        'tracked_steps': tracking_steps(tracked_order) if tracked_order else [],
    })


def accessible_order(request, order_id, token=None):
    order = get_object_or_404(Order.objects.prefetch_related('items'), pk=order_id)
    if not (request.user.is_authenticated and order.user_id == request.user.pk):
        try:
            owner = request.session.get('checkout_owner')
            if order.user_id is not None or not owner or signing.loads(token or '', salt=owner) != order.order_number:
                raise Http404
        except signing.BadSignature:
            raise Http404 from None
    return order


@never_cache
def order_confirmation(request, order_id, token=None):
    order = accessible_order(request, order_id, token)
    return render(request, 'order_confirmation.html', {
        'order': order, 'token': token, 'review_form': ReviewForm(), 'steps': tracking_steps(order),
        'online_payment_available': razorpay.configured() and order.payment_method == 'razorpay'
        and not order.is_paid and order.status == 'pending',
    })


@require_POST
def submit_review(request, order_id, item_id):
    token = request.POST.get('token') or None
    order = accessible_order(request, order_id, token)
    if order.status != 'delivered':
        raise Http404
    item = get_object_or_404(order.items, pk=item_id, product__isnull=False)
    form = ReviewForm(request.POST)
    if form.is_valid():
        _, created = ProductReview.objects.get_or_create(order_item=item, defaults=form.cleaned_data)
        messages.success(request, 'Review submitted for moderation.' if created else 'You already reviewed this item.')
    else:
        messages.error(request, 'Enter a rating and a review of up to 1,000 characters.')
    kwargs = {'order_id': order.pk}
    if token:
        kwargs['token'] = token
    return redirect('myapp:order_confirmation', **kwargs)


def contact(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            ContactMessage.objects.create(**form.cleaned_data)
            messages.success(request, 'Thank you. Your message has been sent.')
            return redirect('myapp:contact')
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return render(request, 'contact.html')


def store_policy(request, policy):
    titles = {
        'privacy': 'Privacy Policy',
        'terms': 'Store Terms',
        'shipping': 'Shipping Policy',
        'returns': 'Returns & Exchanges',
    }
    if policy not in titles:
        raise Http404
    return render(request, 'store_policy.html', {'policy': policy, 'policy_title': titles[policy]})


def about(request):
    return render(request, 'about.html')


def admin_dashboard(request):
    period = request.GET.get('period', '30')
    periods = ('7', '30', '90')
    if period not in periods:
        period = '30'
    order_window = Order.objects.filter(created_at__gte=timezone.now() - timedelta(days=int(period)))
    order_counts = dict(order_window.values('status').annotate(count=models.Count('id')).values_list('status', 'count'))
    paid = order_window.filter(is_paid=True).exclude(status__in=['cancelled', 'returned']).exclude(razorpay_mode='test')
    store_zone = ZoneInfo('Asia/Kolkata')
    today = timezone.localdate(timezone=store_zone)
    activity_start = today - timedelta(days=6)
    activity = dict(Order.objects.annotate(
        date=models.functions.TruncDate('created_at', tzinfo=store_zone)
    ).filter(date__gte=activity_start).values('date').annotate(count=models.Count('pk')).values_list('date', 'count'))
    week = [(activity_start + timedelta(days=offset), activity.get(activity_start + timedelta(days=offset), 0)) for offset in range(7)]
    peak = max(1, *(count for _, count in week))
    low_stock = Product.objects.filter(is_active=True, stock__lte=5).order_by('stock', 'name')
    return render(request, 'admin/dashboard.html', {
        'period': period,
        'order_activity': [(day, count, round(count / peak * 100)) for day, count in week],
        'periods': periods,
        'orders': sum(order_counts.values()),
        'orders_by_status': [(label, order_counts.get(status, 0)) for status, label in Order.STATUS_CHOICES],
        'recent_orders': Order.objects.all()[:10],
        'products': Product.objects.filter(is_active=True).count(),
        'low_stock_count': low_stock.count(),
        'low_stock_products': low_stock[:6],
        'paid_revenue': paid.aggregate(total=models.Sum('final_price', default=0))['total'],
        'messages_pending': ContactMessage.objects.filter(is_resolved=False).count(),
        'pending_reviews': ProductReview.objects.filter(is_approved=False).count(),
    })
