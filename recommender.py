"""
recommender.py

- Loads fashion dataset from CSV (styles + optional images).
- Detects skin tone from an uploaded image (local, OpenCV + KMeans).
- Detects gender from image using OpenRouter (Vision model).
- Maps skin tone to a palette of flattering colors.
- Builds outfit recommendations (top / bottom / footwear).
"""

import cv2
import numpy as np
import pandas as pd
import random
import re
import os
import base64
import logging
import requests
from pathlib import Path
from PIL import ImageColor
from django.conf import settings
from sklearn.cluster import KMeans

logger = logging.getLogger(__name__)

# =====================================================================
# 0. OPENROUTER SETUP
# =====================================================================

def _get_openrouter_api_key():
    try:
        from django.conf import settings
        key = getattr(settings, "OPENROUTER_API_KEY", None)
    except Exception:
        key = None

    if not key:
        key = os.environ.get("OPENROUTER_API_KEY")

    if not key:
        print("❌ OPENROUTER_API_KEY not found in settings or environment")
        return None

    print("✅ OpenRouter API key loaded")
    return key


# =====================================================================
# 1. DATA LOADING
# =====================================================================

BASE_DIR = Path(settings.BASE_DIR)

STYLES_CSV_PRIMARY = BASE_DIR / "yourapp" / "data" / "styles.csv"
STYLES_CSV_FALLBACK = BASE_DIR / "dataset" / "styles.csv"

IMAGES_CSV_PRIMARY = BASE_DIR / "yourapp" / "data" / "images.csv"
IMAGES_CSV_FALLBACK = BASE_DIR / "dataset" / "images.csv"

IMAGE_FOLDER_NAME = "fashion/images"

PRODUCTS_DF = None


def _safe_title(s):
    if pd.isna(s):
        return ""
    return str(s).strip().title()


def _extract_id_from_filename(fn: str):
    if pd.isna(fn):
        return None
    fname = str(fn)
    m = re.search(r"(\d+)", fname)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def _pick_existing(*paths: Path):
    for p in paths:
        if p and Path(p).exists():
            return Path(p)
    return None


def _build_image_url(row):
    link = row.get("image_link", "")
    if isinstance(link, str) and link.strip():
        return link.strip()

    _id = row.get("id", None)
    if pd.isna(_id) or _id is None:
        return ""

    try:
        _id = int(_id)
    except Exception:
        return ""

    return f"{settings.MEDIA_URL.rstrip('/')}/{IMAGE_FOLDER_NAME}/{_id}.jpg"


def load_products_df():
    global PRODUCTS_DF
    if PRODUCTS_DF is not None:
        return PRODUCTS_DF

    styles_path = _pick_existing(STYLES_CSV_PRIMARY, STYLES_CSV_FALLBACK)
    if not styles_path:
        raise RuntimeError("styles.csv not found")

    styles = pd.read_csv(styles_path, on_bad_lines="skip", dtype=str)

    images_path = _pick_existing(IMAGES_CSV_PRIMARY, IMAGES_CSV_FALLBACK)
    if images_path:
        images = pd.read_csv(images_path, on_bad_lines="skip", dtype=str)
    else:
        images = pd.DataFrame(columns=["filename", "link"])

    styles.columns = [c.strip().lower() for c in styles.columns]
    images.columns = [c.strip().lower() for c in images.columns]

    desired = [
        "id", "gender", "mastercategory", "subcategory",
        "articletype", "basecolour", "season", "usage"
    ]
    present = [c for c in desired if c in styles.columns]
    data = styles[present].copy()

    for col in ["gender", "mastercategory", "subcategory", "basecolour", "usage"]:
        if col in data.columns:
            data[col] = data[col].astype(str).str.strip().str.title()

    if "gender" in data.columns:
        data = data[data["gender"].isin(["Men", "Women"])]

    if "mastercategory" in data.columns:
        data = data[data["mastercategory"].isin(["Apparel", "Footwear"])]

    if "subcategory" in data.columns:
        exclude_sub = {"Innerwear", "Loungewear And Nightwear"}
        data = data[~data["subcategory"].isin(exclude_sub)]

    if "filename" not in images.columns:
        images["filename"] = ""
    images["filename"] = images["filename"].astype(str)
    images["id"] = images["filename"].apply(_extract_id_from_filename)

    if "id" in data.columns:
        data["id"] = data["id"].apply(lambda x: _extract_id_from_filename(x) if not str(x).isdigit() else int(x))

    link_col = "link" if "link" in images.columns else "image_link"
    if link_col not in images.columns:
        images[link_col] = ""

    merged = data.merge(images[["id", link_col]], on="id", how="left")
    merged.rename(columns={link_col: "image_link"}, inplace=True)

    merged["image_link"] = merged["image_link"].fillna("").astype(str)
    merged["image_link"] = merged.apply(_build_image_url, axis=1)

    PRODUCTS_DF = merged.reset_index(drop=True)
    return PRODUCTS_DF


# =====================================================================
# 2. SKIN TONE DETECTION (LOCAL)
# =====================================================================

def _read_image_from_django_file(django_file):
    try:
        data = django_file.read()
        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        return img
    except Exception:
        return None


def _check_image_quality(img):
    """
    Check if image quality is acceptable.
    Returns (is_valid, error_message)
    """
    if img is None:
        return False, "Your image quality is poor. Please upload a high-quality image."
    
    h, w = img.shape[:2]
    
    # Check minimum dimensions (at least 50x50)
    if h < 50 or w < 50:
        return False, "Your image quality is poor. Please upload a high-quality image."
    
    # Check for blur using Laplacian variance (more lenient threshold)
    try:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        logger.info(f"Image Laplacian variance: {laplacian_var}")
        
        if laplacian_var < 50:  # More lenient threshold
            return False, "Your image quality is poor. Please upload a high-quality image."
    except Exception as e:
        logger.warning(f"Could not check blur: {e}")
        # Don't fail on blur check errors
    
    return True, None


def _dominant_color_kmeans(img_rgb, k=3):
    h, w, _ = img_rgb.shape
    pixels = img_rgb.reshape(-1, 3).astype(float)
    if len(pixels) > 10000:
        idx = np.random.choice(len(pixels), 10000, replace=False)
        sample = pixels[idx]
    else:
        sample = pixels
    try:
        km = KMeans(n_clusters=k, random_state=0, n_init=4)
        km.fit(sample)
        counts = np.bincount(km.labels_)
        center = km.cluster_centers_[np.argmax(counts)]
        return tuple(int(x) for x in center)
    except Exception:
        avg = pixels.mean(axis=0)
        return tuple(int(x) for x in avg)


skin_tones = {
    "#373028": "Very Deep",
    "#422811": "Deep",
    "#513B2E": "Tan Deep",
    "#6F503C": "Tan",
    "#81654F": "Medium Tan",
    "#9D7A54": "Medium",
    "#BEA07E": "Light Medium",
    "#E5C8A6": "Light",
    "#E7C1B8": "Fair",
    "#F3DAD6": "Very Fair",
    "#FBF2F3": "Porcelain",
}


def detect_skin_tone_from_image_file(django_file):
    img = _read_image_from_django_file(django_file)
    if img is None:
        return None, None

    # Check image quality
    is_valid, error_msg = _check_image_quality(img)
    if not is_valid:
        return error_msg, None

    try:
        img = cv2.resize(img, (200, 200))
    except Exception:
        pass

    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    dom_rgb = _dominant_color_kmeans(img_rgb, k=3)
    avg_color_hex = "#{:02x}{:02x}{:02x}".format(dom_rgb[0], dom_rgb[1], dom_rgb[2])
    avg_color_rgb = np.array(ImageColor.getrgb(avg_color_hex))

    def dist(hex_code):
        return np.linalg.norm(avg_color_rgb - np.array(ImageColor.getrgb(hex_code)))

    closest = min(skin_tones.keys(), key=dist)
    return closest, skin_tones[closest]


# =====================================================================
# 3. GENDER DETECTION (OPENROUTER)
# =====================================================================

def detect_gender_from_image_file(django_file):
    api_key = _get_openrouter_api_key()
    if not api_key:
        logger.error("OpenRouter API key not configured")
        return None

    # Check image quality first
    img = _read_image_from_django_file(django_file)
    is_valid, error_msg = _check_image_quality(img)
    if not is_valid:
        logger.warning(f"Image quality check failed: {error_msg}")
        return None
    
    django_file.seek(0)  # Reset file pointer after quality check

    try:
        img_bytes = django_file.read()
        django_file.seek(0)
    except Exception as e:
        logger.error(f"❌ Failed to read image: {e}")
        return None

    # Compress image to reduce token usage (resize to max 512px)
    try:
        import io
        from PIL import Image
        img_pil = Image.open(io.BytesIO(img_bytes))
        img_pil.thumbnail((512, 512), Image.Resampling.LANCZOS)
        img_io = io.BytesIO()
        img_pil.save(img_io, format='JPEG', quality=75)
        compressed_bytes = img_io.getvalue()
        logger.info(f"Image compressed: {len(img_bytes)} → {len(compressed_bytes)} bytes ({100*len(compressed_bytes)/len(img_bytes):.1f}%)")
    except Exception as e:
        logger.warning(f"Could not compress image: {e}, using original")
        compressed_bytes = img_bytes

    img_b64 = base64.b64encode(compressed_bytes).decode("utf-8")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    # Improved prompt - more specific about detecting person's gender
    payload = {
        "model": "openai/gpt-4o-mini",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": """Look at this image and tell me the GENDER of the PERSON shown.

Look specifically at:
1. The person's face and physical features
2. Their hairstyle
3. Their overall appearance

IMPORTANT: Ignore any clothing items - focus ONLY on the person's gender.

Respond with EXACTLY one word:
- "Men" if the person appears to be male/man/boy
- "Women" if the person appears to be female/woman/girl

If you cannot determine the gender or no person is visible, respond with "Unknown".

Be honest - if you're not sure, say Unknown."""
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{img_b64}"
                        }
                    }
                ]
            }
        ],
        "temperature": 0.1,  # Lower temperature for more consistent results
        "max_tokens": 10
    }

    try:
        r = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers=headers,
            json=payload,
            timeout=60
        )

        if r.status_code != 200:
            logger.error(f"❌ OpenRouter error: {r.status_code} - {r.text}")
            return None

        data = r.json()
        raw = data["choices"][0]["message"]["content"].strip()
        logger.info(f"🧠 OPENROUTER RAW RESPONSE: {raw}")

        text = raw.lower().strip()
        
        # First check for "Unknown" - handle this case explicitly
        if "unknown" in text or "unsure" in text or "cannot" in text or "can't" in text:
            logger.warning("⚠️ AI returned Unknown - could not determine gender")
            return None

        # More precise matching - check for women FIRST (to avoid "men" matching in "women")
        # Use word boundaries where possible
        
        # Check for women/female/girl first (more specific patterns)
        women_patterns = [
            r'\bwomen\b',
            r'\bwoman\b', 
            r'\bfemale\b',
            r'\bgirl\b',
            r'\bladies\b',
            r'\blady\b'
        ]
        
        men_patterns = [
            r'\bmen\b',
            r'\bman\b',
            r'\bmale\b',
            r'\bboy\b',
            r'\bgents?\b',
            r'\bgentleman\b'
        ]
        
        # Check women patterns first
        for pattern in women_patterns:
            if re.search(pattern, text):
                logger.info("✅ Gender detected: Women")
                return "Women"
        
        # Then check men patterns
        for pattern in men_patterns:
            if re.search(pattern, text):
                logger.info("✅ Gender detected: Men")
                return "Men"

        # If we get here, the response was unclear
        logger.warning(f"⚠️ AI returned unclear answer: {raw}")
        return None

    except Exception as e:
        logger.error(f"❌ OpenRouter exception: {e}")
        return None



# =====================================================================
# 4. COLOR PALETTE + OUTFIT RECOMMENDER
# =====================================================================

NEUTRALS = ["Black", "White", "Beige", "Cream", "Off White", "Grey", "Charcoal"]

COLOR_PALETTE = {
 "Very Deep": ["White", "Yellow", "Red", "Royal Blue", "Gold", "Purple"],
 "Deep": ["White", "Mustard", "Red", "Royal Blue", "Emerald", "Orange"],
 "Tan Deep": ["White", "Turquoise", "Coral", "Orange", "Navy Blue"],
 "Tan": ["White", "Olive", "Turquoise", "Yellow", "Coral"],
 "Medium Tan": ["Olive", "Orange", "Teal", "Brown", "Mustard"],
 "Medium": ["Olive", "Orange", "Brown", "Teal", "Maroon"],
 "Light Medium": ["Navy Blue", "Emerald", "Purple", "Red", "Pink"],
 "Light": ["Blue", "Purple", "Red", "Pink", "Green"],
 "Fair": ["Blue", "Purple", "Green", "Red", "Black"],
 "Very Fair": ["Navy Blue", "Maroon", "Emerald", "Black"],
 "Porcelain": ["Navy Blue", "Burgundy", "Emerald", "Black", "Purple"]
}

def recommend_outfits(gender, usage, tone_hex, max_outfits=5):
    df = load_products_df()

    if gender and "gender" in df.columns:
        df2 = df[df["gender"] == gender]
        if not df2.empty:
            df = df2

    # Filter by skin tone colors
    tone_name = skin_tones.get(tone_hex, "Medium") if tone_hex else "Medium"
    recommended_colors = COLOR_PALETTE.get(tone_name, [])
    filter_colors = recommended_colors + NEUTRALS
    df_filtered = df[df["basecolour"].isin(filter_colors)]
    if df_filtered.empty:
        df_filtered = df  # Fallback to full dataset
    df = df_filtered

    # Separate by category
    apparel = df[df["mastercategory"] == "Apparel"] if "mastercategory" in df.columns else df
    footwear = df[df["mastercategory"] == "Footwear"] if "mastercategory" in df.columns else df.tail(10)

    outfits = []

    for _ in range(max_outfits):
        if apparel.empty and footwear.empty:
            break

        # Get top - any apparel item
        top = apparel.sample(1).iloc[0] if not apparel.empty else df.sample(1).iloc[0]
        
        # Get bottom - also apparel, but different item
        bottom = apparel.sample(1).iloc[0] if not apparel.empty else df.sample(1).iloc[0]
        
        # Get footwear
        foot = footwear.sample(1).iloc[0] if not footwear.empty else df.sample(1).iloc[0]

        outfit = {
            "top_image": top.get("image_link", ""),
            "bottom_image": bottom.get("image_link", ""),
            "foot_image": foot.get("image_link", ""),
            "top_color": top.get("basecolour", "Unknown"),
            "bottom_color": bottom.get("basecolour", "Unknown"),
            "foot_color": foot.get("basecolour", "Unknown"),
            "top_id": str(top.get("id", "")),
            "bottom_id": str(bottom.get("id", "")),
            "foot_id": str(foot.get("id", "")),
            "size": random.choice(["S", "M", "L", "XL"]),
            "price": random.randint(799, 2999),
            "usage": usage,
            "tone_hex": tone_hex,
        }

        outfits.append(outfit)

    return outfits
