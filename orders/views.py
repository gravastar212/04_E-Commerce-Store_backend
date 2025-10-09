from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from products.models import Product
from .models import Order, OrderItem
from .serializers import OrderSerializer
from django.conf import settings
import stripe

stripe.api_key = settings.STRIPE_SECRET_KEY

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_order(request):
    """
    Create an Order for the current user from cart items.
    Expected JSON: {"items": [{"product_id": 1, "quantity": 2}, ...]}
    """
    user = request.user
    data = request.data
    items = data.get('items', [])
    if not items:
        return Response({"error": "No items provided"}, status=400)

    order = Order.objects.create(user=user, total_amount=0, paid=False)
    total = 0
    for item in items:
        try:
            product = Product.objects.get(id=item['product_id'])
        except Product.DoesNotExist:
            return Response({"error": f"Product {item['product_id']} not found."}, status=404)
        quantity = int(item.get('quantity', 1))
        line_total = product.price * quantity
        OrderItem.objects.create(order=order, product=product, quantity=quantity, unit_price=product.price)
        total += line_total
    order.total_amount = total
    order.save()
    serializer = OrderSerializer(order)
    return Response(serializer.data)
