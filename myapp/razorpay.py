import base64
import hashlib
import hmac
import json
import re
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.db import transaction
from django.db.models import Case, CharField, F, Value, When
from django.utils import timezone

from .models import Order
from .order_email import send_order_confirmation


class RazorpayError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def configured():
    key = settings.RAZORPAY_KEY_ID
    return bool(
        key.startswith(('rzp_test_', 'rzp_live_')) and settings.RAZORPAY_KEY_SECRET
        and (not key.startswith('rzp_live_') or settings.RAZORPAY_WEBHOOK_SECRET)
    )


def request_api(path, payload=None):
    credentials = f'{settings.RAZORPAY_KEY_ID}:{settings.RAZORPAY_KEY_SECRET}'.encode()
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        'https://api.razorpay.com/v1/' + path, data=body,
        headers={
            'Authorization': 'Basic ' + base64.b64encode(credentials).decode('ascii'),
            'Content-Type': 'application/json',
        },
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            data = json.load(response)
    except (OSError, URLError, ValueError) as error:
        raise RazorpayError('Razorpay is temporarily unavailable.') from error
    if not isinstance(data, dict):
        raise RazorpayError('Unexpected Razorpay response.')
    return data


def amount_in_paise(order):
    return int(order.final_price * 100)


def valid_id(value, prefix):
    return isinstance(value, str) and bool(re.fullmatch(prefix + r'_[A-Za-z0-9]{1,80}', value))


def matches_signature(body, signature, secret):
    if not secret or not isinstance(signature, str) or not re.fullmatch(r'[0-9a-f]{64}', signature):
        return False
    return hmac.compare_digest(hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(), signature)


def gateway_order(order):
    if order.razorpay_order_id:
        return order.razorpay_order_id
    key_mode = settings.RAZORPAY_KEY_ID.split('_', 2)[1]
    result = request_api('orders', {
        'amount': amount_in_paise(order), 'currency': 'INR',
        'receipt': order.order_number, 'partial_payment': False,
    })
    if (
        not valid_id(result.get('id'), 'order') or result.get('currency') != 'INR'
        or result.get('amount') != amount_in_paise(order)
    ):
        raise RazorpayError('Unexpected Razorpay order details.')
    Order.objects.filter(
        pk=order.pk, razorpay_order_id__isnull=True, status='pending', is_paid=False,
    ).update(razorpay_order_id=result['id'], razorpay_mode=key_mode)
    order.refresh_from_db()
    if not order.razorpay_order_id or order.status != 'pending' or order.is_paid:
        raise RazorpayError('This order is no longer awaiting payment.')
    return order.razorpay_order_id


def mark_captured(order, payment):
    if (
        order.payment_method != 'razorpay'
        or not order.razorpay_order_id
        or not valid_id(payment.get('id'), 'pay')
        or payment.get('order_id') != order.razorpay_order_id
        or payment.get('currency') != 'INR'
        or payment.get('amount') != amount_in_paise(order)
        or payment.get('status') != 'captured'
    ):
        return False
    if order.is_paid:
        return order.razorpay_payment_id == payment['id']
    now = timezone.now()
    with transaction.atomic():
        updated = Order.objects.filter(pk=order.pk, is_paid=False).update(
            is_paid=True, payment_date=now, razorpay_payment_id=payment['id'],
            status=Case(When(status='pending', then=Value('confirmed')), default=F('status'), output_field=CharField()),
            confirmed_at=Case(When(status='pending', then=Value(now)), default=F('confirmed_at')),
            updated_at=now,
        )
        if updated:
            transaction.on_commit(lambda: send_order_confirmation(order.pk), robust=True)
            return True
    return Order.objects.filter(pk=order.pk, razorpay_payment_id=payment['id'], is_paid=True).exists()
