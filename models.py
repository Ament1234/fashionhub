from django.db import models
from django.conf import settings

User = settings.AUTH_USER_MODEL


class ThriftedItem(models.Model):
    CONDITION_CHOICES = [
        ('new', 'New with Tags'),
        ('excellent', 'Excellent'),
        ('good', 'Good'),
        ('fair', 'Fair'),
    ]

    SHIPPING_CHOICES = [
        ('seller', 'Seller ships'),
        ('pickup', 'Local Pickup'),
    ]

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('sold', 'Sold'),
        ('rejected', 'Rejected'),
    ]

    seller = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    brand = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100)
    condition = models.CharField(max_length=20, choices=CONDITION_CHOICES)
    size = models.CharField(max_length=20)
    color = models.CharField(max_length=50)

    original_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)

    shipping_method = models.CharField(max_length=20, choices=SHIPPING_CHOICES)
    shipping_cost = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    location = models.CharField(max_length=255)
    contact_email = models.EmailField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def main_image_url(self):
        img = self.images.filter(is_main=True).first()
        if img and img.image and img.image.name:
            return img.image.url
        return "/static/img/placeholder.png"

    def __str__(self):
        return self.title


class ThriftedImage(models.Model):
    item = models.ForeignKey(
        ThriftedItem,
        related_name="images",
        on_delete=models.CASCADE
    )
    image = models.ImageField(upload_to="thrift_items/")
    is_main = models.BooleanField(default=False)

from django.db import models
from django.contrib.auth.models import User

class Order(models.Model):
    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Confirmed", "Confirmed"),
        ("Shipped", "Shipped"),
        ("Delivered", "Delivered"),
        ("Cancelled", "Cancelled"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    product_source = models.CharField(max_length=10)
    product_id = models.CharField(max_length=50)
    product_name = models.CharField(max_length=255)
    product_image = models.URLField(blank=True)
    price = models.FloatField()
    quantity = models.IntegerField(default=1)

    address = models.TextField()
    phone = models.CharField(max_length=20)
    payment_method = models.CharField(max_length=50)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Pending")

    created_at = models.DateTimeField(auto_now_add=True)

    def total_price(self):
        return self.price * self.quantity

    def __str__(self):
        return f"Order #{self.id} - {self.user.username}"
from django.contrib.auth.models import User

class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)

class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product_source = models.CharField(max_length=10, default='csv')  # 'csv' or 'db'
    product_id = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    image_url = models.CharField(max_length=500)
    price = models.FloatField()
    size = models.CharField(max_length=10)
    quantity = models.IntegerField(default=1)
class Wishlist(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)

class WishlistItem(models.Model):
    wishlist = models.ForeignKey(Wishlist, on_delete=models.CASCADE, related_name="items")
    product_source = models.CharField(max_length=10)  # csv / db
    product_id = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    image_url = models.CharField(max_length=500)
    price = models.FloatField()
    size = models.CharField(max_length=10, default="M")
from django.contrib.auth.models import User
from django.db import models

class UserProfile(models.Model):
    ROLE_CHOICES = (
        ('customer', 'Customer'),
        ('seller', 'Seller'),
    )

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='customer')
    agreed_terms = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username} - {self.role}"
