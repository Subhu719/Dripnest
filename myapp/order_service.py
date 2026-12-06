from django.db.models import F, Q

from .models import OrderItem, Product


class StockChanged(Exception):
    pass


def reserve_order_items(order, items):
    """Reserve inventory and save the order lines within the caller's transaction."""
    lines = []
    for item in sorted(items, key=lambda entry: entry['product'].pk):
        product = item['product']
        quantity = item['quantity']
        updated = Product.objects.filter(
            pk=product.pk, stock__gte=quantity, is_active=True,
            price=product.price, discount_price=product.discount_price,
        ).filter(Q(category__isnull=True) | Q(category__is_active=True)).update(stock=F('stock') - quantity)
        if not updated:
            raise StockChanged
        lines.append(OrderItem(
            order=order, product=product, product_name=product.name,
            product_price=item['unit_price'], quantity=quantity,
            product_size=product.size, product_sku=product.sku,
        ))
    OrderItem.objects.bulk_create(lines)
