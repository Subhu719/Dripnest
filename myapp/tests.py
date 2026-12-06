from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import Category, ContactMessage, Coupon, Order, Product, ProductReview


class StorefrontTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name='Tees', slug='tees')
        self.product = Product.objects.create(
            name='Test Tee', slug='test-tee', description='Cotton', sku='TEE-M',
            price=Decimal('399.90'), discount_price=Decimal('349.90'), stock=3, category=category,
        )
        self.delivery = {
            'customer_name': 'Test Customer', 'customer_email': 'test@example.com',
            'phone': '9876543210', 'shipping_address': 'Test address',
            'city': 'Mumbai', 'state': 'Maharashtra', 'postal_code': '400001',
        }

    def add(self, quantity=1):
        return self.client.post(reverse('myapp:add_to_cart', args=[self.product.pk]), {'quantity': quantity})

    def checkout(self):
        context = self.client.get(reverse('myapp:checkout')).context
        self.quote = context['quote']
        return context['token']

    def place(self, token, **fields):
        return self.client.post(reverse('myapp:place_order'), {
            **self.delivery, 'checkout_token': token, 'quote': self.quote, **fields,
        })

    def test_catalog_and_contact_render(self):
        for name in ('home', 'products', 'about', 'contact', 'cart', 'order_history'):
            self.assertEqual(self.client.get(reverse(f'myapp:{name}')).status_code, 200)
        detail = self.client.get(reverse('myapp:product_detail', args=[self.product.slug]))
        self.assertContains(detail, '349.90')
        self.assertContains(detail, 'Add to Cart')
        self.assertContains(self.client.get('/products/?category=tees&search=Test'), 'Test Tee')
        self.client.post(reverse('myapp:contact'), {
            'name': 'Customer', 'email': 'customer@example.com', 'subject': 'Delivery', 'message': 'Test question',
        })
        self.assertEqual(ContactMessage.objects.get().subject, 'Delivery')

    def test_guest_checkout_persists_order_and_deduplicates_submit(self):
        self.assertEqual(self.add(2).status_code, 302)
        token = self.checkout()
        response = self.place(token)
        order = Order.objects.get()
        self.assertEqual(order.final_price, Decimal('699.80'))
        self.assertEqual(order.items.get().product_sku, 'TEE-M')
        self.assertFalse(order.is_paid)
        self.assertContains(self.client.get(response.url), order.order_number)
        self.assertContains(self.client.get(reverse('myapp:order_history')), order.order_number)
        self.assertEqual(Client().get(response.url).status_code, 404)
        self.assertEqual(self.place(token).url, response.url)
        self.assertEqual(Order.objects.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
        self.assertFalse(self.client.session.get('cart'))

    def test_invalid_inputs_and_changed_inventory_block_order(self):
        self.add('bad')
        self.assertFalse(self.client.session.get('cart'))
        self.add(4)
        self.assertFalse(self.client.session.get('cart'))
        self.add(2)
        token = self.checkout()
        self.assertEqual(self.place(token, postal_code='123').status_code, 400)
        Product.objects.filter(pk=self.product.pk).update(stock=1)
        self.assertRedirects(self.place(token), reverse('myapp:cart'))
        self.assertFalse(Order.objects.exists())

    def test_coupon_and_verified_review(self):
        Coupon.objects.create(code='SAVE50', amount=50, minimum_subtotal=300)
        self.add()
        token = self.checkout()
        preview = self.place(token, action='apply_coupon', coupon_code='save50')
        self.assertContains(preview, '349.90')
        response = self.place(token, quote=preview.context['quote'], coupon_code='save50')
        order = Order.objects.get()
        self.assertEqual(order.final_price, Decimal('349.90'))
        order.status = 'delivered'
        order.save(update_fields=['status'])
        review_url = reverse('myapp:submit_review', args=[order.pk, order.items.get().pk])
        self.assertRedirects(self.client.post(review_url, {'token': token, 'rating': 5, 'comment': 'Good fit'}), response.url)
        detail_url = reverse('myapp:product_detail', args=[self.product.slug])
        self.assertNotContains(self.client.get(detail_url), 'Good fit')
        ProductReview.objects.update(is_approved=True)
        self.assertContains(self.client.get(detail_url), 'Good fit')

    def test_staff_can_open_and_cancel_order(self):
        self.add()
        self.place(self.checkout())
        order = Order.objects.get()
        self.assertEqual(self.client.get(reverse('myapp:admin_dashboard')).status_code, 302)
        staff = get_user_model().objects.create_superuser(username='test-staff', password='unused-password')
        self.client.force_login(staff)
        self.assertContains(self.client.get(reverse('myapp:admin_dashboard')), 'Store overview')
        self.assertEqual(self.client.get(reverse('admin:myapp_order_changelist'), follow=True).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:myapp_product_changelist'), follow=True).status_code, 200)
        url = reverse('admin:myapp_order_change', args=[order.pk])
        self.assertContains(self.client.get(url), order.order_number)
        response = self.client.post(url, {
            'status': 'cancelled', 'payment_method': 'cash_on_delivery',
            **{key: value for key, value in self.delivery.items()},
            'items-TOTAL_FORMS': '1', 'items-INITIAL_FORMS': '1',
            'items-0-id': order.items.get().pk, 'items-0-order': order.pk,
        })
        self.assertEqual(response.status_code, 302, [response.context['adminform'].form.errors] if response.status_code != 302 else '')
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(self.product.stock, 3)

    def test_add_to_cart_stays_on_storefront_and_updates_badge(self):
        add_url = reverse('myapp:add_to_cart', args=[self.product.pk])
        for url in ('/', '/products/?search=Test', f'/products/{self.product.slug}/'):
            page = self.client.get(url)
            self.assertContains(page, 'data-add-to-cart')
            self.assertContains(page, f'action="{add_url}"')
            self.assertContains(page, 'data-cart-count')
        for count in (1, 2, 3):
            response = self.client.post(add_url, {'quantity': 1}, HTTP_ACCEPT='application/json')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['cart_count'], count)
        response = self.client.post(add_url, {'quantity': 1}, HTTP_ACCEPT='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['cart_count'], 3)
        self.assertContains(self.client.get(reverse('myapp:cart')), self.product.name)

    def test_regular_form_returns_to_shop_and_rejects_external_redirect(self):
        add_url = reverse('myapp:add_to_cart', args=[self.product.pk])
        for return_to, expected in (
            ('/products/?search=Test&sort=price', '/products/?search=Test&sort=price'),
            ('//example.com', f'/products/{self.product.slug}/'),
        ):
            response = self.client.post(add_url, {'return_to': return_to})
            self.assertRedirects(response, expected)


    def test_buy_now_checks_out_selected_quantity_without_clearing_cart(self):
        self.add()
        product = Product.objects.create(
            name='Quick Buy Shirt', slug='quick-buy', description='Cotton', sku='QUICK-M',
            price=Decimal('249.90'), stock=4,
        )
        buy_url = reverse('myapp:buy_now', args=[product.pk])
        detail = self.client.get(reverse('myapp:product_detail', args=[product.slug]))
        self.assertContains(detail, f'formaction="{buy_url}"')
        self.assertContains(detail, 'class="floating-cart" href="/cart/"')
        self.assertEqual(self.client.post(buy_url, {'quantity': 5}).status_code, 302)
        self.assertNotIn('buy_now', self.client.session)
        response = self.client.post(buy_url, {'quantity': 2}, follow=True)
        self.assertContains(response, 'Buy Now checkout')
        self.assertContains(response, 'Quick Buy Shirt')
        self.assertNotContains(response, self.product.name)
        self.quote = response.context['quote']
        result = self.place(response.context['token'])
        self.assertEqual(result.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.items.get().quantity, 2)
        self.assertEqual(order.items.get().product, product)
        self.assertEqual(order.final_price, Decimal('549.80'))
        self.assertEqual(self.client.session['cart'], {str(self.product.pk): 1})

    def test_cart_stepper_updates_line_total_shipping_and_cart_count(self):
        self.add()
        url = reverse('myapp:update_cart_quantity', args=[self.product.pk])
        page = self.client.get(reverse('myapp:cart'))
        self.assertContains(page, 'data-cart-stepper')
        self.assertContains(page, '399.90')
        more = self.client.post(url, {'quantity': 2}, HTTP_ACCEPT='application/json').json()
        self.assertEqual(more['cart_count'], 2)
        self.assertIn('699.80', more['cart_html'])
        self.assertIn('id="shipping">₹0.00', more['cart_html'])
        less = self.client.post(url, {'quantity': 1}, HTTP_ACCEPT='application/json').json()
        self.assertEqual(less['cart_count'], 1)
        self.assertIn('id="total">₹399.90', less['cart_html'])
        rejected = self.client.post(url, {'quantity': 4}, HTTP_ACCEPT='application/json')
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.json()['cart_count'], 1)

    def test_customer_tracks_shipped_order_from_another_browser(self):
        from django.utils import timezone

        self.add()
        receipt = self.place(self.checkout()).url
        order = Order.objects.get()
        order.status = 'shipped'
        order.shipped_at = timezone.now()
        order.courier_name = 'Example Courier'
        order.tracking_number = 'SHIP123'
        order.tracking_url = 'https://example.com/track/SHIP123'
        order.save()

        self.assertContains(self.client.get(receipt), 'Order progress')
        self.assertContains(self.client.get(reverse('myapp:order_history')), 'View &amp; track')
        visitor = Client()
        lookup = reverse('myapp:order_history')
        self.assertEqual(visitor.get(receipt).status_code, 404)
        response = visitor.post(lookup, {'order_number': order.order_number.lower(), 'email': 'TEST@example.com'})
        self.assertContains(response, 'Example Courier')
        self.assertContains(response, 'SHIP123')
        self.assertContains(response, 'Track with courier')
        self.assertContains(response, 'aria-current="step"')
        self.assertNotContains(response, self.delivery['shipping_address'])
        self.assertNotContains(response, self.delivery['phone'])
        rejected = visitor.post(lookup, {'order_number': order.order_number, 'email': 'wrong@example.com'})
        self.assertContains(rejected, 'Order not found')
        self.assertNotContains(rejected, 'SHIP123')

    def test_cancelled_order_tracking_does_not_show_future_delivery(self):
        self.add()
        receipt = self.place(self.checkout()).url
        Order.objects.update(status='cancelled')
        response = self.client.get(receipt)
        self.assertContains(response, 'Cancelled')
        self.assertNotContains(response, '>Delivered</strong>')

    def test_admin_routes_and_login_only_allow_superusers(self):
        User = get_user_model()
        password = 'admin-test-password'
        customer = User.objects.create_user('customer', password=password)
        staff = User.objects.create_user('staff-only', password=password, is_staff=True)
        admin = User.objects.create_superuser('test-admin', password=password)
        dashboard = reverse('myapp:admin_dashboard')
        login = reverse('admin:login')
        route_names = ('myapp:admin_dashboard', 'admin:myapp_order_changelist', 'admin:myapp_order_changelist',
                       'admin:myapp_product_add', 'admin:myapp_shippingsettings_changelist', 'admin:auth_user_changelist')
        for user in (None, customer, staff):
            guest = Client()
            if user:
                guest.force_login(user)
            for name in route_names:
                response = guest.get(reverse(name))
                self.assertEqual(response.status_code, 302, name)
                self.assertTrue(response.url.startswith(login), name)

        for user in (customer, staff):
            guest = Client()
            response = guest.post(login, {'username': user.username, 'password': password, 'next': dashboard})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn('_auth_user_id', guest.session)

        response = self.client.post(login, {'username': admin.username, 'password': password, 'next': dashboard}, follow=True)
        self.assertContains(response, 'Store overview')
        self.assertContains(response, 'Low stock')
        self.assertContains(self.client.get(dashboard + '?period=7'), 'Paid revenue · 7 days')
        self.assertEqual(self.client.get(reverse('admin:myapp_product_add')).status_code, 200)
        self.client.post(reverse('admin:logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_manual_order_reserves_stock_and_only_terminal_unpaid_order_can_be_deleted(self):
        admin = get_user_model().objects.create_superuser('manual-admin', password='unused-password')
        self.client.force_login(admin)
        url = reverse('admin:myapp_order_add')
        self.assertContains(self.client.get(url), 'Create COD order')
        data = {
            **self.delivery, 'lines-TOTAL_FORMS': '2', 'lines-INITIAL_FORMS': '0',
            'lines-0-product': self.product.pk, 'lines-0-quantity': '1',
            'lines-1-product': self.product.pk, 'lines-1-quantity': '3',
        }
        rejected = self.client.post(url, data)
        self.assertContains(rejected, 'Product availability or pricing changed')
        self.assertFalse(Order.objects.exists())

        data['lines-1-quantity'] = '1'
        result = self.client.post(url, data)
        self.assertEqual(result.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.items.get().quantity, 2)
        self.assertEqual(order.final_price, Decimal('699.80'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
        delete = reverse('admin:myapp_order_delete', args=[order.pk])
        self.assertEqual(self.client.get(delete).status_code, 403)

        change = self.client.post(result.url, {
            **self.delivery, 'status': 'cancelled', 'payment_method': 'cash_on_delivery',
            'items-TOTAL_FORMS': '1', 'items-INITIAL_FORMS': '1',
            'items-0-id': order.items.get().pk, 'items-0-order': order.pk,
        })
        self.assertEqual(change.status_code, 302)
        self.assertEqual(self.client.post(delete, {'post': 'yes'}).status_code, 302)
        self.assertFalse(Order.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

    def test_admin_can_create_edit_and_delete_a_coupon(self):
        admin = get_user_model().objects.create_superuser('coupon-admin', password='unused-password')
        self.client.force_login(admin)
        data = {'code': 'desk50', 'amount': '50', 'minimum_subtotal': '300', 'is_active': 'on'}
        response = self.client.post(reverse('admin:myapp_coupon_add'), data)
        self.assertEqual(response.status_code, 302)
        coupon = Coupon.objects.get(code='DESK50')
        data['amount'] = '75'
        change = reverse('admin:myapp_coupon_change', args=[coupon.pk])
        self.assertEqual(self.client.post(change, data).status_code, 302)
        coupon.refresh_from_db()
        self.assertEqual(coupon.amount, Decimal('75.00'))
        delete = reverse('admin:myapp_coupon_delete', args=[coupon.pk])
        self.assertEqual(self.client.post(delete, {'post': 'yes'}).status_code, 302)
        self.assertFalse(Coupon.objects.exists())

    def test_admin_management_pages_render_directly_in_store_panel(self):
        admin = get_user_model().objects.create_superuser('panel-admin', password='unused-password')
        self.client.force_login(admin)
        urls = {
            'admin:myapp_order_changelist': '/admin/orders/',
            'admin:myapp_product_changelist': '/admin/products/',
            'admin:myapp_category_changelist': '/admin/categories/',
            'admin:myapp_coupon_changelist': '/admin/coupons/',
            'admin:myapp_productreview_changelist': '/admin/reviews/',
            'admin:myapp_contactmessage_changelist': '/admin/messages/',
            'admin:myapp_shippingsettings_changelist': '/admin/settings/',
            'admin:auth_user_changelist': '/admin/customers/',
            'admin:myapp_order_add': '/admin/orders/add/',
            'admin:myapp_product_add': '/admin/products/add/',
            'admin:myapp_category_add': '/admin/categories/add/',
        }
        for name, url in urls.items():
            with self.subTest(route=name):
                self.assertEqual(reverse(name), url)
                response = self.client.get(url)
                self.assertContains(response, 'id="dashboard-sidebar"')
                self.assertContains(response, 'class="admin-navbar"')
        self.assertContains(self.client.get('/admin/products/'), 'Restock')

    def test_admin_can_create_category_add_edit_restock_and_delete_product(self):
        admin = get_user_model().objects.create_superuser('inventory-admin', password='unused-password')
        restock = reverse('admin:myapp_product_restock', args=[self.product.pk])
        self.assertEqual(self.client.post(restock, {'quantity': 4}).status_code, 302)
        self.client.force_login(admin)
        categories = reverse('admin:myapp_category_add')
        self.assertEqual(self.client.post(categories, {'name': 'New Catalog', 'slug': 'new-catalog', 'is_active': 'on'}).status_code, 302)
        category = Category.objects.get(slug='new-catalog')
        product_data = {
            'name': 'Panel Product', 'slug': 'panel-product', 'sku': 'PANEL-M',
            'category': category.pk, 'description': 'Created from the dashboard',
            'price': '499.00', 'stock': '2', 'size': 'M', 'is_active': 'on',
            'images-TOTAL_FORMS': '0', 'images-INITIAL_FORMS': '0',
        }
        self.assertEqual(self.client.post(reverse('admin:myapp_product_add'), product_data).status_code, 302)
        product = Product.objects.get(slug='panel-product')
        restock = reverse('admin:myapp_product_restock', args=[product.pk])
        self.assertContains(self.client.get(restock), 'id="dashboard-sidebar"')
        self.assertEqual(self.client.post(restock, {'quantity': 3}).status_code, 302)
        product.refresh_from_db()
        self.assertEqual(product.stock, 5)
        self.assertEqual(self.client.post(restock, {'quantity': 0}).status_code, 200)
        product_data.update(price='549.00', stock='5')
        change = reverse('admin:myapp_product_change', args=[product.pk])
        self.assertEqual(self.client.post(change, product_data).status_code, 302)
        product.refresh_from_db()
        self.assertEqual(product.price, Decimal('549.00'))
        delete = reverse('admin:myapp_product_delete', args=[product.pk])
        self.assertContains(self.client.get(delete), 'id="dashboard-sidebar"')
        self.assertEqual(self.client.post(delete, {'post': 'yes'}).status_code, 302)
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())

    def test_order_confirmation_email_is_sent_once_after_commit(self):
        from django.core import mail
        from django.test import override_settings

        with override_settings(
            ORDER_EMAIL_ENABLED=True,
            EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
            DEFAULT_FROM_EMAIL='orders@example.com',
            STORE_PUBLIC_URL='https://shop.example.com',
        ):
            self.add()
            token = self.checkout()
            with self.captureOnCommitCallbacks(execute=True):
                response = self.place(token)
            order = Order.objects.get()
            self.assertIsNotNone(order.confirmation_email_sent_at)
            self.assertEqual(len(mail.outbox), 1)
            email = mail.outbox[0]
            self.assertEqual(email.to, [self.delivery['customer_email']])
            self.assertIn(order.order_number, email.subject)
            self.assertIn('https://shop.example.com/orders/', email.body)
            self.assertNotIn(self.delivery['shipping_address'], email.body)
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.place(token).url, response.url)
            self.assertEqual(len(mail.outbox), 1)

    def test_policy_links_and_store_support_details(self):
        from .models import StoreContactSettings

        homepage = self.client.get(reverse('myapp:home'))
        for slug in ('terms', 'privacy', 'shipping', 'returns'):
            url = reverse('myapp:store_policy', args=[slug])
            self.assertContains(homepage, url)
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get('/policies/missing/').status_code, 404)
        contact_url = reverse('myapp:contact')
        self.assertNotContains(self.client.get(contact_url), 'wa.me/919876543210')
        StoreContactSettings.objects.create(pk=1, phone='+919123456789', email='support@example.com')
        response = self.client.get(contact_url)
        self.assertContains(response, 'tel:+919123456789')
        self.assertContains(response, 'mailto:support@example.com')

    def test_razorpay_payment_uses_server_amount_and_requires_capture(self):
        import hashlib
        import hmac
        from unittest.mock import patch
        from django.test import override_settings

        with override_settings(RAZORPAY_KEY_ID='rzp_test_sample', RAZORPAY_KEY_SECRET='test-secret'):
            self.add()
            token = self.checkout()
            response = self.place(token, payment_method='razorpay')
            order = Order.objects.get()
            self.assertFalse(order.is_paid)
            self.assertContains(self.client.get(response.url), 'razorpay-payment')
            start = reverse('myapp:payment_start', args=[order.pk])
            verify = reverse('myapp:payment_verify', args=[order.pk])
            self.assertEqual(Client().post(start, {'token': token}).status_code, 404)
            with patch('myapp.razorpay.request_api', return_value={'id': 'order_test1', 'currency': 'INR', 'amount': 39990}) as api:
                details = self.client.post(start, {'token': token, 'amount': 1}).json()
                self.assertEqual(details['amount'], 39990)
                self.assertEqual(api.call_args.args[1]['amount'], 39990)
                self.assertEqual(self.client.post(start, {'token': token}).json()['order_id'], 'order_test1')
                self.assertEqual(api.call_count, 1)
            fields = {'token': token, 'razorpay_payment_id': 'pay_test1', 'razorpay_order_id': 'order_test1'}
            self.assertEqual(self.client.post(verify, {**fields, 'razorpay_signature': 'bad'}).status_code, 400)
            fields['razorpay_signature'] = hmac.new(b'test-secret', b'order_test1|pay_test1', hashlib.sha256).hexdigest()
            payment = {'id': 'pay_test1', 'order_id': 'order_test1', 'currency': 'INR', 'amount': 39990}
            with patch('myapp.razorpay.request_api', return_value={**payment, 'status': 'authorized'}):
                self.assertEqual(self.client.post(verify, fields).status_code, 409)
            with patch('myapp.razorpay.request_api', return_value={**payment, 'status': 'captured', 'amount': 100}):
                self.assertEqual(self.client.post(verify, fields).status_code, 409)
            with patch('myapp.razorpay.request_api', return_value={**payment, 'status': 'captured'}):
                self.assertEqual(self.client.post(verify, fields).json()['redirect'], response.url)
            order.refresh_from_db()
            self.assertTrue(order.is_paid)
            self.assertEqual(order.status, 'confirmed')

    def test_signed_razorpay_webhook_is_idempotent(self):
        import hashlib
        import hmac
        import json
        from django.test import override_settings

        with override_settings(RAZORPAY_KEY_ID='rzp_test_sample', RAZORPAY_KEY_SECRET='sample', RAZORPAY_WEBHOOK_SECRET='hook-secret'):
            self.add()
            self.place(self.checkout(), payment_method='razorpay')
            order = Order.objects.get()
            Order.objects.filter(pk=order.pk).update(razorpay_order_id='order_hook', razorpay_mode='test')
            payment = {'id': 'pay_hook', 'order_id': 'order_hook', 'currency': 'INR', 'amount': 39990, 'status': 'captured'}
            body = json.dumps({'event': 'payment.captured', 'payload': {'payment': {'entity': payment}}}).encode()
            signature = hmac.new(b'hook-secret', body, hashlib.sha256).hexdigest()
            url = reverse('myapp:razorpay_webhook')
            hook = Client(enforce_csrf_checks=True)
            self.assertEqual(hook.post(url, body, content_type='application/json').status_code, 400)
            for _ in range(2):
                self.assertEqual(hook.post(url, body, content_type='application/json', HTTP_X_RAZORPAY_SIGNATURE=signature).status_code, 204)
            order.refresh_from_db()
            self.assertEqual(order.razorpay_payment_id, 'pay_hook')
            self.assertTrue(order.is_paid)

    def test_checkout_shows_razorpay_availability(self):
        from django.test import override_settings

        self.add()
        with override_settings(RAZORPAY_KEY_ID='', RAZORPAY_KEY_SECRET=''):
            unavailable = self.client.get(reverse('myapp:checkout'))
            self.assertContains(unavailable, 'Pay online with Razorpay')
            self.assertContains(unavailable, 'disabled aria-describedby="razorpay-availability"')
            self.assertContains(unavailable, 'Online payment is currently unavailable.')
        with override_settings(RAZORPAY_KEY_ID='rzp_test_sample', RAZORPAY_KEY_SECRET='sample'):
            available = self.client.get(reverse('myapp:checkout'))
            self.assertContains(available, 'Pay online with Razorpay (test mode)')
            self.assertNotContains(available, 'disabled aria-describedby="razorpay-availability"')

    def test_homepage_hero_uses_real_products_and_admin_can_pin_both_cards(self):
        from .models import HomepageSettings, ProductImage

        ProductImage.objects.create(product=self.product, image='products/tee.jpg', alt_text='Tee photo', is_primary=True)
        combo_category = Category.objects.create(name='Combo', slug='combo')
        combo = Product.objects.create(
            name='New Combo', slug='new-combo', description='A set', sku='COMBO-S',
            price=Decimal('500.00'), stock=2, category=combo_category,
        )
        ProductImage.objects.create(product=combo, image='products/combo.jpg', is_primary=True)

        home = self.client.get(reverse('myapp:home'))
        self.assertEqual(home.context['hero_primary'], self.product)
        self.assertEqual(home.context['hero_secondary'], combo)
        self.assertContains(home, 'class="hb-card hb-card-1" href="/products/test-tee/"')
        self.assertContains(home, 'class="hb-card hb-card-2" href="/products/new-combo/"')
        self.assertContains(home, '/media/products/tee.jpg')
        self.assertNotContains(home, 'picsum.photos/seed/hbcard')

        admin = get_user_model().objects.create_superuser('hero-admin', password='unused-password')
        self.client.force_login(admin)
        url = reverse('admin:myapp_homepagesettings_add')
        duplicate = self.client.post(url, {'primary_product': combo.pk, 'secondary_product': combo.pk})
        self.assertContains(duplicate, 'Choose a different product')
        result = self.client.post(url, {'primary_product': combo.pk, 'secondary_product': self.product.pk})
        self.assertEqual(result.status_code, 302)
        self.assertEqual(HomepageSettings.objects.get(pk=1).primary_product, combo)
        self.assertEqual(self.client.get(reverse('myapp:home')).context['hero_primary'], combo)
        Product.objects.filter(pk=combo.pk).update(stock=0)
        self.assertNotContains(self.client.get(reverse('myapp:home')), 'class="hb-card hb-card-1" href="/products/new-combo/"')

