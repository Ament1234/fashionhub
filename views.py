# yourapp/views.py
import csv
import os
import json
import logging
import datetime
import random

from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST, require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.middleware.csrf import get_token
from django.contrib import messages
from django.contrib.auth import authenticate, login, get_user_model, logout
from django.contrib.auth.decorators import login_required

# Import your DB-backed models/forms used by the new sell/buy views
from .models import ThriftedItem, ThriftedImage
from .forms import ThriftedItemForm
from .recommender import detect_skin_tone_from_image_file, detect_gender_from_image_file, recommend_outfits

from django.shortcuts import redirect
from django.contrib.auth.decorators import login_required
from .models import Order
from .models import Cart, CartItem
from .models import Wishlist, WishlistItem

from django.contrib.auth.models import User
from .models import UserProfile
from django.contrib import messages

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone



@csrf_exempt
def register_view(request):
    if request.method != "POST":
        return redirect("home")

    email = (request.POST.get("identifier") or "").strip().lower()
    password = request.POST.get("password") or ""
    full_name = (request.POST.get("full_name") or "").strip()
    user_type = request.POST.get("user_type", "customer")  # customer / seller
    agreed = request.POST.get("agree_all") == "on"

    if not email or not password:
        messages.error(request, "Email and password required")
        return redirect("home")

    if user_type == "seller" and not agreed:
        messages.error(request, "You must accept seller agreement")
        return redirect("home")

    # Check if email already exists
    if User.objects.filter(email=email).exists():
        messages.error(request, "A user with this email already exists")
        return redirect("home")

    # ✅ CREATE USER (email = username)
    user = User.objects.create_user(
        username=email,        # IMPORTANT
        email=email,
        password=password
    )

    # Save name
    if full_name:
        parts = full_name.split(" ", 1)
        user.first_name = parts[0]
        if len(parts) > 1:
            user.last_name = parts[1]
        user.save()

    # Create user profile
    UserProfile.objects.create(
        user=user,
        role="seller" if user_type == "seller" else "customer",
        agreed_terms=agreed if user_type == "seller" else False
    )

    login(request, user)

    if user_type == "seller":
        return redirect("sell_clothes")

    return redirect("home")


# Set up logger
logger = logging.getLogger(__name__)



# ---- Helper: read CSV and normalize rows ----
def load_styles_csv(only_gender=None):
    """
    Read styles.csv from the project. Prefer yourapp/data/styles.csv but fall back
    to BASE_DIR/dataset/styles.csv if needed. Returns list of normalized dicts.
    If only_gender is provided (e.g. "men", "women"), only rows with that
    gender (or synonyms like "male", "boys", "girls") are returned.
    """
    rows = []

    primary_path = os.path.join(settings.BASE_DIR, "yourapp", "data", "styles.csv")
    fallback_path = os.path.join(settings.BASE_DIR, "dataset", "styles.csv")
    csv_path = primary_path if os.path.exists(primary_path) else (
        fallback_path if os.path.exists(fallback_path) else None
    )

    if not csv_path:
        return rows

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            gender = (row.get("gender") or row.get("Gender") or "").strip().lower()

            # filter by gender if requested
            if only_gender:
                wanted = only_gender.lower()
                allowed = {wanted, wanted + "s"}

                if wanted == "men":
                    allowed.update({"man", "male", "m"})
                elif wanted == "women":
                    allowed.update({"woman", "female", "f"})

                if gender not in allowed:
                    continue

            item_id = (
                row.get("id")
                or row.get("itemid")
                or row.get("product_id")
                or ""
            ).strip()
            name = (
                row.get("productDisplayName")
                or row.get("product_name")
                or row.get("title")
                or row.get("name")
                or ""
            ).strip()
            articleType = (
                row.get("articleType")
                or row.get("article_type")
                or row.get("article")
                or ""
            ).strip()
            baseColour = (
                row.get("baseColour")
                or row.get("base_colour")
                or row.get("color")
                or ""
            ).strip()
            usage = (row.get("usage") or row.get("category") or "").strip()
            season = (row.get("season") or "").strip()

            # try common image column names
            image_url = (
                row.get("image_url")
                or row.get("image")
                or row.get("image_link")
                or ""
            ).strip()
            if not image_url and item_id:
                # fallback to expected media location
                image_url = f"/media/fashion/images/{item_id}.jpg"

            badge = (row.get("discount") or row.get("badge") or None)
            price = (row.get("price") or None)

            rows.append(
                {
                    "id": item_id,
                    "productDisplayName": name,
                    "articleType": articleType,
                    "baseColour": baseColour,
                    "usage": usage,
                    "season": season,
                    "image_url": image_url,
                    "badge": badge,
                    "price": price,
                    "gender": gender,
                    "_raw": row,
                }
            )
    return rows


# ---- Views ----
def home(request):
    """
    Renders the main homepage (home.html). Loads a small set of featured items from CSV.
    """
    featured_items = []
    men_count = 0
    women_count = 0

    rows = load_styles_csv()  # load all available rows
    for row in rows:
        g = row.get("gender", "").lower()
        if g in ("men", "man", "male", "m"):
            men_count += 1
        elif g in ("women", "woman", "female", "f"):
            women_count += 1

        # show up to 15 featured items on home
        if len(featured_items) < 15:
            featured_items.append(
                {
                    "productDisplayName": row.get("productDisplayName"),
                    "articleType": row.get("articleType"),
                    "baseColour": row.get("baseColour"),
                    "gender": row.get("gender"),
                    "season": row.get("season"),
                    "usage": row.get("usage"),
                    "image_url": row.get("image_url") or "/static/img/placeholder.png",
                    "price": row.get("price") or "₹999",
                    "discount": row.get("badge") or row.get("discount"),
                }
            )

    return render(
        request,
        "home.html",
        {
            "featured_items": featured_items,
            "men_count": men_count,
            "women_count": women_count,
        },
    )


def men_page(request):
    return render(request, "men_dataset.html")


def women_page(request):
    return render(request, "women.html")


def suggestion_page(request):
    return render(request, "Suggestion.html")


@login_required
def cart_page(request):
    cart, _ = Cart.objects.get_or_create(user=request.user)
    items = cart.items.all()

    subtotal = sum(i.price * i.quantity for i in items)
    shipping = 0 if subtotal == 0 else 99
    tax = subtotal * 0.10
    total = subtotal + shipping + tax

    return render(request, "cart.html", {
        "cart_items": items,
        "subtotal": int(subtotal),
        "shipping": int(shipping),
        "tax": int(tax),
        "total": int(total),
    })

@login_required
@require_POST
def remove_from_cart(request, item_id):
    item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    item.delete()
    return redirect("cart_page")



# ---------- Update cart quantity ----------
@login_required
@require_POST
def update_cart_quantity(request, item_id):
    try:
        qty = int(request.POST.get("quantity", "1"))
    except:
        qty = 1

    item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)

    if qty <= 0:
        item.delete()
    else:
        item.quantity = qty
        item.save()

    return redirect("cart_page")


# --- Helper for pagination ---
def paginate(request, items, default_page_size=50, max_page_size=100):
    """
    Small helper to paginate any list safely.
    Uses default_page_size if client does not send page_size,
    and never allows more than max_page_size.
    """
    try:
        page = int(request.GET.get("page", 1))
    except ValueError:
        page = 1
    try:
        page_size = int(request.GET.get("page_size", default_page_size))
    except ValueError:
        page_size = default_page_size

    page_size = max(1, min(max_page_size, page_size))
    total_items = len(items)
    total_pages = (total_items + page_size - 1) // page_size
    if total_pages <= 0:
        total_pages = 1
    page = max(1, min(page, total_pages))

    start = (page - 1) * page_size
    end = start + page_size
    page_items = items[start:end]

    return page_items, page, page_size, total_items, total_pages


# --- API: Men Products ---
def api_men_products(request):
    try:
        products = load_styles_csv(only_gender="men")

        # filters - support comma-separated multiple values
        category_str = (request.GET.get("category") or "").strip().lower()      # usage
        article_type_str = (
            request.GET.get("articleType")
            or request.GET.get("article_type")
            or ""
        ).strip().lower()
        base_colour_str = (
            request.GET.get("baseColour")
            or request.GET.get("base_colour")
            or ""
        ).strip().lower()
        season_str = (request.GET.get("season") or "").strip().lower()
        search_q = (request.GET.get("q") or "").strip().lower()

        # parse into lists
        categories = [c.strip() for c in category_str.split(',') if c.strip()] if category_str else []
        article_types = [a.strip() for a in article_type_str.split(',') if a.strip()] if article_type_str else []
        base_colours = [bc.strip() for bc in base_colour_str.split(',') if bc.strip()] if base_colour_str else []
        seasons = [s.strip() for s in season_str.split(',') if s.strip()] if season_str else []

        # apply filters
        filtered = []
        for p in products:
            usage = (p.get("usage") or "").strip().lower()
            art = (p.get("articleType") or "").strip().lower()
            colour = (p.get("baseColour") or "").strip().lower()
            season = (p.get("season") or "").strip().lower()
            name = (p.get("productDisplayName") or "").strip().lower()

            # allow partial match for multiple selections
            if categories and not any(c in usage for c in categories):
                continue
            if article_types and not any(a in art for a in article_types):
                continue
            if base_colours and not any(bc in colour for bc in base_colours):
                continue
            if seasons and not any(s in season for s in seasons):
                continue
            if search_q and search_q not in name:
                continue
            filtered.append(p)

        # pagination (max 20 items per response)
        page_products, page, page_size, total_products, total_pages = paginate(
            request, filtered, default_page_size=15, max_page_size=100
        )

        out = []
        for p in page_products:
            out.append(
                {
                    "id": p.get("id"),
                    "name": p.get("productDisplayName"),
                    "articleType": p.get("articleType"),
                    "article_type": p.get("articleType"),
                    "category": p.get("usage"),
                    "baseColour": p.get("baseColour"),
                    "base_colour": p.get("baseColour"),
                    "usage": p.get("usage"),
                    "season": p.get("season"),
                    "image": p.get("image_url"),
                    "badge": p.get("badge"),
                    "price": p.get("price"),
                }
            )

        return JsonResponse(
            {
                "products": out,
                "page": page,
                "page_size": page_size,
                "total_products": total_products,
                "total_pages": total_pages,
            }
        )
    except Exception as e:
        logger.exception("api_men_products error: %s", e)
        return JsonResponse({"products": [], "error": str(e)})


# --- API: Women Products ---
def api_women_products(request):
    try:
        products = load_styles_csv(only_gender="women")

        # filters - support comma-separated multiple values
        category_str = (request.GET.get("category") or "").strip().lower()      # usage
        article_type_str = (
            request.GET.get("articleType")
            or request.GET.get("article_type")
            or ""
        ).strip().lower()
        base_colour_str = (
            request.GET.get("baseColour")
            or request.GET.get("base_colour")
            or ""
        ).strip().lower()
        season_str = (request.GET.get("season") or "").strip().lower()
        search_q = (request.GET.get("q") or "").strip().lower()

        # parse into lists
        categories = [c.strip() for c in category_str.split(',') if c.strip()] if category_str else []
        article_types = [a.strip() for a in article_type_str.split(',') if a.strip()] if article_type_str else []
        base_colours = [bc.strip() for bc in base_colour_str.split(',') if bc.strip()] if base_colour_str else []
        seasons = [s.strip() for s in season_str.split(',') if s.strip()] if season_str else []

        filtered = []
        for p in products:
            usage = (p.get("usage") or "").strip().lower()
            art = (p.get("articleType") or "").strip().lower()
            colour = (p.get("baseColour") or "").strip().lower()
            season = (p.get("season") or "").strip().lower()
            name = (p.get("productDisplayName") or "").strip().lower()

            # allow partial match for multiple selections
            if categories and not any(c in usage for c in categories):
                continue
            if article_types and not any(a in art for a in article_types):
                continue
            if base_colours and not any(bc in colour for bc in base_colours):
                continue
            if seasons and not any(s in season for s in seasons):
                continue
            if search_q and search_q not in name:
                continue
            filtered.append(p)

        # pagination (max 20 items per response)
        page_products, page, page_size, total_products, total_pages = paginate(
            request, filtered, default_page_size=15, max_page_size=100
        )

        out = []
        for p in page_products:
            out.append(
                {
                    "id": p.get("id"),
                    "name": p.get("productDisplayName"),
                    "articleType": p.get("articleType"),
                    "article_type": p.get("articleType"),
                    "category": p.get("usage"),
                    "baseColour": p.get("baseColour"),
                    "base_colour": p.get("baseColour"),
                    "usage": p.get("usage"),
                    "season": p.get("season"),
                    "image": p.get("image_url"),
                    "badge": p.get("badge"),
                    "price": p.get("price"),
                }
            )

        return JsonResponse(
            {
                "products": out,
                "page": page,
                "page_size": page_size,
                "total_products": total_products,
                "total_pages": total_pages,
            }
        )
    except Exception as e:
        logger.exception("api_women_products error: %s", e)
        return JsonResponse({"products": [], "error": str(e)})


# ------------------------------
# Gemini / GenAI integration
# ------------------------------
# Import here (not at top) so module import stays cheap if genai isn't used.
try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    genai = None
    types = None

def get_genai_client():
    """
    Lazily create and return a genai.Client.

    Preferred: set GEMINI_API_KEY env var and client will be created with api_key=<key>.
    Alternate (Google Cloud / Vertex AI): set GENAI_USE_VERTEX=1 plus GENAI_VERTEX_PROJECT and GENAI_VERTEX_LOCATION
    and configure Application Default Credentials (gcloud auth application-default login).

    Returns None if not available or configured.
    """
    if not GENAI_AVAILABLE:
        return None

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GENAI_API_KEY")
    if api_key:
        try:
            return genai.Client(api_key=api_key)
        except Exception as e:
            logger.exception("Failed to create genai client with API key: %s", e)
            return None

    use_vertex = os.environ.get("GENAI_USE_VERTEX", "").lower() in ("1", "true", "yes")
    project = os.environ.get("GENAI_VERTEX_PROJECT")
    location = os.environ.get("GENAI_VERTEX_LOCATION")
    if use_vertex and project and location:
        try:
            return genai.Client(vertexai=True, project=project, location=location)
        except Exception as e:
            logger.exception("Failed to create genai client for Vertex AI: %s", e)
            return None

    # Neither flow configured
    return None


@csrf_exempt
def recommend_api(request):
    """
    POST /api/recommend/
    form-data: image (file), usage (string), optional gender_override (Men/Women)
    """
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    img_file = request.FILES.get("image")
    usage = request.POST.get("usage", "").strip()
    gender_override = request.POST.get("gender_override", "").strip()  # optional

    if not img_file:
        return HttpResponseBadRequest("No image uploaded")

    # 1) Local skin-tone detection (fast, deterministic)
    error_message = None
    try:
        tone_hex, tone_name = detect_skin_tone_from_image_file(img_file)
        # Check if tone_name is an error message (poor image quality)
        if tone_name is None and isinstance(tone_hex, str) and "Your image quality is poor" in tone_hex:
            error_message = tone_hex
            tone_hex, tone_name = None, None
    except Exception as e:
        logger.exception("Skin tone detection failed: %s", e)
        tone_hex, tone_name = None, None

    # If image quality is poor, return error immediately
    if error_message:
        logger.warning(f"Image quality check failed: {error_message}")
        return JsonResponse({
            "error": error_message,
            "recommended": [],
            "single_items": []
        }, status=400)

    # rewind file for next use
    try:
        img_file.seek(0)
    except Exception:
        pass

    # 2) Gender detection — use override if provided
    gender = None
    if gender_override:
        gender = gender_override.title()  # 'Men' or 'Women'
    else:
        # Try to detect gender from image using OpenRouter vision API
        try:
            gender = detect_gender_from_image_file(img_file)
            if gender is None:
                logger.warning("Gender detection returned None - API key may not be configured or image analysis failed")
                gender = "Unknown"
        except Exception as e:
            logger.exception("Gender detection exception: %s", e)
            gender = "Unknown"

    # Normalize gender to your dataset style (Men/Women) used by recommender
    gender_map = {"Male": "Men", "Female": "Women", "Unknown": "", "Men": "Men", "Women": "Women"}
    gender_for_recommender = gender_map.get(gender, "")
    
    # Log the detected values for debugging
    logger.info(f"Detected Gender: {gender} (for recommender: {gender_for_recommender}), Skin Tone: {tone_name or 'Unknown'}")

    # If gender is Unknown, do NOT recommend outfits
    if gender == "Unknown":
        logger.warning("Gender is Unknown - skipping outfit recommendations")
        recommended = []
    else:
        # 3) Recommend outfits using existing recommender (returns list of outfit dicts)
        try:
            recommended = recommend_outfits(gender_for_recommender or None, usage or None, tone_hex or None, max_outfits=6)
        except Exception as e:
            logger.exception("recommend_outfits error: %s", e)
            recommended = []

    # 4) Build separated single items (tops, bottoms, footwear)
    from .recommender import load_products_df
    try:
        df = load_products_df()
        
        if df is None or df.empty:
            raise ValueError("No products loaded from CSV")
        
        # Ensure all column names are lowercase
        df.columns = [c.lower() for c in df.columns]
        
        # Filter by gender if available
        if gender_for_recommender and "gender" in df.columns:
            df_filtered = df[df["gender"] == gender_for_recommender]
            if not df_filtered.empty:
                df = df_filtered

        # Separate by category
        separated = {
            "tops": [],
            "bottoms": [],
            "footwear": []
        }

        # Get apparel items
        if "mastercategory" in df.columns:
            apparel_df = df[df["mastercategory"].str.lower() == "apparel"].copy()
        else:
            apparel_df = df.copy()
        
        # Separate tops and bottoms by article type (articletype column is lowercase)
        tops_list = []
        bottoms_list = []
        
        if "articletype" in apparel_df.columns:
            for _, row in apparel_df.iterrows():
                article = str(row.get("articletype", "")).lower().strip()
                # Tops
                if any(x in article for x in ["shirt", "top", "t-shirt", "tshirt", "blouse", "vest", "sweater", "cardigan"]):
                    tops_list.append(row)
                # Bottoms
                elif any(x in article for x in ["pant", "jean", "trouser", "shorts", "skirt", "legging"]):
                    bottoms_list.append(row)
        
        # If we don't have enough bottoms, pad with more apparel items
        if len(bottoms_list) == 0 and not apparel_df.empty:
            bottoms_list = apparel_df.iloc[-8:].to_dict('records')
        
        # Populate tops (first 8)
        for row in tops_list[:8]:
            separated["tops"].append({
                "id": str(row.get("id", "")),
                "image": str(row.get("image_link", "")),
                "color": str(row.get("basecolour", "Unknown")),
                "category": str(row.get("articletype", "Top")),
                "price": random.randint(299, 1499),
                "size": random.choice(["XS", "S", "M", "L", "XL"])
            })

        # Populate bottoms (first 8)
        for row in bottoms_list[:8]:
            separated["bottoms"].append({
                "id": str(row.get("id", "")),
                "image": str(row.get("image_link", "")),
                "color": str(row.get("basecolour", "Unknown")),
                "category": str(row.get("articletype", "Bottom")),
                "price": random.randint(399, 1999),
                "size": random.choice(["XS", "S", "M", "L", "XL"])
            })

        # Get footwear
        if "mastercategory" in df.columns:
            footwear_df = df[df["mastercategory"].str.lower() == "footwear"]
        else:
            footwear_df = df.tail(6)
        
        if not footwear_df.empty:
            for _, row in footwear_df.head(6).iterrows():
                separated["footwear"].append({
                    "id": str(row.get("id", "")),
                    "image": str(row.get("image_link", "")),
                    "color": str(row.get("basecolour", "Unknown")),
                    "category": str(row.get("articletype", "Footwear")),
                    "price": random.randint(499, 2499),
                    "size": random.choice(["6", "7", "8", "9", "10", "11"])
                })
        
        logger.info(f"Separated items - Tops: {len(separated['tops'])}, Bottoms: {len(separated['bottoms'])}, Footwear: {len(separated['footwear'])}")
    except Exception as e:
        logger.exception("Error building separated items: %s", e)
        separated = {"tops": [], "bottoms": [], "footwear": []}

    result = {
        "gender": gender,
        "tone_hex": tone_hex,
        "tone_name": tone_name,
        "recommended": recommended,
        "separated": separated,
        "outfits": recommended,  # alias for backward compatibility
        "warning": None
    }
    
    # Add warning if gender could not be detected
    if gender == "Unknown":
        result["warning"] = "⚠️ Could not detect your gender from the image. Please try uploading a clearer photo where your face is visible, or manually select your gender using the dropdown above."
    
    return JsonResponse(result, safe=False)


@login_required
@require_POST
def add_to_cart(request):
    product_id = request.POST.get("product_id")
    product_source = request.POST.get("product_source", "csv")  # 'csv' or 'db'
    name = request.POST.get("name", "")
    image_url = request.POST.get("image_url", "")
    size = request.POST.get("size", "M")

    try:
        price = float(request.POST.get("price", "999"))
    except:
        price = 999.0

    try:
        quantity = int(request.POST.get("quantity", "1"))
    except:
        quantity = 1

    cart, _ = Cart.objects.get_or_create(user=request.user)

    # For DB products, get the correct image URL from the model
    if product_source == "db":
        try:
            item_obj = ThriftedItem.objects.get(pk=product_id)
            image_url = item_obj.main_image_url()
            name = item_obj.title
            price = float(item_obj.selling_price)
        except ThriftedItem.DoesNotExist:
            return JsonResponse({"status": "error", "message": "Product not found"})

    item, created = CartItem.objects.get_or_create(
        cart=cart,
        product_id=product_id,
        product_source=product_source,
        size=size,
        defaults={
            "name": name,
            "image_url": image_url,
            "price": price,
            "quantity": quantity,
        }
    )

    if not created:
        item.quantity += quantity
        item.save()

    total_count = sum(i.quantity for i in cart.items.all())

    return JsonResponse({"status": "success", "count": total_count})


# ---- Wishlist Views ----
@login_required
def wishlist_view(request):
    """Render wishlist.html using items from database wishlist."""
    wishlist, _ = Wishlist.objects.get_or_create(user=request.user)
    wishlist_items = wishlist.items.all()

    context = {
        "wishlist_items": wishlist_items,
    }
    return render(request, "wishlist.html", context)


@login_required
@require_POST
def add_to_wishlist(request):
    """AJAX endpoint: add item to database wishlist."""
    product_id = request.POST.get("product_id")
    product_source = request.POST.get("product_source", "csv")  # 'csv' or 'db'
    name = request.POST.get("name", "")
    image_url = request.POST.get("image_url", "")
    gender = request.POST.get("gender", "")
    color = request.POST.get("color", "")
    size = request.POST.get("size", "M")

    try:
        price = float(request.POST.get("price", "999"))
    except ValueError:
        price = 999.0

    if not product_id:
        return JsonResponse({"status": "error", "message": "missing product_id"}, status=400)

    wishlist, _ = Wishlist.objects.get_or_create(user=request.user)

    # Check if already in wishlist
    existing_item = wishlist.items.filter(
        product_id=product_id,
        product_source=product_source,
        size=size
    ).first()

    if existing_item:
        return JsonResponse({"status": "error", "message": "Item already in wishlist"})

    # For DB products, get the correct image URL from the model
    if product_source == "db":
        try:
            item_obj = ThriftedItem.objects.get(pk=product_id)
            image_url = item_obj.main_image_url()
            name = item_obj.title
            price = float(item_obj.selling_price)
        except ThriftedItem.DoesNotExist:
            return JsonResponse({"status": "error", "message": "Product not found"})

    WishlistItem.objects.create(
        wishlist=wishlist,
        product_source=product_source,
        product_id=product_id,
        name=name,
        image_url=image_url,
        price=price,
        size=size,
    )

    total_count = wishlist.items.count()
    return JsonResponse({"status": "success", "count": total_count})


@login_required
@require_POST
def remove_from_wishlist(request):
    """AJAX endpoint: remove item from database wishlist."""
    product_id = request.POST.get("product_id")
    product_source = request.POST.get("product_source", "csv")
    size = request.POST.get("size", "M")

    if not product_id:
        return JsonResponse({"status": "error", "message": "missing product_id"}, status=400)

    wishlist, _ = Wishlist.objects.get_or_create(user=request.user)

    # Find and remove the item
    item_to_remove = wishlist.items.filter(
        product_id=product_id,
        product_source=product_source,
        size=size
    ).first()

    if item_to_remove:
        item_to_remove.delete()
        total_count = wishlist.items.count()
        return JsonResponse({"status": "success", "count": total_count})
    else:
        return JsonResponse({"status": "error", "message": "Item not found in wishlist"})


@login_required
@require_POST
def move_to_cart(request):
    product_id = request.POST.get("product_id")
    product_source = request.POST.get("product_source", "csv")
    size = request.POST.get("size", "M")

    if not product_id:
        return JsonResponse({"status": "error", "message": "missing product_id"}, status=400)

    # Get wishlist
    wishlist = get_object_or_404(Wishlist, user=request.user)

    # Find wishlist item
    item = wishlist.items.filter(
        product_id=product_id,
        product_source=product_source,
        size=size
    ).first()

    if not item:
        return JsonResponse({"status": "error", "message": "Item not found in wishlist"})

    # Get or create cart
    cart, _ = Cart.objects.get_or_create(user=request.user)

    # Add to cart
    cart_item, created = CartItem.objects.get_or_create(
        cart=cart,
        product_id=item.product_id,
        product_source=item.product_source,
        size=item.size,
        defaults={
            "name": item.name,
            "image_url": item.image_url,
            "price": item.price,
            "quantity": 1,
        }
    )

    if not created:
        cart_item.quantity += 1
        cart_item.save()

    # Remove from wishlist
    item.delete()

    return JsonResponse({
        "status": "success",
        "cart_count": cart.items.count()
    })



# ---- Helper: Get product from CSV or Database ----
def get_product(source, product_id):
    """
    Retrieve product details from either CSV or database.
    Returns a dict with 'name', 'image_url', 'price', etc. or None if not found.
    """
    if source == "db":
        # Get from database (ThriftedItem)
        try:
            item = ThriftedItem.objects.get(pk=product_id)
            return {
                "name": item.title,
                "image_url": item.main_image_url(),
                "price": float(item.selling_price),
                "condition": item.condition,
                "category": item.category,
            }
        except ThriftedItem.DoesNotExist:
            return None
    else:
        # Get from CSV (default to 'csv' source)
        rows = load_styles_csv()
        for row in rows:
            if str(row.get("id")) == str(product_id):
                try:
                    price = float(row.get("price") or 999)
                except:
                    price = 999.0
                
                return {
                    "name": row.get("productDisplayName", "Product"),
                    "image_url": row.get("image_url", ""),
                    "price": price,
                    "category": row.get("usage", ""),
                    "color": row.get("baseColour", ""),
                }
        return None


# ---- Buy Now View ----
@login_required
def buy_now(request, source, product_id):
    # Check if price is passed via query parameter (from cart)
    price_from_url = request.GET.get("price")
    
    product = get_product(source, product_id)
    if not product:
        return render(request, "buy_now.html", {"error": "Product not found"})

    # Use price from URL if available, otherwise use product's price
    if price_from_url:
        try:
            price = float(price_from_url)
        except:
            price = product["price"]
    else:
        price = product["price"]
    
    shipping = 40
    tax = price * 0.10
    total = price + shipping + tax

    success = request.GET.get("success") == "true"
    order_id = request.GET.get("order_id")

    return render(request, "buy_now.html", {
        "product": {
            "id": product_id,
            "source": source,
            "name": product["name"],
            "image_url": product["image_url"],
            "price": price,
            "size": "M",
        },
        "shipping": shipping,
        "tax": tax,
        "total": total,
        "success": success,
        "order_id": order_id,
    })


def logout_user(request):
    """
    Logout and return either a JSON response (AJAX) or redirect to home.
    """
    logout(request)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
        return JsonResponse({'status': 'success', 'message': 'Logged out successfully'})
    return redirect("home")


@login_required
def orders_page(request):
    orders = Order.objects.filter(user=request.user).order_by("-created_at")
    return render(request, "orders.html", {"orders": orders})



from .models import ThriftedItem, Order
from django.contrib.auth import get_user_model
import datetime

@login_required
def admin_dashboard(request):
    if not request.user.is_staff:
        return redirect("home")

    User = get_user_model()

    users_qs = User.objects.all().order_by("-date_joined")
    orders = Order.objects.all().order_by("-created_at")
    thrifted_items = ThriftedItem.objects.all().order_by("-created_at")

    # Wishlist and Cart are session-based, not DB models, so no querysets

    # ---- Stats ----
    total_users = users_qs.count()
    new_users_today = users_qs.filter(date_joined__date=datetime.date.today()).count()

    total_orders = orders.count()
    pending_orders = orders.filter(status="Pending").count()

    total_revenue = sum(o.total_price() for o in orders)

    month_start = datetime.date.today().replace(day=1)
    monthly_revenue = sum(o.total_price() for o in orders.filter(created_at__date__gte=month_start))

    marketplace_items_count = thrifted_items.count()
    active_listings = thrifted_items.count()

    # ---- Build users table rows ----
    users = []
    for u in users_qs:
        users.append({
            "id": u.id,
            "username": u.username,
            "first_name": u.first_name,
            "last_name": u.last_name,
            "email": u.email,
            "date_joined": u.date_joined,
            "order_count": Order.objects.filter(user=u).count(),
            "wishlist_count": Wishlist.objects.filter(user=u).first().items.count() if Wishlist.objects.filter(user=u).exists() else 0,
            "cart_count": Cart.objects.filter(user=u).first().items.count() if Cart.objects.filter(user=u).exists() else 0,
            "selling_count": ThriftedItem.objects.filter(seller=u).count(),
        })

    # Get wishlist and cart data from database
    wishlists = Wishlist.objects.all().order_by("-id")[:10]  # Last 10 wishlists
    carts = Cart.objects.all().order_by("-id")[:10]  # Last 10 carts

    # ---- Build recent activities ----
    recent_activities = []
    
    # Get recent orders
    recent_orders = Order.objects.all().order_by("-created_at")[:5]
    for order in recent_orders:
        recent_activities.append({
            "user": order.user,
            "action": "Placed Order",
            "item_name": order.product_name,
            "timestamp": order.created_at,
            "badge_class": "badge-success"
        })
    
    # Get recent items
    recent_items = ThriftedItem.objects.all().order_by("-created_at")[:5]
    for item in recent_items:
        recent_activities.append({
            "user": item.seller,
            "action": "Listed Item",
            "item_name": item.title,
            "timestamp": item.created_at,
            "badge_class": "badge-primary"
        })
    
    # Sort by timestamp and take top 10
    recent_activities.sort(key=lambda x: x["timestamp"], reverse=True)
    recent_activities = recent_activities[:10]

    context = {
        "users": users,
        "orders": orders,
        "selling_items": thrifted_items,
        "wishlists": wishlists,
        "carts": carts,

        "total_users": total_users,
        "new_users_today": new_users_today,
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "total_revenue": total_revenue,
        "monthly_revenue": monthly_revenue,
        "marketplace_items_count": marketplace_items_count,
        "active_listings": active_listings,

        "wishlist_count": 0,  # Session-based
        "wishlist_users": 0,
        "cart_count": 0,      # Session-based
        "cart_users": 0,

        "conversion_rate": 0,
        "conversion_rate_change": 0,
        "recent_activities": recent_activities,
    }

    return render(request, "admin_dashboard.html", context)


@login_required
def get_user_details(request, user_id):
    """API endpoint to get detailed user information for admin dashboard modal."""
    if not request.user.is_staff:
        return JsonResponse({"error": "Unauthorized"}, status=403)

    try:
        user = get_user_model().objects.get(id=user_id)
    except get_user_model().DoesNotExist:
        return JsonResponse({"error": "User not found"}, status=404)

    # Get user's orders
    orders = Order.objects.filter(user=user).order_by("-created_at")[:10]  # Last 10 orders
    orders_data = []
    for order in orders:
        orders_data.append({
            "id": order.id,
            "product_name": order.product_name,
            "price": order.price,
            "quantity": order.quantity,
            "total_price": order.total_price(),
            "status": order.status,
            "created_at": order.created_at.strftime("%Y-%m-%d %H:%M"),
            "payment_method": order.payment_method,
        })

    # Get user's selling items
    selling_items = ThriftedItem.objects.filter(seller=user).order_by("-created_at")[:10]  # Last 10 items
    selling_data = []
    for item in selling_items:
        selling_data.append({
            "id": item.id,
            "title": item.title,
            "brand": item.brand,
            "category": item.category,
            "condition": item.get_condition_display(),
            "selling_price": float(item.selling_price),
            "original_price": float(item.original_price) if item.original_price else None,
            "status": "Active",  # Assuming all are active for now
            "created_at": item.created_at.strftime("%Y-%m-%d %H:%M"),
            "main_image": item.main_image_url(),
        })

    user_data = {
        "id": user.id,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "date_joined": user.date_joined.strftime("%Y-%m-%d %H:%M"),
        "is_staff": user.is_staff,
        "is_active": user.is_active,
        "last_login": user.last_login.strftime("%Y-%m-%d %H:%M") if user.last_login else None,
        "orders_count": Order.objects.filter(user=user).count(),
        "selling_count": ThriftedItem.objects.filter(seller=user).count(),
        "orders": orders_data,
        "selling_items": selling_data,
    }

    return JsonResponse(user_data)



# in views.py (replace the current sell_clothes_db decorator)
@require_http_methods(["GET", "POST"])
def sell_clothes_db(request):
    if request.method == "POST" and not request.user.is_authenticated:
        return redirect(f"/login/?next={request.path}")

    # existing form handling...
    if request.method == "POST":
        form = ThriftedItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.seller = request.user
            item.save()
            # file handling...
            images = request.FILES.getlist('images')
            for index, img in enumerate(images):
                ThriftedImage.objects.create(
                    item=item,
                    image=img,
                    is_main=(index == 0)  # ✅ first image = main image
                )

            messages.success(request, "Your item has been uploaded.")
            return redirect('buy_clothes_db')
        else:
            messages.error(request, "Please correct the errors in the form.")
    else:
        form = ThriftedItemForm()
    csrf_token = get_token(request)
    return render(request, 'sell_clothes.html', {'form': form, 'csrf_token': csrf_token})




# Marketplace listing — only show DB items (no demo array)
def buy_clothes_db(request):
    items = ThriftedItem.objects.all().order_by("-id")
    return render(request, "buy_clothes.html", {"items": items})



# API endpoint: add DB item to session wishlist
@require_POST
def db_add_to_wishlist(request):
    item_id = request.POST.get('item_id')
    if not item_id:
        return JsonResponse({'status': 'error', 'message': 'missing item_id'}, status=400)

    item = get_object_or_404(ThriftedItem, pk=item_id)

    wishlist = request.session.get('wishlist', [])
    # store item dict; ensure no duplicates
    for entry in wishlist:
        if entry.get('item_id') == str(item_id):
            return JsonResponse({'status': 'error', 'message': 'already in wishlist'})

    wishlist.append({
        'id': f"{item_id}-{item.size or 'M'}",
        'item_id': str(item_id),
        'name': item.title,
        'price': float(item.selling_price),
        'image_url': item.main_image_url(),
        'size': item.size or 'M',
    })
    request.session['wishlist'] = wishlist
    request.session.modified = True
    return JsonResponse({'status': 'success', 'count': len(wishlist)})



from django.urls import reverse

@login_required
def place_order(request):
    if request.method == "POST":
        product_source = request.POST.get("product_source", "csv")  # 'csv' or 'db'

        order = Order.objects.create(
            user=request.user,
            product_source=product_source,
            product_name=request.POST["product_name"],
            product_image=request.POST["product_image"],
            price=request.POST["price"],
            quantity=1,
            address=request.POST["address"],
            phone=request.POST["phone"],
            payment_method=request.POST["payment_method"],
        )

        product_id = request.POST.get("product_id")

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'status': 'success',
                'order_id': order.id,
                'message': 'Order placed successfully!'
            })

        url = reverse("buy_now", kwargs={
            "source": product_source,
            "product_id": product_id
        })
        return redirect(f"{url}?success=true&order_id={order.id}")
@csrf_exempt
def login_view(request):
    """
    Handles signin and signup from the popup form.
    Supports mode: signin, signup, seller
    """
    if request.method != "POST":
        return redirect("home")

    mode = request.POST.get("mode", "signin")
    identifier = (request.POST.get("identifier") or "").strip().lower()
    password = request.POST.get("password") or ""
    
    if not identifier or not password:
        messages.error(request, "Email and password required.")
        return redirect("home")

    # Handle signup and seller registration
    if mode in ["signup", "seller"]:
        full_name = (request.POST.get("full_name") or "").strip()
        user_type = request.POST.get("user_type", "customer")
        agreed = request.POST.get("agree_all") == "on"

        # Check if email already exists
        if User.objects.filter(email=identifier).exists():
            messages.error(request, "A user with this email already exists.")
            return redirect("home")

        # Create user with email as username
        user = User.objects.create_user(
            username=identifier,
            email=identifier,
            password=password
        )

        # Save name if provided
        if full_name:
            parts = full_name.split(" ", 1)
            user.first_name = parts[0]
            if len(parts) > 1:
                user.last_name = parts[1]
            user.save()

        # Create profile
        UserProfile.objects.create(
            user=user,
            role="seller" if user_type == "seller" else "customer",
            agreed_terms=agreed if user_type == "seller" else False
        )

        login(request, user)
        messages.success(request, "Account created successfully!")

        # Redirect based on user type
        if user_type == "seller":
            return redirect("sell_clothes")
        return redirect("home")

    # Handle signin
    else:  # mode == "signin"
        user = authenticate(request, username=identifier, password=password)

        if user is None:
            messages.error(request, "Invalid email or password.")
            return redirect("home")

        login(request, user)
        messages.success(request, "Signed in successfully!")

        # Check if user is a seller and redirect accordingly
        try:
            profile = UserProfile.objects.get(user=user)
            if profile.role == "seller":
                return redirect("sell_clothes")
        except UserProfile.DoesNotExist:
            pass

        return redirect("home")


@login_required
def seller_items(request):
    items = ThriftedItem.objects.filter(seller=request.user).order_by('-created_at')
    return render(request, 'seller_item.html', {'items': items})


@login_required
def delete_item(request, item_id):
    item = get_object_or_404(ThriftedItem, id=item_id, seller=request.user)
    item.delete()
    messages.success(request, 'Item deleted.')
    return redirect('seller_items')


@login_required
def edit_item(request, item_id):
    item = get_object_or_404(ThriftedItem, id=item_id, seller=request.user)
    if request.method == 'POST':
        form = ThriftedItemForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            form.save()
            messages.success(request, 'Item updated.')
            return redirect('seller_items')
    else:
        form = ThriftedItemForm(instance=item)
    return render(request, 'edit_item.html', {'form': form, 'item': item})


@login_required
def chat_view(request, product_id):
    product = get_object_or_404(ThriftedItem, id=product_id)
    return render(request, 'chat.html', {'product': product})


@login_required
def get_order_details(request, order_id):
    """API endpoint to get detailed order information for admin dashboard modal."""
    if not request.user.is_staff:
        return JsonResponse({"error": "Unauthorized"}, status=403)

    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        return JsonResponse({"error": "Order not found"}, status=404)

    order_data = {
        "id": order.id,
        "user": {
            "username": order.user.username,
            "first_name": order.user.first_name,
            "last_name": order.user.last_name,
            "email": order.user.email,
        },
        "product_name": order.product_name,
        "product_image": order.product_image,
        "price": order.price,
        "quantity": order.quantity,
        "total_price": order.total_price(),
        "status": order.status,
        "payment_method": order.payment_method,
        "address": order.address,
        "phone": order.phone,
        "created_at": order.created_at.strftime("%Y-%m-%d %H:%M"),
    }

    return JsonResponse(order_data)


@login_required
def get_item_details(request, item_id):
    """API endpoint to get detailed item information for admin dashboard modal."""
    if not request.user.is_staff:
        return JsonResponse({"error": "Unauthorized"}, status=403)

    try:
        item = ThriftedItem.objects.get(id=item_id)
    except ThriftedItem.DoesNotExist:
        return JsonResponse({"error": "Item not found"}, status=404)

    item_data = {
        "id": item.id,
        "title": item.title,
        "brand": item.brand,
        "description": item.description,
        "category": item.category,
        "condition": item.get_condition_display(),
        "size": item.size,
        "color": item.color,
        "original_price": float(item.original_price) if item.original_price else None,
        "selling_price": float(item.selling_price),
        "shipping_method": item.get_shipping_method_display(),
        "shipping_cost": float(item.shipping_cost),
        "location": item.location,
        "contact_email": item.contact_email,
        "created_at": item.created_at.strftime("%Y-%m-%d %H:%M"),
        "seller": {
            "username": item.seller.username,
            "email": item.seller.email,
            "first_name": item.seller.first_name,
            "last_name": item.seller.last_name,
        },
        "main_image_url": item.main_image_url(),
        "status": "approved",  # Default status since model doesn't have status field
    }

@login_required
@require_POST
def delete_order(request, order_id):
    """API endpoint to delete an order from admin dashboard."""
    if not request.user.is_staff:
        return JsonResponse({"success": False, "error": "Unauthorized"}, status=403)

    try:
        order = Order.objects.get(id=order_id)
        order.delete()
        return JsonResponse({"success": True, "message": f"Order #{order_id} deleted successfully"})
    except Order.DoesNotExist:
        return JsonResponse({"success": False, "error": "Order not found"}, status=404)
    except Exception as e:
        logger.exception("Error deleting order: %s", e)
        return JsonResponse({"success": False, "error": "Internal server error"}, status=500)


@login_required
@require_POST
def delete_item(request, item_id):
    """API endpoint to delete a thrift item from admin dashboard."""
    if not request.user.is_staff:
        return JsonResponse({"success": False, "error": "Unauthorized"}, status=403)

    try:
        item = ThriftedItem.objects.get(id=item_id)
        item.delete()
        return JsonResponse({"success": True, "message": f"Item '{item.title}' deleted successfully"})
    except ThriftedItem.DoesNotExist:
        return JsonResponse({"success": False, "error": "Item not found"}, status=404)
    except Exception as e:
        logger.exception("Error deleting item: %s", e)
        return JsonResponse({"success": False, "error": "Internal server error"}, status=500)
@require_POST
def update_order_status(request, order_id):
    """API endpoint to update order status from admin dashboard."""
    if not request.user.is_staff:
        return JsonResponse({"success": False, "error": "Unauthorized"}, status=403)

    try:
        order = Order.objects.get(id=order_id)
        status = request.POST.get("status", "").strip()

        # Map lowercase status to proper capitalized status
        status_mapping = {
            "pending": "Pending",
            "confirmed": "Confirmed",
            "shipped": "Shipped",
            "delivered": "Delivered",
            "cancelled": "Cancelled"
        }

        proper_status = status_mapping.get(status.lower(), status)

        # Validate status is valid
        if proper_status not in dict(Order.STATUS_CHOICES):
            return JsonResponse({"success": False, "error": "Invalid status"}, status=400)

        order.status = proper_status
        order.save()

        return JsonResponse({"success": True, "message": f"Order status updated to {proper_status}"})

    except Order.DoesNotExist:
        return JsonResponse({"success": False, "error": "Order not found"}, status=404)
    except Exception as e:
        logger.exception("Error updating order status: %s", e)
        return JsonResponse({"success": False, "error": "Internal server error"}, status=500)


@login_required
@require_POST
def update_item_status(request, item_id):
    """API endpoint to update thrift item status from admin dashboard."""
    if not request.user.is_staff:
        return JsonResponse({"success": False, "error": "Unauthorized"}, status=403)

    try:
        item = ThriftedItem.objects.get(id=item_id)
        status = request.POST.get("status", "").strip()

        # Validate status is valid
        if status not in dict(ThriftedItem.STATUS_CHOICES):
            return JsonResponse({"success": False, "error": "Invalid status"}, status=400)

        item.status = status
        item.save()

        return JsonResponse({"success": True, "message": f"Item status updated to {status}"})

    except ThriftedItem.DoesNotExist:
        return JsonResponse({"success": False, "error": "Item not found"}, status=404)
    except Exception as e:
        logger.exception("Error updating item status: %s", e)
        return JsonResponse({"success": False, "error": "Internal server error"}, status=500)
