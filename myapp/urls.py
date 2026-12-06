from django.contrib import admin
from django.urls import path
from django.views.generic import RedirectView
from . import payment_views, views

app_name = 'myapp'


def admin_redirect(name):
    return admin.site.admin_view(RedirectView.as_view(pattern_name=name))


urlpatterns = [
    path('', views.home, name='home'),
    path('products/', views.products, name='products'),
    path('products/<int:product_id>/', views.product_detail, name='product_detail_by_id'),
    path('products/<slug:slug>/', views.product_detail, name='product_detail'),
    path('cart/', views.cart, name='cart'),
    path('cart/add/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('cart/remove/<int:product_id>/', views.remove_from_cart, name='remove_from_cart'),
    path('cart/update/<int:product_id>/', views.update_cart_quantity, name='update_cart_quantity'),
    path('buy-now/<int:product_id>/', views.buy_now, name='buy_now'),
    path('checkout/buy-now/', views.checkout, {'direct': True}, name='buy_now_checkout'),
    path('checkout/', views.checkout, name='checkout'),
    path('checkout/place-order/', views.place_order, name='place_order'),
    path('order/<int:order_id>/payment/start/', payment_views.payment_start, name='payment_start'),
    path('order/<int:order_id>/payment/verify/', payment_views.payment_verify, name='payment_verify'),
    path('payments/razorpay/webhook/', payment_views.webhook, name='razorpay_webhook'),
    path('orders/', views.order_history, name='order_history'),
    path('order/<int:order_id>/review/<int:item_id>/', views.submit_review, name='submit_review'),
    path('order/<int:order_id>/confirmation/', views.order_confirmation, name='order_confirmation'),
    path('order/<int:order_id>/confirmation/<str:token>/', views.order_confirmation, name='order_confirmation'),
    path('policies/<slug:policy>/', views.store_policy, name='store_policy'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('admin/dashboard/', admin.site.admin_view(views.admin_dashboard), name='admin_dashboard'),
    path('admin/analytics/', admin_redirect('myapp:admin_dashboard'), name='admin_analytics'),
]
