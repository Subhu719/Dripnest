from django.core.exceptions import ValidationError
from django.db import models
from django.core.validators import MinValueValidator, RegexValidator, URLValidator
from django.utils import timezone


class Category(models.Model):
    """Product category model for DripNestIndia store"""
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    slug = models.SlugField(unique=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    """Product model for clothing items"""
    SIZE_CHOICES = [
        ('XS', 'Extra Small'),
        ('S', 'Small'),
        ('M', 'Medium'),
        ('L', 'Large'),
        ('XL', 'Extra Large'),
        ('XXL', 'Double Extra Large'),
    ]

    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True, db_index=True)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    original_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    discount_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='products')
    size = models.CharField(max_length=10, choices=SIZE_CHOICES, default='M')
    color = models.CharField(max_length=50, blank=True)
    material = models.CharField(max_length=100, blank=True)
    stock = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    sku = models.CharField(max_length=50, unique=True)
    badge = models.CharField(max_length=50, blank=True, null=True, help_text="e.g., 'New', 'Sale', 'Hot'")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['sku']),
            models.Index(fields=['category']),
        ]

    def __str__(self):
        return self.name

    def get_display_price(self):
        """Return discount price if available, otherwise return regular price"""
        if self.discount_price is not None:
            return self.discount_price
        return self.price
    
    @property
    def image(self):
        """Get the primary product image or first image"""
        return next(iter(self.images.all()), None)


class ProductImage(models.Model):
    """Product image model for multiple images per product"""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/')
    alt_text = models.CharField(max_length=255, blank=True)
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_primary', 'created_at']

    def __str__(self):
        return f"Image for {self.product.name}"


class Cart(models.Model):
    """Shopping cart model"""
    user = models.OneToOneField('auth.User', on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Cart for {self.user.username}"

    def get_total_price(self):
        """Calculate total price of all items in cart"""
        return sum(item.get_total_price() for item in self.items.all())

    def get_item_count(self):
        """Get total number of items in cart"""
        return sum(item.quantity for item in self.items.all())


class CartItem(models.Model):
    """Individual items in the shopping cart"""
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('cart', 'product')

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"

    def get_total_price(self):
        """Calculate total price for this cart item"""
        return self.product.get_display_price() * self.quantity


class Order(models.Model):
    """Order model"""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('shipped', 'Shipped'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
        ('returned', 'Returned'),
    ]

    PAYMENT_METHOD_CHOICES = [
        ('credit_card', 'Credit Card'),
        ('debit_card', 'Debit Card'),
        ('upi', 'UPI'),
        ('net_banking', 'Net Banking'),
        ('cash_on_delivery', 'Cash on Delivery'),
        ('razorpay', 'Online payment (Razorpay)'),
    ]

    user = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, related_name='orders')
    order_number = models.CharField(max_length=50, unique=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    total_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    coupon_code = models.CharField(max_length=30, blank=True)
    stock_reserved = models.BooleanField(default=False, editable=False)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    shipping_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    final_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    
    customer_name = models.CharField(max_length=255, blank=True)
    customer_email = models.EmailField(blank=True)
    confirmation_email_sent_at = models.DateTimeField(null=True, blank=True, editable=False)

    # Shipping Information
    shipping_address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=10)
    phone = models.CharField(max_length=15)
    
    # Payment Information
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    is_paid = models.BooleanField(default=False)
    razorpay_order_id = models.CharField(max_length=86, null=True, unique=True, editable=False)
    razorpay_payment_id = models.CharField(max_length=86, null=True, unique=True, editable=False)
    razorpay_mode = models.CharField(max_length=4, blank=True, editable=False)
    payment_date = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    courier_name = models.CharField(max_length=100, blank=True)
    tracking_number = models.CharField(max_length=100, blank=True)
    tracking_url = models.URLField(max_length=500, blank=True, validators=[URLValidator(schemes=['https'])])

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['order_number']),
            models.Index(fields=['user']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"Order {self.order_number}"


class OrderItem(models.Model):
    """Individual items in an order"""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    product_name = models.CharField(max_length=255)
    product_size = models.CharField(max_length=10, blank=True)
    product_sku = models.CharField(max_length=50, blank=True)
    product_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"{self.quantity} x {self.product_name}"

    def get_total_price(self):
        """Calculate total price for this order item"""
        return self.product_price * self.quantity


class ContactMessage(models.Model):
    """Contact form messages"""
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]

    name = models.CharField(max_length=255)
    email = models.EmailField()
    phone = models.CharField(max_length=15, blank=True)
    subject = models.CharField(max_length=255)
    message = models.TextField()
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    is_read = models.BooleanField(default=False)
    is_resolved = models.BooleanField(default=False)
    response = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['is_read']),
        ]

    def __str__(self):
        return f"Message from {self.name} - {self.subject}"

class Coupon(models.Model):
    code = models.CharField(max_length=30, unique=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(1)])
    minimum_subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(blank=True, null=True)

    def save(self, **kwargs):
        self.code = self.code.strip().upper()
        super().save(**kwargs)

    def __str__(self):
        return self.code


class ProductReview(models.Model):
    order_item = models.OneToOneField(OrderItem, on_delete=models.CASCADE, related_name='review')
    rating = models.PositiveSmallIntegerField(choices=[(value, str(value)) for value in range(1, 6)])
    comment = models.TextField(max_length=1000)
    is_approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.rating}/5 for {self.order_item.product_name}'

class ShippingSettings(models.Model):
    fee = models.DecimalField(max_digits=8, decimal_places=2, default=50, validators=[MinValueValidator(0)])
    free_above = models.DecimalField(max_digits=8, decimal_places=2, default=500, validators=[MinValueValidator(0)])

    class Meta:
        verbose_name_plural = 'Shipping settings'

    def __str__(self):
        return 'Store shipping settings'

class StoreContactSettings(models.Model):
    phone = models.CharField(max_length=16, blank=True, help_text='Include country code, without spaces.',
                             validators=[RegexValidator(r'^\+?[1-9][0-9]{7,14}$', 'Enter a number with country code.')])
    whatsapp = models.CharField(max_length=16, blank=True, help_text='Include country code, without spaces.',
                             validators=[RegexValidator(r'^\+?[1-9][0-9]{7,14}$', 'Enter a number with country code.')])
    email = models.EmailField(blank=True)
    instagram_url = models.URLField(blank=True, validators=[URLValidator(schemes=['https'])])
    business_address = models.TextField(blank=True)
    support_hours = models.CharField(max_length=150, blank=True)

    class Meta:
        verbose_name_plural = 'Store contact settings'

    @property
    def whatsapp_url(self):
        return f'https://wa.me/{self.whatsapp.lstrip("+")}' if self.whatsapp else ''

    def __str__(self):
        return 'Store contact and social links'

class HomepageSettings(models.Model):
    primary_product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
        help_text='Large hero card. Leave blank to automatically feature an in-stock T-shirt.',
        limit_choices_to={'is_active': True},
    )
    secondary_product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
        help_text='Small hero card. Leave blank to automatically feature an in-stock shirt or combo.',
        limit_choices_to={'is_active': True},
    )

    class Meta:
        verbose_name = 'Homepage hero'
        verbose_name_plural = 'Homepage hero'

    def clean(self):
        if self.primary_product_id and self.primary_product_id == self.secondary_product_id:
            raise ValidationError({'secondary_product': 'Choose a different product for the small card.'})

    def __str__(self):
        return 'Homepage hero cards'
