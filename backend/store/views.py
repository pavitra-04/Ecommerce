from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated,AllowAny
from django.contrib.auth.models import User
from django.conf import settings
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from google.auth.exceptions import GoogleAuthError
import uuid
import secrets
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from django.core.mail import send_mail
from django.contrib.auth.hashers import make_password, check_password
from .serializers import (
    RegisterSerializer,
    UserSerializer,
    VerifyOTPSerializer,
    ResendOTPSerializer,
    ProductSerializer,
    CategorySerializer,
    CartItemSerializer,
    CartSerializer,
)
from .models import Product, Category, Cart, CartItem, Order, OrderItem, EmailOTP
@api_view(['GET'])
def get_products(request):
    products=Product.objects.all()
    serializer=ProductSerializer(products,many=True)
    return Response(serializer.data)

@api_view(['GET'])
def get_categories(request):
    categories=Category.objects.all()
    serializer=CategorySerializer(categories,many=True)
    return Response(serializer.data)

@api_view(['GET'])
def get_product(request,pk):
    try:
        product=Product.objects.get(id=pk)
        serializer=ProductSerializer(product,context={'request':request})
        return Response(serializer.data)
    except Product.DoesNotExist:
        return Response({'error': 'Product not found'},status=404)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_cart(request):
    cart,created=Cart.objects.get_or_create(user=request.user)
    serializer=CartSerializer(cart)
    return Response(serializer.data)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_to_cart(request):
    product_id=request.data.get('product_id')
    print("Received product ID:", product_id)
    print("Available product IDs:", list(Product.objects.values_list('id', flat=True)))
    product=Product.objects.get(id=product_id)
    cart,created=Cart.objects.get_or_create(user=request.user)
    item,created=CartItem.objects.get_or_create(cart=cart,product=product)
    if not created:
        item.quantity+=1
        item.save()
    return Response({'message':'Product added to cart',"cart":CartSerializer(cart).data})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_cart_quantity(request):
    item_id=request.data.get('item_id')
    quantity=request.data.get('quantity')
    if not item_id or quantity is None:
        return Response({'error':'Item ID and quantity are required'},status=400)
    try:
        item=CartItem.objects.get(id=item_id)
        if int(quantity)<1:
            item.delete()
            return Response({'error':'Quantity must be atleast 1'},status=400)
        item.quantity=quantity
        item.save()
        serializer=CartItemSerializer(item)
        return Response(serializer.data)
    except CartItem.DoesNotExist:
        return Response({'error':'Cart item not found'},status=400)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def remove_from_cart(request):
    item_id=request.data.get('item_id')
    CartItem.objects.filter(id=item_id).delete()
    return Response({'message':'Item removed from cart'})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_order(request):
    try:
        data = request.data
        name = data.get('name')
        address = data.get('address')
        phone = data.get('phone')
        payment_method = data.get('payment_method','COD')

        #validate Phone Number
        if not phone.isdigit() or len(phone) < 10:
            return Response({'error': 'Invalid phone number'}, status=400)
        
        # Get user's cart
        cart , created = Cart.objects.get_or_create(user=request.user)
        if not cart.items.exists():
            return Response({'error': 'Cart is empty'}, status=400)
        
        total = sum([item.product.price * item.quantity for item in cart.items.all()])

        order = Order.objects.create(user =request.user, total_amount=total,)

        for item in cart.items.all():
            OrderItem.objects.create(
                order=order,
                product=item.product,
                quantity=item.quantity,
                price=item.product.price
            )
        # Clear the cart
        cart.items.all().delete()
        return Response({'message': 'Order placed successfully', 'order_id': order.id})
    except Exception as e:
        return Response({'error': str(e)}, status=500)
def _send_verification_otp(user):
    """Invalidate old OTPs, create a fresh hashed 6-digit OTP, and email it."""
    EmailOTP.objects.filter(user=user, is_used=False).update(is_used=True)

    otp = f"{secrets.randbelow(1_000_000):06d}"
    EmailOTP.objects.create(
        user=user,
        code_hash=make_password(otp),
        expires_at=timezone.now() + timedelta(minutes=10),
    )

    send_mail(
        subject="Verify your SonaCart email",
        message=f"Your SonaCart verification code is: {otp}\n\nThis code expires in 10 minutes.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
@api_view(['POST'])
@permission_classes([AllowAny])
def register_view(request):
    serializer = RegisterSerializer(data=request.data)
    if serializer.is_valid():
        with transaction.atomic():
            user = serializer.save()
            _send_verification_otp(user)
        return Response(
            {
                "message": "Account created. Please verify the OTP sent to your email.",
                "email": user.email,
            },
            status=status.HTTP_201_CREATED,
        )
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

def _generate_unique_username(email):
    """Build a unique username (<=150 chars) from an email address."""
    base = (email.split('@')[0] or 'user')[:140]
    username = base
    while User.objects.filter(username=username).exists():
        username = f"{base}_{uuid.uuid4().hex[:6]}"
    return username


@api_view(['POST'])
@permission_classes([AllowAny])
def google_login(request):
    """Verify a Google ID token, find/create the user, and return SimpleJWT tokens."""
    if not settings.GOOGLE_CLIENT_ID:
        return Response(
            {'error': 'GOOGLE_CLIENT_ID is not configured on the server'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    credential = request.data.get('credential')
    if not credential:
        return Response(
            {'error': 'Google credential is required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        idinfo = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )
    except (ValueError, GoogleAuthError):
        return Response(
            {'error': 'Invalid or expired Google token'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    email = idinfo.get('email')
    if not email or not idinfo.get('email_verified'):
        return Response(
            {'error': 'Google account email is not verified'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.filter(email__iexact=email).first()
    if not user:
        user = User(
            username=_generate_unique_username(email),
            email=email,
            first_name=idinfo.get('given_name', '')[:150],
            last_name=idinfo.get('family_name', '')[:150],
        )
        user.set_unusable_password()
        user.save()
    elif not user.is_active:
        return Response(
            {'error': 'User account is disabled'},
            status=status.HTTP_403_FORBIDDEN,
        )

    refresh = RefreshToken.for_user(user)
    return Response({
        'access': str(refresh.access_token),
        'refresh': str(refresh),
        'user': UserSerializer(user).data,
    })
@api_view(['POST'])
@permission_classes([AllowAny])
def verify_otp(request):
    """Verify the 6-digit email OTP, activate the user, and return JWT tokens."""
    serializer = VerifyOTPSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    email = serializer.validated_data['email']
    otp = serializer.validated_data['otp']

    user = User.objects.filter(email__iexact=email).first()
    if not user:
        return Response({'error': 'Invalid email or OTP'}, status=status.HTTP_400_BAD_REQUEST)
    if user.is_active:
        return Response({'error': 'Email is already verified. Please log in.'}, status=status.HTTP_400_BAD_REQUEST)

    otp_record = EmailOTP.objects.filter(user=user, is_used=False).order_by('-created_at').first()
    if not otp_record:
        return Response({'error': 'No active OTP found. Please request a new one.'}, status=status.HTTP_400_BAD_REQUEST)

    if otp_record.is_expired():
        return Response({'error': 'OTP has expired. Please request a new one.'}, status=status.HTTP_400_BAD_REQUEST)

    if otp_record.attempts >= 5:
        return Response(
            {'error': 'Too many invalid attempts. Please request a new OTP.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not check_password(otp, otp_record.code_hash):
        otp_record.attempts += 1
        otp_record.save(update_fields=['attempts'])
        remaining = 5 - otp_record.attempts
        return Response(
            {'error': f'Invalid OTP. {remaining} attempts remaining.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        otp_record.is_used = True
        otp_record.save(update_fields=['is_used'])
        user.is_active = True
        user.save(update_fields=['is_active'])

    refresh = RefreshToken.for_user(user)
    return Response({
        'message': 'Email verified successfully!',
        'access': str(refresh.access_token),
        'refresh': str(refresh),
        'user': UserSerializer(user).data,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def resend_otp(request):
    """Send a fresh OTP to an unverified user after a 60-second cooldown."""
    serializer = ResendOTPSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    email = serializer.validated_data['email']
    user = User.objects.filter(email__iexact=email).first()
    if not user or user.is_active:
        return Response(
            {'error': 'Account not found or already verified.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    latest_otp = EmailOTP.objects.filter(user=user).order_by('-created_at').first()
    if latest_otp:
        elapsed = timezone.now() - latest_otp.created_at
        if elapsed < timedelta(seconds=60):
            wait_seconds = 60 - int(elapsed.total_seconds())
            return Response(
                {'error': f'Please wait {wait_seconds} seconds before requesting a new OTP.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

    _send_verification_otp(user)
    return Response({'message': 'A new OTP has been sent to your email.'})