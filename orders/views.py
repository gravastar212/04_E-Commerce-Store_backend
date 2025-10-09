from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from products.models import Product
from .models import Order, OrderItem
from .serializers import OrderSerializer
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.http.response import HttpResponse
from django.shortcuts import redirect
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

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_checkout_session(request):
    """
    Create a Stripe Checkout Session for an order.
    Expected JSON: {"order_id": 123}
    """
    data = request.data
    order_id = data.get('order_id')
    try:
        order = Order.objects.get(id=order_id, user=request.user)
    except Order.DoesNotExist:
        return Response({"error": "Order not found."}, status=404)

    if order.paid:
        return Response({"error": "Order already paid."}, status=400)

    # Build line items for Stripe (one item with total to keep it simple)
    session = stripe.checkout.Session.create(
        payment_method_types=['card'],
        line_items=[{
            'price_data': {
                'currency': 'usd',
                'product_data': {'name': f'Order {order.id}'},
                'unit_amount': int(order.total_amount * 100),  # amount in cents
            },
            'quantity': 1,
        }],
        mode='payment',
        success_url=request.build_absolute_uri('/checkout/success/') + '?session_id={CHECKOUT_SESSION_ID}',
        cancel_url=request.build_absolute_uri('/checkout/cancelled/'),
    )
    # Save Stripe session id on the order to verify later
    order.stripe_session_id = session.id
    order.save()
    return Response({'sessionId': session.id, 'publicKey': settings.STRIPE_PUBLISHABLE_KEY})

@csrf_exempt
def stripe_webhook(request):
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    endpoint_secret = settings.STRIPE_ENDPOINT_SECRET  # from .env
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, endpoint_secret
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        return HttpResponse(status=400)
    # Handle the checkout.session.completed event
    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        # Fulfill the purchase: mark order as paid
        try:
            order = Order.objects.get(stripe_session_id=session['id'])
            order.paid = True
            order.save()
        except Order.DoesNotExist:
            pass
    return HttpResponse(status=200)

def success_view(request):
    return redirect('/#/checkout-success')

def cancel_view(request):
    return redirect('/#/checkout-cancel')