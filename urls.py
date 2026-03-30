from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    # 🔹 HOME PAGE
    path("", views.home, name="home"),

    # 🔹 Authentication
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_user, name="logout"),

    # 🔹 Men / Women / Suggestion pages
    path("men/", views.men_page, name="men_page"),
    path("men-collection/", views.men_page, name="men_collection"),
    path("man/", views.men_page, name="man_html"),
    path("women/", views.women_page, name="women_page"),
    path("suggestion/", views.suggestion_page, name="suggestion_page"),

    # 🔹 Dataset APIs
    path("api/men-products/", views.api_men_products, name="api_men_products"),
    path("api/women-products/", views.api_women_products, name="api_women_products"),
    path("api/recommend/", views.recommend_api, name="api_recommend"),

    # 🔹 Cart & Wishlist pages
    path("cart/", views.cart_page, name="cart_page"),
    path("wishlist/", views.wishlist_view, name="wishlist"),

    # 🔹 Cart & Wishlist AJAX
    path("api/add-to-cart/", views.add_to_cart, name="add_to_cart"),
    path("api/add-to-wishlist/", views.add_to_wishlist, name="add_to_wishlist"),
    path("api/remove-from-wishlist/", views.remove_from_wishlist, name="remove_from_wishlist"),

    # 🔹 Cart update & remove
    path("cart/update/<str:item_id>/", views.update_cart_quantity, name="update_cart_quantity"),
    path("cart/remove/<str:item_id>/", views.remove_from_cart, name="remove_from_cart"),

    # 🔹 Buy now / Orders
    path("buy-now/<str:source>/<str:product_id>/", views.buy_now, name="buy_now"),
    path("orders/", views.orders_page, name="orders_page"),
    path("place-order/", views.place_order, name="place_order"),

    # 🔹 Admin dashboard
    path("admin-dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("api/admin/user-details/<int:user_id>/", views.get_user_details, name="get_user_details"),
    path("api/admin/order-details/<int:order_id>/", views.get_order_details, name="get_order_details"),
    path("api/admin/item-details/<int:item_id>/", views.get_item_details, name="get_item_details"),
    path("api/admin/delete-order/<int:order_id>/", views.delete_order, name="delete_order"),
    path("api/admin/delete-item/<int:item_id>/", views.delete_item, name="delete_item"),
    path("api/orders/<int:order_id>/update-status/", views.update_order_status, name="update_order_status"),
    path("api/items/<int:item_id>/update-status/", views.update_item_status, name="update_item_status"),

    # 🔹 Sell / Buy DB
    path("sell/", views.sell_clothes_db, name="sell_clothes"),
    path("buy-db/", views.buy_clothes_db, name="buy_clothes_db"),
    path("buy/", views.buy_clothes_db, name="buy_clothes"),

    # ---- Compatibility routes for old templates ----
    path("api/db-add-to-wishlist/", views.add_to_wishlist, name="db_add_to_wishlist"),
    path("checkout/", views.cart_page, name="checkout"),
    path("api/move-to-cart/", views.move_to_cart, name="move_to_cart"),
  # ---- Compatibility alias for old templates ----
    path("api/db-add-to-cart/", views.add_to_cart, name="db_add_to_cart"),
    path("register/", views.register_view, name="register"),
    path("seller/items/", views.seller_items, name="seller_items"),
    path("seller/items/delete/<int:item_id>/", views.delete_item, name="delete_item"),
    path("seller/items/edit/<int:item_id>/", views.edit_item, name="edit_item"),
    path("chat/<int:product_id>/", views.chat_view, name="chat"),



]

# serve media in DEBUG
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
