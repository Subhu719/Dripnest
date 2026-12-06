import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import Order

logger = logging.getLogger(__name__)


def send_order_confirmation(order_id):
    if not settings.ORDER_EMAIL_ENABLED:
        return
    order = Order.objects.prefetch_related('items').get(pk=order_id)
    if not order.customer_email or order.confirmation_email_sent_at:
        return
    tracking_url = (
        settings.STORE_PUBLIC_URL + reverse('myapp:order_history')
        if settings.STORE_PUBLIC_URL else ''
    )
    body = render_to_string('emails/order_confirmation.txt', {'order': order, 'tracking_url': tracking_url})
    try:
        sent = send_mail(
            f'DripNestIndia order {order.order_number}',
            body, settings.DEFAULT_FROM_EMAIL, [order.customer_email],
        )
    except (OSError, SMTPException, ValueError):
        logger.warning('Order confirmation email could not be delivered for order ID %s.', order_id)
        return
    if sent:
        Order.objects.filter(pk=order_id).update(confirmation_email_sent_at=timezone.now())
