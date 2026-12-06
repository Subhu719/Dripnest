from django.apps import apps
from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import include, path


class StoreAdminAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise ValidationError(
                self.error_messages['invalid_login'],
                code='invalid_login',
                params={'username': self.username_field.verbose_name},
            )


class StoreAdminSite(AdminSite):
    login_form = StoreAdminAuthenticationForm

    def has_permission(self, request):
        return super().has_permission(request) and request.user.is_superuser

    def index(self, request, extra_context=None):
        return redirect('myapp:admin_dashboard')


    def get_urls(self):
        routes = {
            'orders': 'myapp.Order',
            'products': 'myapp.Product',
            'categories': 'myapp.Category',
            'images': 'myapp.ProductImage',
            'customers': 'auth.User',
            'groups': 'auth.Group',
            'coupons': 'myapp.Coupon',
            'reviews': 'myapp.ProductReview',
            'messages': 'myapp.ContactMessage',
            'settings': 'myapp.ShippingSettings',
            'homepage-hero': 'myapp.HomepageSettings',
            'contact-settings': 'myapp.StoreContactSettings',
            'carts': 'myapp.Cart',
            'cart-items': 'myapp.CartItem',
            'order-items': 'myapp.OrderItem',
        }
        patterns = super().get_urls()
        panel_routes = [
            path(f'{route}/', include(self.get_model_admin(apps.get_model(label)).urls))
            for route, label in routes.items()
        ]
        if self.final_catch_all_view:
            return patterns[:-1] + panel_routes + patterns[-1:]
        return patterns + panel_routes
