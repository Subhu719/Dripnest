import json

from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import razorpay
from .models import Order
from .views import accessible_order


def receipt_url(order, token):
    kwargs = {'order_id': order.pk}
    if token:
        kwargs['token'] = token
    return reverse('myapp:order_confirmation', kwargs=kwargs)


@never_cache
@require_POST
def payment_start(request, order_id):
    token = request.POST.get('token')
    order = accessible_order(request, order_id, token)
    if not razorpay.configured() or order.payment_method != 'razorpay':
        return JsonResponse({'message': 'Online payment is unavailable.'}, status=503)
    mode = settings.RAZORPAY_KEY_ID.split('_', 2)[1]
    if order.is_paid or order.status != 'pending' or (order.razorpay_mode and order.razorpay_mode != mode):
        return JsonResponse({'message': 'This order is no longer available for online payment.'}, status=409)
    try:
        gateway_id = razorpay.gateway_order(order)
    except razorpay.RazorpayError as error:
        return JsonResponse({'message': str(error)}, status=503)
    return JsonResponse({
        'key': settings.RAZORPAY_KEY_ID, 'order_id': gateway_id,
        'amount': razorpay.amount_in_paise(order), 'currency': 'INR', 'name': 'DripNestIndia',
        'description': order.order_number,
    })


@never_cache
@require_POST
def payment_verify(request, order_id):
    token = request.POST.get('token')
    order = accessible_order(request, order_id, token)
    payment_id = request.POST.get('razorpay_payment_id', '')
    if (
        not razorpay.configured() or order.payment_method != 'razorpay'
        or not order.razorpay_order_id
        or order.razorpay_mode != settings.RAZORPAY_KEY_ID.split('_', 2)[1]
        or not razorpay.valid_id(payment_id, 'pay')
        or order.razorpay_order_id != request.POST.get('razorpay_order_id')
        or not razorpay.matches_signature(
            f'{order.razorpay_order_id}|{payment_id}'.encode(),
            request.POST.get('razorpay_signature'), settings.RAZORPAY_KEY_SECRET,
        )
    ):
        return JsonResponse({'message': 'Payment verification failed. Check your order before trying again.'}, status=400)
    if order.is_paid and order.razorpay_payment_id == payment_id:
        return JsonResponse({'redirect': receipt_url(order, token)})
    try:
        payment = razorpay.request_api(f'payments/{payment_id}')
    except razorpay.RazorpayError:
        return JsonResponse({'message': 'Payment is being verified. Refresh this order to check its status.'}, status=503)
    if payment.get('id') != payment_id or not razorpay.mark_captured(order, payment):
        return JsonResponse({'message': 'Payment is awaiting confirmation. Check your order status before trying again.'}, status=409)
    return JsonResponse({'redirect': receipt_url(order, token)})


@csrf_exempt
@require_POST
def webhook(request):
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        return HttpResponse(status=503)
    if not razorpay.matches_signature(request.body, request.headers.get('X-Razorpay-Signature'), settings.RAZORPAY_WEBHOOK_SECRET):
        return HttpResponseBadRequest()
    try:
        payload = json.loads(request.body)
        if payload.get('event') != 'payment.captured':
            return HttpResponse(status=204)
        payment = payload['payload']['payment']['entity']
        gateway_id = payment['order_id']
    except (AttributeError, KeyError, TypeError, ValueError):
        return HttpResponseBadRequest()
    order = Order.objects.filter(razorpay_order_id=gateway_id, payment_method='razorpay').first()
    if order and not razorpay.mark_captured(order, payment):
        return HttpResponseBadRequest()
    return HttpResponse(status=204)
