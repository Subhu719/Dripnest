from collections import Counter
from decimal import Decimal
from uuid import uuid4

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.forms import formset_factory
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

from .forms import CheckoutForm
from .order_email import send_order_confirmation
from .order_service import StockChanged, reserve_order_items
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from .models import Category, Product, ProductImage, Cart, CartItem, Order, OrderItem, ContactMessage, Coupon, ProductReview, ShippingSettings, StoreContactSettings, HomepageSettings


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    """Admin configuration for Category model"""
    list_display = ('name', 'product_count', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'description', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'slug', 'description')
        }),
        ('Media', {
            'fields': ('image',)
        }),
        ('Status', {
            'fields': ('is_active',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def product_count(self, obj):
        """Display the number of products in this category"""
        count = obj.products.count()
        return format_html(
            '<span style="background-color: #417690; color: white; padding: 3px 10px; border-radius: 3px;">{}</span>',
            count
        )
    product_count.short_description = 'Products'


class ProductImageInline(admin.TabularInline):
    """Inline admin for product images"""
    model = ProductImage
    extra = 1
    fields = ('image', 'image_preview', 'alt_text', 'is_primary')
    readonly_fields = ('image_preview',)
    
    def image_preview(self, obj):
        """Display image preview in admin"""
        if obj.image:
            return format_html(
                '<img src="{}" width="100" height="100" style="border-radius: 5px;" />',
                obj.image.url
            )
        return 'No image'
    image_preview.short_description = 'Preview'


class RestockForm(forms.Form):
    quantity = forms.IntegerField(label='Units to add', min_value=1, max_value=2147483647)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    """Admin configuration for Product model"""
    list_display = ('name', 'sku', 'category', 'price_display', 'stock_status', 'restock_link', 'is_active', 'created_at')
    list_filter = ('category', 'is_active', 'created_at', 'size', 'color')
    search_fields = ('name', 'sku', 'slug', 'description', 'category__name')
    readonly_fields = ('created_at', 'updated_at')
    inlines = [ProductImageInline]
    prepopulated_fields = {'slug': ('name',)}
    
    fieldsets = (
        ('Product Information', {
            'fields': ('name', 'slug', 'sku', 'category', 'description')
        }),
        ('Pricing & Stock', {
            'fields': ('price', 'original_price', 'discount_price', 'stock')
        }),
        ('Attributes', {
            'fields': ('size', 'color', 'material', 'badge')
        }),
        ('Status', {
            'fields': ('is_active',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def get_urls(self):
        return [
            path('<int:product_id>/restock/', self.admin_site.admin_view(self.restock), name='myapp_product_restock'),
        ] + super().get_urls()

    @admin.display(description='Inventory')
    def restock_link(self, obj):
        return format_html('<a href="{}">Restock</a>', reverse('admin:myapp_product_restock', args=[obj.pk]))

    def restock(self, request, product_id):
        product = get_object_or_404(self.get_queryset(request), pk=product_id)
        if not self.has_change_permission(request, product):
            raise PermissionDenied
        form = RestockForm(request.POST if request.method == 'POST' else None)
        if request.method == 'POST' and form.is_valid():
            quantity = form.cleaned_data['quantity']
            with transaction.atomic():
                updated = Product.objects.filter(
                    pk=product.pk, stock__lte=2147483647 - quantity,
                ).update(stock=F('stock') + quantity, updated_at=timezone.now())
                if updated:
                    self.log_change(request, product, f'Added {quantity} units to stock.')
            if updated:
                self.message_user(request, f'Added {quantity} units to {product.name}.', messages.SUCCESS)
                return redirect('admin:myapp_product_changelist')
            form.add_error('quantity', 'This quantity would exceed the stock limit.')
            product.refresh_from_db()
        return render(request, 'admin/restock.html', {
            **self.admin_site.each_context(request),
            'opts': self.model._meta, 'title': f'Restock {product.name}',
            'product': product, 'form': form,
        })

    def price_display(self, obj):
        """Display price with discount info"""
        if obj.discount_price is not None:
            return format_html(
                '<span style="text-decoration: line-through; color: gray;">₹{}</span> <span style="color: green; font-weight: bold;">₹{}</span>',
                obj.price,
                obj.discount_price
            )
        return f'₹{obj.price}'
    price_display.short_description = 'Price'

    def stock_status(self, obj):
        """Display stock status with color coding"""
        if obj.stock > 20:
            color = 'green'
            status = 'In Stock'
        elif obj.stock > 0:
            color = 'orange'
            status = 'Low Stock'
        else:
            color = 'red'
            status = 'Out of Stock'
        
        return format_html(
            '<span style="background-color: {}; color: white; padding: 5px 10px; border-radius: 3px;">{} ({})</span>',
            color,
            status,
            obj.stock
        )
    stock_status.short_description = 'Stock Status'


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    """Admin configuration for ProductImage model"""
    list_display = ('product', 'image_preview', 'alt_text', 'is_primary', 'created_at')
    list_filter = ('is_primary', 'created_at', 'product__category')
    search_fields = ('product__name', 'alt_text')
    readonly_fields = ('image_preview', 'created_at')
    
    fieldsets = (
        ('Image Information', {
            'fields': ('product', 'image', 'image_preview', 'alt_text', 'is_primary')
        }),
        ('Timestamps', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

    def image_preview(self, obj):
        """Display larger image preview"""
        if obj.image:
            return format_html(
                '<img src="{}" width="200" height="200" style="border-radius: 5px; object-fit: cover;" />',
                obj.image.url
            )
        return 'No image'
    image_preview.short_description = 'Image Preview'


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    """Admin configuration for Cart model"""
    list_display = ('user', 'item_count', 'total_price', 'last_updated')
    list_filter = ('created_at', 'updated_at')
    search_fields = ('user__username', 'user__email')
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Cart Information', {
            'fields': ('user',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        }),
    )

    def item_count(self, obj):
        """Display total items in cart"""
        count = obj.get_item_count()
        return format_html(
            '<span style="background-color: #417690; color: white; padding: 3px 10px; border-radius: 3px;">{}</span>',
            count
        )
    item_count.short_description = 'Items'

    def total_price(self, obj):
        """Display total cart price"""
        return f'₹{obj.get_total_price()}'
    total_price.short_description = 'Total Price'

    def last_updated(self, obj):
        """Display last update time"""
        return obj.updated_at.strftime('%Y-%m-%d %H:%M')
    last_updated.short_description = 'Last Updated'


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    """Admin configuration for CartItem model"""
    list_display = ('cart', 'product', 'quantity', 'item_total', 'added_at')
    list_filter = ('added_at', 'cart__user')
    search_fields = ('cart__user__username', 'product__name')
    readonly_fields = ('added_at',)
    
    def item_total(self, obj):
        """Display total price for item"""
        return f'₹{obj.get_total_price()}'
    item_total.short_description = 'Total'


class OrderItemInline(admin.TabularInline):
    """Inline admin for order items"""
    model = OrderItem
    extra = 0
    fields = ('product_name', 'product_size', 'product_sku', 'quantity', 'product_price', 'get_total')
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False
    can_delete = False
    
    def get_total(self, obj):
        """Display item total"""
        return f'₹{obj.get_total_price()}'
    get_total.short_description = 'Total'


class ManualOrderForm(CheckoutForm):
    coupon_code = None


class ManualOrderLine(forms.Form):
    product = forms.ModelChoiceField(
        queryset=Product.objects.filter(is_active=True, stock__gt=0).order_by('name', 'sku'),
    )
    quantity = forms.IntegerField(min_value=1)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].label_from_instance = lambda product: f'{product.name} · {product.sku} ({product.stock} in stock)'


ManualOrderLines = formset_factory(ManualOrderLine, extra=9, min_num=1, max_num=10, validate_min=True, validate_max=True)


class AdminOrderChangeForm(forms.ModelForm):
    def clean_status(self):
        status = self.cleaned_data.get('status')
        if self.instance.payment_method == 'razorpay' and not self.instance.is_paid and status in {'confirmed', 'shipped', 'delivered'}:
            raise forms.ValidationError('Wait for Razorpay to confirm payment before fulfilling this order.')
        return status


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    form = AdminOrderChangeForm
    """Admin configuration for Order model"""
    list_display = ('order_number', 'customer_name', 'user', 'status_badge', 'final_price', 'payment_status', 'created_at')
    list_filter = ('status', 'payment_method', 'is_paid', 'created_at')
    search_fields = ('order_number', 'user__username', 'user__email', 'customer_name', 'customer_email', 'phone', 'tracking_number')
    readonly_fields = ('order_number', 'user', 'created_at', 'updated_at', 'order_summary', 'payment_method', 'razorpay_order_id', 'razorpay_payment_id', 'razorpay_mode', 'confirmation_email_sent_at', 'confirmed_at', 'total_price', 'discount_amount', 'coupon_code', 'shipping_cost', 'final_price')
    inlines = [OrderItemInline]
    
    fieldsets = (
        ('Order Information', {
            'fields': ('order_number', 'user', 'status', 'order_summary')
        }),
        ('Pricing', {
            'fields': ('total_price', 'discount_amount', 'coupon_code', 'shipping_cost', 'final_price')
        }),
        ('Shipping Details', {
            'fields': ('customer_name', 'customer_email', 'shipping_address', 'city', 'state', 'postal_code', 'phone')
        }),
        ('Shipment Tracking', {
            'fields': ('courier_name', 'tracking_number', 'tracking_url'),
            'description': 'Enter the tracking number and HTTPS tracking link supplied by the courier.',
        }),
        ('Payment Information', {
            'fields': ('payment_method', 'is_paid', 'payment_date', 'razorpay_mode', 'razorpay_order_id', 'razorpay_payment_id', 'confirmation_email_sent_at')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at', 'confirmed_at', 'shipped_at', 'delivered_at'),
            'classes': ('collapse',)
        }),
    )

    def status_badge(self, obj):
        """Display order status with color coding"""
        colors = {
            'pending': '#FFA500',
            'confirmed': '#417690',
            'shipped': '#4169E1',
            'delivered': '#228B22',
            'cancelled': '#DC143C',
            'returned': '#8B4513',
        }
        color = colors.get(obj.status, '#808080')
        
        return format_html(
            '<span style="background-color: {}; color: white; padding: 5px 10px; border-radius: 3px; font-weight: bold;">{}</span>',
            color,
            obj.get_status_display()
        )
    status_badge.short_description = 'Status'

    @admin.display(boolean=True, description='Paid')
    def payment_status(self, obj):
        return obj.is_paid

    actions = None

    def has_delete_permission(self, request, obj=None):
        can_delete = obj is not None and obj.status in {'cancelled', 'returned'} and not obj.is_paid
        return can_delete and super().has_delete_permission(request, obj)

    @method_decorator(csrf_protect)
    def add_view(self, request, form_url='', extra_context=None):
        if not self.has_add_permission(request):
            raise PermissionDenied
        data = request.POST if request.method == 'POST' else None
        form = ManualOrderForm(data)
        lines = ManualOrderLines(data, prefix='lines')
        if request.method == 'POST' and form.is_valid() and lines.is_valid():
            quantities = Counter()
            for line in lines.cleaned_data:
                if line:
                    quantities[line['product']] += line['quantity']
            items = [
                {'product': product, 'quantity': qty, 'unit_price': product.get_display_price()}
                for product, qty in quantities.items()
            ]
            subtotal = sum((item['unit_price'] * item['quantity'] for item in items), Decimal('0.00'))
            rules = ShippingSettings.objects.filter(pk=1).first() or ShippingSettings()
            shipping = rules.fee if subtotal <= rules.free_above else Decimal('0.00')
            if subtotal + shipping > Decimal('99999999.99'):
                form.add_error(None, 'Order total is too large. Reduce the quantities.')
            else:
                try:
                    with transaction.atomic():
                        order = Order.objects.create(
                            **form.cleaned_data, order_number=f'DNI-{uuid4().hex.upper()}',
                            total_price=subtotal, shipping_cost=shipping, final_price=subtotal + shipping,
                            payment_method='cash_on_delivery', stock_reserved=True,
                        )
                        reserve_order_items(order, items)
                        self.log_addition(request, order, 'Created manually from the admin panel.')
                        transaction.on_commit(lambda: send_order_confirmation(order.pk), robust=True)
                except StockChanged:
                    form.add_error(None, 'Product availability or pricing changed. Check the quantities and try again.')
                else:
                    self.message_user(request, f'Order {order.order_number} created.', messages.SUCCESS)
                    return redirect(reverse('admin:myapp_order_change', args=[order.pk]))
        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': 'Add order',
            'form': form,
            'lines': lines,
        }
        return render(request, 'admin/manual_order.html', context)

    def get_readonly_fields(self, request, obj=None):
        fields = self.readonly_fields
        if obj and obj.status in {'cancelled', 'returned'}:
            fields = (*fields, 'status')
        if obj and obj.payment_method == 'razorpay':
            fields = (*fields, 'is_paid', 'payment_date')
        return fields

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        previous = Order.objects.select_for_update().get(pk=obj.pk)
        if previous.payment_method == 'razorpay':
            for field in ('is_paid', 'payment_date', 'razorpay_order_id', 'razorpay_payment_id', 'razorpay_mode'):
                setattr(obj, field, getattr(previous, field))
            if obj.status == 'pending' and previous.status == 'confirmed' and previous.is_paid:
                obj.status = previous.status
                obj.confirmed_at = previous.confirmed_at
        now = timezone.now()
        if obj.status == 'confirmed' and not obj.confirmed_at:
            obj.confirmed_at = now
        if obj.status == 'shipped' and not obj.shipped_at:
            obj.shipped_at = now
        if obj.status == 'delivered' and not obj.delivered_at:
            obj.delivered_at = now
        if obj.is_paid and not obj.payment_date:
            obj.payment_date = now
        if not obj.is_paid:
            obj.payment_date = None
        if obj.status == 'cancelled' and previous.status in {'pending', 'confirmed'} and previous.stock_reserved:
            for item in previous.items.exclude(product__isnull=True):
                Product.objects.filter(pk=item.product_id).update(stock=F('stock') + item.quantity)
            obj.stock_reserved = False
        super().save_model(request, obj, form, change)

    @admin.display(description='Order items')
    def order_summary(self, obj):
        return format_html('<ul>{}</ul>', format_html_join(
            '', '<li>{} × {} · ₹{}</li>',
            ((item.quantity, item.product_name, item.get_total_price()) for item in obj.items.all()),
        ))


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    """Admin configuration for OrderItem model"""
    list_display = ('product_name', 'order', 'quantity', 'product_price', 'item_total')
    list_filter = ('order__created_at', 'order__status')
    search_fields = ('product_name', 'order__order_number', 'product__name')
    readonly_fields = ('order', 'product', 'product_name', 'product_price', 'quantity', 'product_size', 'product_sku')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return bool(
            obj and request.resolver_match
            and request.resolver_match.url_name == 'myapp_order_delete'
            and obj.order.status in {'cancelled', 'returned'}
            and not obj.order.is_paid
            and super().has_delete_permission(request, obj)
        )
    
    def item_total(self, obj):
        """Display total price for item"""
        return f'₹{obj.get_total_price()}'
    item_total.short_description = 'Total'


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    """Admin configuration for ContactMessage model"""
    list_display = ('name', 'subject', 'priority_badge', 'status_badge', 'email', 'created_at')
    list_filter = ('priority', 'is_read', 'is_resolved', 'created_at')
    search_fields = ('name', 'email', 'subject', 'message')
    readonly_fields = ('created_at', 'responded_at')
    
    fieldsets = (
        ('Message Information', {
            'fields': ('name', 'email', 'phone', 'subject', 'message', 'priority')
        }),
        ('Status', {
            'fields': ('is_read', 'is_resolved')
        }),
        ('Response', {
            'fields': ('response', 'responded_at')
        }),
        ('Timestamps', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

    def priority_badge(self, obj):
        """Display priority with color coding"""
        colors = {
            'low': '#228B22',
            'medium': '#FFA500',
            'high': '#DC143C',
        }
        color = colors.get(obj.priority, '#808080')
        
        return format_html(
            '<span style="background-color: {}; color: white; padding: 3px 10px; border-radius: 3px; font-weight: bold;">{}</span>',
            color,
            obj.get_priority_display()
        )
    priority_badge.short_description = 'Priority'

    def status_badge(self, obj):
        """Display message read/resolved status"""
        if obj.is_resolved:
            status = 'Resolved'
            color = '#228B22'
        elif obj.is_read:
            status = 'Read'
            color = '#417690'
        else:
            status = 'New'
            color = '#FFA500'
        
        return format_html(
            '<span style="background-color: {}; color: white; padding: 3px 10px; border-radius: 3px;">{}</span>',
            color,
            status
        )
    status_badge.short_description = 'Status'


# Admin site customization
admin.site.site_header = "DripNestIndia Admin Dashboard"
admin.site.site_title = "DripNestIndia Admin"
admin.site.index_title = "Welcome to DripNestIndia Administration"


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'amount', 'minimum_subtotal', 'is_active', 'expires_at')
    list_filter = ('is_active',)
    search_fields = ('code',)


@admin.register(ProductReview)
class ProductReviewAdmin(admin.ModelAdmin):
    list_display = ('order_item', 'rating', 'is_approved', 'created_at')
    list_filter = ('is_approved', 'rating')
    readonly_fields = ('order_item', 'rating', 'comment', 'created_at')

    def has_add_permission(self, request):
        return False

@admin.register(ShippingSettings)
class ShippingSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return super().has_add_permission(request) and not ShippingSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1
        super().save_model(request, obj, form, change)

@admin.register(StoreContactSettings)
class StoreContactSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return super().has_add_permission(request) and not StoreContactSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1
        super().save_model(request, obj, form, change)

@admin.register(HomepageSettings)
class HomepageSettingsAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'primary_product', 'secondary_product')

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not HomepageSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1
        super().save_model(request, obj, form, change)
