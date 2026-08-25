import os
import requests
import base64
import json
import re
import time

# ── CONFIG ────────────────────────────────────────────────────────
SHOPIFY_STORE = os.environ["SHOPIFY_STORE"]
ACCESS_TOKEN = os.environ["SHOPIFY_ACCESS_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

# Store handle used for admin.shopify.com links, e.g. "my-store" from "my-store.myshopify.com"
STORE_HANDLE = SHOPIFY_STORE.split(".")[0]

SHOPIFY_HEADERS = {
    "X-Shopify-Access-Token": ACCESS_TOKEN,
    "Content-Type": "application/json"
}
BASE_URL = f"https://{SHOPIFY_STORE}/admin/api/2026-04"

# ── COLORS ───────────────────────────────────────────────────────
COLORS = ["Gray", "White", "Pink", "Yellow", "Green", "Black", "Blue", "Red", "Gold"]

# ── ALL TAGS (for auto-matching) ──────────────────────────────────
ALL_TAGS = [
    "3d animation", "3D Printed", "3d-print", "Animal Design", "Articulated",
    "Articulated Dragon", "Avengers", "avengers", "batarang", "bath decor",
    "bath shelf", "bathroom", "bathroom accessory", "Bathroom Decor", "Batman",
    "Batwing", "bedroom item", "Best Seller", "bone dragon", "book accessories",
    "Book marks", "book nook", "Bookend", "Bookish essentials", "Bookish gifts",
    "bookmarks", "boot hooks", "bowl", "brush holder", "bugs bunny", "Bust",
    "Cable Management", "captain america", "Castle lamp", "cats", "cloth hook",
    "Clothes holder", "Collectible", "Collectibles", "colorful", "Containers",
    "Controller", "cookie cutter", "Cufflink", "custom", "darth vader",
    "Dc comics", "Deadpool", "Decor", "dental care", "Desk Accessories",
    "Desk item", "Desk organizer", "Dinosaurs", "Disney", "Disney frozen",
    "Dobby", "dogs", "Doraemon", "Dragonball", "drying hooks", "Earing stand",
    "Earrings", "Earrings Stand", "eco-friendly", "Elephant", "Ergonomic",
    "f1", "Fang", "Fashion", "fidget spinner", "figure", "Flexi",
    "floss holder", "Flower", "formula 1", "Fridge magnet", "funny", "gag gift",
    "Gaming", "Gandalf", "Gift Ideas", "goku", "Gun", "hair clip", "Hair Pin",
    "halloween", "Harry potter", "Harry potter wand", "headphones holder",
    "headphones stand", "Hedwig", "Hermione", "Hogwarts", "Home Decor",
    "Home Organization", "Hook", "hulk", "humor", "iron man", "jewelry",
    "Jewelry Box", "key chain", "key holder", "keychain", "kids", "Kids Toys",
    "kitchen", "knife", "lamp", "Landmarks", "light", "Limited Edition",
    "lithopane", "Lord of the rings", "LOTR", "Lotus", "Luffy", "makerworld",
    "Makeup accessories", "Marvel", "Mini gun", "Minimalist", "Mobile holder",
    "Modern Decor", "Naruto", "Nature-inspired", "Necklace", "New Arrival",
    "novelty", "Office Supplies", "One piece", "oral hygiene", "Ornament",
    "Paint It yourself", "Party Decor", "pendant", "pets", "phone grip",
    "Phone Holders", "Phone Stands", "Pikachu", "planters", "Pokemon",
    "popeye", "pots", "Psychic Type", "ramadan", "recycled", "reusable",
    "Ring holder", "Rings", "Sculpture", "Shark", "Shelf", "Shrek",
    "Simpsons", "sink item", "Skulls", "Smartphone Accessory", "soap dish",
    "soap holder", "space saving", "Spiderman", "Squid Games", "Starwars",
    "stash box", "stationary", "storage box", "storage solution",
    "storm trooper", "Superheroes", "Superman", "table item", "tealight",
    "tech", "throwable", "Toilet paper", "toothbrush cover", "toothpaste cap",
    "Toothpaste Dispenser", "Toothpaste Squeezer", "toys", "Trending",
    "Tube Dispenser", "tube squeezer", "Umbrella", "Unique Gifts", "Vase",
    "Voldemort", "Voronoi", "Wall art", "wall Hook", "wall-mounted", "wand",
    "Whistle", "Xbox", "yoda",
    # Pen holder specific
    "Sleek pen holder", "Pen holder", "luxury pen holder", "Geeky",
    "custom pen holder", "Desk organizer", "Stationary"
]

# ── KEYWORD → TAG MAPPING ─────────────────────────────────────────
KEYWORD_TAG_MAP = {
    "batman": ["Batman", "Dc comics", "Superheroes", "Collectible"],
    "spiderman": ["Spiderman", "Marvel", "Superheroes", "Collectible"],
    "superman": ["Superman", "Dc comics", "Superheroes", "Collectible"],
    "deadpool": ["Deadpool", "Marvel", "Superheroes", "Collectible"],
    "iron man": ["iron man", "Marvel", "Superheroes", "Collectible"],
    "hulk": ["hulk", "Marvel", "Superheroes", "Collectible"],
    "captain america": ["captain america", "Marvel", "Superheroes", "Collectible"],
    "avenger": ["Avengers", "Marvel", "Superheroes", "Collectible"],
    "venom": ["Marvel", "Superheroes", "Collectible"],
    "black panther": ["Marvel", "Superheroes", "Collectible"],
    "thor": ["Marvel", "Superheroes", "Collectible"],
    "wolverine": ["Marvel", "Superheroes", "Collectible"],
    "star wars": ["Starwars", "Collectible", "Sci-Fi"],
    "storm trooper": ["storm trooper", "Starwars", "Collectible"],
    "darth vader": ["darth vader", "Starwars", "Collectible"],
    "yoda": ["yoda", "Starwars", "Collectible"],
    "harry potter": ["Harry potter", "Hogwarts", "Collectible"],
    "hermione": ["Hermione", "Harry potter", "Hogwarts"],
    "gandalf": ["Gandalf", "Lord of the rings", "LOTR"],
    "dragon": ["Articulated Dragon", "bone dragon", "figure"],
    "articulated": ["Articulated", "Flexi", "toys"],
    "pikachu": ["Pikachu", "Pokemon", "Collectible"],
    "pokemon": ["Pokemon", "Collectible", "figure"],
    "goku": ["goku", "Dragonball", "Collectible"],
    "naruto": ["Naruto", "Collectible", "figure"],
    "luffy": ["Luffy", "One piece", "Collectible"],
    "shrek": ["Shrek", "funny", "Collectible"],
    "simpsons": ["Simpsons", "funny", "Collectible"],
    "doraemon": ["Doraemon", "kids", "Collectible"],
    "disney": ["Disney", "Collectible"],
    "pen holder": ["Pen holder", "Desk organizer", "Desk Accessories",
                   "custom pen holder", "stationary", "Office Supplies", "Geeky"],
    "desk": ["Desk Accessories", "Desk organizer", "Desk item", "Office Supplies"],
    "lamp": ["lamp", "light", "Castle lamp", "Home Decor"],
    "vase": ["Vase", "Home Decor", "Modern Decor"],
    "hook": ["Hook", "wall Hook", "wall-mounted", "Home Organization"],
    "bookend": ["Bookend", "book accessories", "Bookish gifts"],
    "bookmark": ["bookmarks", "Book marks", "Bookish essentials"],
    "soap": ["soap dish", "soap holder", "bathroom accessory", "Bathroom Decor"],
    "toothbrush": ["toothbrush cover", "dental care", "oral hygiene", "Bathroom Decor"],
    "toothpaste": ["Toothpaste Dispenser", "Toothpaste Squeezer", "dental care"],
    "phone": ["Phone Holders", "Phone Stands", "Smartphone Accessory", "Mobile holder"],
    "headphone": ["headphones holder", "headphones stand", "tech"],
    "jewelry": ["jewelry", "Jewelry Box", "Necklace", "Rings"],
    "earring": ["Earrings", "Earrings Stand", "jewelry"],
    "keychain": ["keychain", "key holder", "key chain"],
    "halloween": ["halloween", "Skulls", "funny"],
    "skull": ["Skulls", "halloween", "Collectible"],
    "cat": ["cats", "pets", "Animal Design"],
    "dog": ["dogs", "pets", "Animal Design"],
    "elephant": ["Elephant", "Animal Design"],
    "shark": ["Shark", "Animal Design"],
    "dinosaur": ["Dinosaurs", "Animal Design", "kids"],
    "flower": ["Flower", "Nature-inspired", "Home Decor"],
    "gaming": ["Gaming", "Controller", "tech"],
    "xbox": ["Xbox", "Gaming", "Controller"],
    "formula 1": ["formula 1", "f1", "Collectible"],
    "f1": ["f1", "formula 1", "Collectible"],
    "wand": ["wand", "Harry potter wand", "Harry potter"],
    "gun": ["Gun", "Mini gun", "novelty"],
    "fidget": ["fidget spinner", "kids", "toys"],
    "magnet": ["Fridge magnet", "Home Decor"],
    "ramadan": ["ramadan", "eid", "Home Decor"],
    "eid": ["eid", "ramadan", "Gift Ideas"],
    "christmas": ["Gift Ideas", "Ornament", "Home Decor"],
    "ornament": ["Ornament", "Home Decor", "Gift Ideas"],
    "sculpture": ["Sculpture", "Collectible", "Home Decor"],
    "bust": ["Bust", "Sculpture", "Collectible"],
    "wall": ["Wall art", "wall Hook", "wall-mounted", "Home Decor"],
    "container": ["Containers", "storage box", "storage solution"],
    "storage": ["storage box", "storage solution", "Home Organization"],
    "planter": ["planters", "pots", "Home Decor"],
    "cookie": ["cookie cutter", "kitchen"],
    "statue": ["Sculpture", "Collectible", "figure"],
    "liberty": ["Landmarks", "Sculpture", "Collectible"],
    "viking": ["Sculpture", "Collectible", "figure"],
    "mummy": ["halloween", "Collectible", "figure"],
    "custom": ["custom", "Unique Gifts", "Gift Ideas"],
    "luxury": ["luxury pen holder", "Minimalist", "Modern Decor"],
    "mini": ["Mini gun", "novelty", "Collectible"],
}


def get_smart_tags(title):
    """Match title keywords to relevant tags."""
    title_lower = title.lower()
    matched_tags = set()

    # Always include these base tags
    matched_tags.update(["3D Printed", "3d-print", "makerworld", "Unique Gifts", "Gift Ideas", "New Arrival"])

    # Match against keyword map
    for keyword, tags in KEYWORD_TAG_MAP.items():
        if keyword in title_lower:
            matched_tags.update(tags)

    # Direct tag matching
    for tag in ALL_TAGS:
        if tag.lower() in title_lower:
            matched_tags.add(tag)

    return ", ".join(sorted(matched_tags))


def generate_description_gemini(title, image_path=None):
    """Generate product description using Gemini AI."""
    print(f"   Generating AI description...")

    prompt = f"""Write a compelling Shopify product description for this 3d printed product.

Product name: {title}

Requirements:
- Must include the keyword "3d printed" naturally at least twice
- Write exactly 3 short paragraphs
- Highlight uniqueness, quality, and decorative or functional value
- Mention it makes a great gift
- End with a call to action like "Order yours today"
- Friendly and engaging tone
- Return HTML using only <p> tags
- Do not include the product title in the description
- Keep it under 150 words total"""

    parts = []

    # Add image if available
    if image_path and os.path.exists(image_path):
        try:
            with open(image_path, "rb") as f:
                image_data = base64.b64encode(f.read()).decode("utf-8")
            parts.append({
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": image_data
                }
            })
        except Exception as e:
            print(f"   Image load skipped: {e}")

    parts.append({"text": prompt})

    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}",
            headers={"Content-Type": "application/json"},
            json={
                "contents": [{"parts": parts}],
                "generationConfig": {
                    "temperature": 0.8,
                    "maxOutputTokens": 512
                }
            },
            timeout=30
        )

        if response.status_code == 200:
            data = response.json()
            # Check for valid response structure
            candidates = data.get("candidates", [])
            if candidates and candidates[0].get("content", {}).get("parts"):
                text = candidates[0]["content"]["parts"][0]["text"]
                text = re.sub(r'```html|```', '', text).strip()
                print(f"   ✅ Description generated")
                return text
            else:
                print(f"   ⚠️ Gemini returned empty response, using fallback")
                return fallback_description(title)
        else:
            print(f"   ❌ Gemini error ({response.status_code}), using fallback")
            return fallback_description(title)

    except Exception as e:
        print(f"   ❌ Gemini exception: {e}, using fallback")
        return fallback_description(title)


def fallback_description(title):
    """Fallback description if Gemini fails."""
    clean = title.replace("!", "").replace("-", " ")
    return f"""<p>Introducing our stunning 3d printed {clean} — a unique piece crafted with precision and passion for detail.</p>
<p>Every aspect of this 3d printed design has been carefully optimised to ensure the highest quality finish. Whether for display, collecting, or everyday use, it is guaranteed to turn heads and spark conversations.</p>
<p>This makes a wonderful gift for collectors, hobbyists, and fans alike. Order yours today and experience the magic of premium 3d printed art!</p>"""


def upload_image_to_shopify(product_id, image_path):
    """Upload a single image to a Shopify product."""
    try:
        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        filename = os.path.basename(image_path)
        payload = {
            "image": {
                "attachment": image_data,
                "filename": filename
            }
        }
        response = requests.post(
            f"{BASE_URL}/products/{product_id}/images.json",
            headers=SHOPIFY_HEADERS,
            json=payload
        )
        if response.status_code == 200:
            print(f"      ✅ {filename}")
            return True
        else:
            print(f"      ❌ {filename} — {response.text[:80]}")
            return False
    except Exception as e:
        print(f"      ❌ Image error: {e}")
        return False


def create_shopify_product(title, description, tags):
    """Create a draft product with color variants and inventory."""

    # Build variants for each color
    variants = []
    for color in COLORS:
        variants.append({
            "option1": color,
            "price": "0.00",  # Set price to 0 — you update manually
            "inventory_management": "shopify",
            "inventory_policy": "deny",
            "inventory_quantity": 100,
            "fulfillment_service": "manual",
            "requires_shipping": True,
            "taxable": True
        })

    payload = {
        "product": {
            "title": title,
            "body_html": description,
            "status": "draft",
            "tags": tags,
            "product_type": "3D Print",
            "options": [
                {"name": "Color", "values": COLORS}
            ],
            "variants": variants
        }
    }

    response = requests.post(
        f"{BASE_URL}/products.json",
        headers=SHOPIFY_HEADERS,
        json=payload
    )

    if response.status_code == 201:
        product = response.json()["product"]
        product_id = product["id"]
        variant_count = len(product.get("variants", []))
        print(f"   ✅ Product created (ID: {product_id}) with {variant_count} color variants")
        return product_id
    else:
        print(f"   ❌ Failed to create: {response.text[:300]}")
        return None


def get_first_image(folder_path):
    """Get first product image from folder."""
    for f in sorted(os.listdir(folder_path)):
        if f.startswith("product_") and f.lower().endswith(".jpg"):
            return os.path.join(folder_path, f)
    for f in sorted(os.listdir(folder_path)):
        if f.lower().endswith(".jpg"):
            return os.path.join(folder_path, f)
    return None


def upload_folder_to_shopify(folder_path):
    """Process one product folder and upload to Shopify."""
    title = os.path.basename(folder_path)
    print(f"\n>> Uploading: {title}")

    # Get tags
    tags = get_smart_tags(title)
    print(f"   Tags: {tags[:80]}...")

    # Get first image for Gemini
    first_image = get_first_image(folder_path)

    # Generate description
    description = generate_description_gemini(title, first_image)

    # Create product with variants
    product_id = create_shopify_product(title, description, tags)
    if not product_id:
        return False

    # Collect images — product_ first then comment_
    all_images = []
    for f in sorted(os.listdir(folder_path)):
        if f.startswith("product_") and f.lower().endswith(".jpg"):
            all_images.append(os.path.join(folder_path, f))
    for f in sorted(os.listdir(folder_path)):
        if f.startswith("comment_") and f.lower().endswith(".jpg"):
            all_images.append(os.path.join(folder_path, f))

    print(f"   Uploading {len(all_images)} images...")
    img_success = 0
    for img_path in all_images:
        if upload_image_to_shopify(product_id, img_path):
            img_success += 1
        time.sleep(0.3)  # avoid rate limit

    print(f"   Images: {img_success}/{len(all_images)} uploaded")
    print(f"   🔗 https://admin.shopify.com/store/{STORE_HANDLE}/products/{product_id}")
    return True


def run_uploader():
    print("=" * 55)
    print("    MAKERWORLD → SHOPIFY UPLOADER")
    print("    Colors: Gray, White, Pink, Yellow, Green,")
    print("            Black, Blue, Red, Gold")
    print("    Quantity: 100 per variant")
    print("=" * 55)

    root_folder = input("\nPaste the folder path with downloaded models: ").strip().strip('"')

    if not os.path.exists(root_folder):
        print(f"❌ Folder not found: {root_folder}")
        return

    folders = sorted([
        os.path.join(root_folder, f)
        for f in os.listdir(root_folder)
        if os.path.isdir(os.path.join(root_folder, f))
    ])

    if not folders:
        print("❌ No product folders found.")
        return

    print(f"\n✅ Found {len(folders)} product folders:")
    for f in folders:
        print(f"   - {os.path.basename(f)}")

    confirm = input(f"\nUpload all {len(folders)} to Shopify as drafts? (yes/no): ").strip().lower()
    if confirm != "yes":
        print("Cancelled.")
        return

    success = 0
    failed = 0
    for folder in folders:
        try:
            if upload_folder_to_shopify(folder):
                success += 1
            else:
                failed += 1
        except Exception as e:
            print(f"   ❌ Error: {e}")
            failed += 1
        time.sleep(1)  # polite delay between products

    print(f"\n{'='*55}")
    print(f"  DONE!")
    print(f"  ✅ Uploaded : {success}")
    print(f"  ❌ Failed   : {failed}")
    print(f"  🔗 Drafts   : https://admin.shopify.com/store/{STORE_HANDLE}/products?status=draft")
    print(f"{'='*55}")


if __name__ == "__main__":
    run_uploader()