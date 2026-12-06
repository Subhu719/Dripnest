from . import razorpay
from .models import StoreContactSettings
from .views import cart_quantities, shipping_settings


def storefront(request):
    return {
        'cart_count': sum(cart_quantities(request).values()),
        'razorpay_available': razorpay.configured(),
        'razorpay_test_mode': razorpay.configured() and razorpay.settings.RAZORPAY_KEY_ID.startswith('rzp_test_'),
        'store_contact': StoreContactSettings.objects.filter(pk=1).first(),
        'shipping_rules': shipping_settings(request),
    }
