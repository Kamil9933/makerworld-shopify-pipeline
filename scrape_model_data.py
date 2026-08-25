import os
import time
import json
import random
import csv
import requests
import re
import zipfile
from datetime import datetime
from playwright.sync_api import sync_playwright

try:
    from playwright_stealth import stealth_sync
except ImportError:
    print("playwright-stealth not found. Running without it...")
    stealth_sync = None

# ══════════════════════════════════════════════════════════════════
#  CONFIG  —  edit these before running
# ══════════════════════════════════════════════════════════════════
# Output directory. Override with the SCRAPE_OUTPUT_DIR environment variable.
SAVE_ROOT  = os.environ.get("SCRAPE_OUTPUT_DIR", "output")
os.makedirs(SAVE_ROOT, exist_ok=True)
LOG_FILE   = os.path.join(SAVE_ROOT, "failed_urls.txt")
DONE_FILE  = os.path.join(SAVE_ROOT, "completed_urls.txt")
CSV_FILE   = os.path.join(SAVE_ROOT, "products_summary.csv")

MAX_PRODUCT_IMAGES = 15   # max gallery images per product
MAX_COMMENT_IMAGES = 30   # max comment/make images per product
SCROLL_ROUNDS      = 10   # scroll passes to load lazy content
DELAY_MIN          = 4    # minimum seconds between products
DELAY_MAX          = 9    # maximum seconds between products
# ══════════════════════════════════════════════════════════════════


def sanitize(name):
    clean = re.sub(r'[\\/*?:"<>|]', "", name).strip()
    return clean[:100]


def random_sleep(min_s=DELAY_MIN, max_s=DELAY_MAX):
    time.sleep(random.uniform(min_s, max_s))


def download_asset(url, folder, filename, cookies=None, stream=False):
    """Download any asset (image / gif / video) via requests."""
    if not url:
        return False
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/123.0.0.0 Safari/537.36"
            ),
            "Referer": "https://makerworld.com/"
        }
        response = requests.get(
            url, headers=headers, cookies=cookies,
            timeout=30, stream=stream
        )
        if response.status_code == 200:
            path = os.path.join(folder, filename)
            with open(path, 'wb') as f:
                if stream:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                else:
                    f.write(response.content)
            return True
    except Exception as e:
        print(f"   [ASSET ERROR] {filename}: {e}")
    return False


def unzip_and_clean(zip_path, extract_to):
    try:
        if zipfile.is_zipfile(zip_path):
            with zipfile.ZipFile(zip_path, 'r') as zf:
                zf.extractall(extract_to)
            os.remove(zip_path)
            print("      [ZIP] Extracted and deleted.")
        else:
            print("      [ZIP] Not a valid ZIP — keeping file as-is.")
    except Exception as e:
        print(f"      [ZIP ERROR]: {e}")


def get_browser_cookies(page):
    raw = page.context.cookies()
    return {c['name']: c['value'] for c in raw}


# ──────────────────────────────────────────────────────────────────
#  URL FILE HELPERS
# ──────────────────────────────────────────────────────────────────

def load_urls_from_file(filepath):
    urls = []
    filepath = filepath.strip().strip('"')
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                clean = line.split('?')[0].split('#')[0]
                if 'makerworld.com/en/models/' in clean:
                    if clean not in urls:
                        urls.append(clean)
                else:
                    print(f"   [SKIP] Not a model URL: {line}")
    except FileNotFoundError:
        print(f"❌ File not found: {filepath}")
    return urls


def load_completed_urls():
    if not os.path.exists(DONE_FILE):
        return set()
    with open(DONE_FILE, 'r', encoding='utf-8') as f:
        return set(line.strip() for line in f if line.strip())


def mark_completed(url):
    with open(DONE_FILE, 'a', encoding='utf-8') as f:
        f.write(url + '\n')


def log_failed(url, reason):
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(f"{url} | {reason}\n")


# ──────────────────────────────────────────────────────────────────
#  CSV SUMMARY
# ──────────────────────────────────────────────────────────────────

CSV_HEADERS = [
    "title", "url", "folder", "category", "designer",
    "likes", "downloads", "makes", "comments",
    "release_date", "profile_count", "profiles_json",
    "image_count", "files_downloaded", "has_3mf", "has_stl",
    "scraped_at"
]

def init_csv():
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            writer.writeheader()

def append_csv(row: dict):
    with open(CSV_FILE, 'a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writerow({k: row.get(k, "") for k in CSV_HEADERS})


# ──────────────────────────────────────────────────────────────────
#  METADATA SCRAPING
# ──────────────────────────────────────────────────────────────────

def scrape_metadata(page, url):
    """Extract title, description, tags, stats, print profiles."""
    meta = {
        "url": url,
        "title": "",
        "description": "",
        "category": "",
        "designer": "",
        "tags": [],
        "likes": "",
        "downloads": "",
        "makes": "",
        "comments": "",
        "release_date": "",
        "print_profiles": [],
        "scraped_at": datetime.now().isoformat()
    }

    # Title
    try:
        meta["title"] = page.locator("h1").first.inner_text().strip()
    except:
        meta["title"] = url.split("/")[-1]

    # Description
    try:
        desc_el = page.locator(
            '[class*="description"], [class*="detail-desc"], '
            '[class*="model-desc"], article'
        ).first
        meta["description"] = desc_el.inner_text().strip()[:2000]
    except:
        pass

    # Category breadcrumb  (e.g. "Household > Decor")
    try:
        crumbs = page.locator(
            '[class*="breadcrumb"] a, [class*="category"] a'
        ).all()
        meta["category"] = " > ".join(
            c.inner_text().strip() for c in crumbs if c.inner_text().strip()
        )
    except:
        pass

    # Designer name
    try:
        designer_el = page.locator(
            '[class*="designer"] [class*="name"], '
            '[class*="author"] [class*="name"], '
            '[class*="username"]'
        ).first
        meta["designer"] = designer_el.inner_text().strip()
    except:
        pass

    # Tags
    try:
        tag_els = page.locator('[class*="tag"]').all()
        meta["tags"] = list({
            t.inner_text().strip()
            for t in tag_els
            if t.inner_text().strip() and len(t.inner_text().strip()) < 40
        })[:20]
    except:
        pass

    # Stats bar  (likes / downloads / makes / comments)
    try:
        stat_text = page.locator(
            '[class*="statistic"], [class*="stats"], [class*="count"]'
        ).all()
        nums = []
        for el in stat_text:
            t = el.inner_text().strip()
            if re.match(r'^[\d,.km]+$', t, re.I):
                nums.append(t)
        if len(nums) >= 1: meta["likes"]     = nums[0]
        if len(nums) >= 2: meta["downloads"] = nums[1]
        if len(nums) >= 3: meta["makes"]     = nums[2]
        if len(nums) >= 4: meta["comments"]  = nums[3]
    except:
        pass

    # Release date
    try:
        date_el = page.locator(
            '[class*="release"], [class*="date"], time'
        ).first
        meta["release_date"] = date_el.inner_text().strip()
    except:
        pass

    # Print profiles
    try:
        profile_rows = page.locator(
            '[class*="printProfile"], [class*="print-profile"], '
            '[class*="profile-item"], [class*="profileCard"]'
        ).all()
        for row in profile_rows:
            text = row.inner_text().strip()
            if text:
                meta["print_profiles"].append(text.replace("\n", " | "))
    except:
        pass

    return meta


# ──────────────────────────────────────────────────────────────────
#  IMAGE / GIF / VIDEO SCRAPING
# ──────────────────────────────────────────────────────────────────

def scrape_media(page, product_folder, cookies):
    """
    Scrape:
      - Product gallery images  → product_0.jpg … (saved as cover_0.jpg for first)
      - GIFs                    → product_X.gif
      - Videos                  → video_X.mp4
      - Comment / make photos   → comment_X.jpg
    """
    img_idx     = 0
    comment_idx = 0
    video_idx   = 0
    gif_idx     = 0
    seen_urls   = set()

    # ── Gallery images ────────────────────────────────────────────
    print("   Scraping gallery images...")
    gallery_imgs = page.locator(
        'img[src*="bblmw.com"], img[src*="makerworld.com"]'
    ).all()

    for img in gallery_imgs:
        src = img.get_attribute("src") or ""
        if any(skip in src for skip in ["avatar", "icon", "logo", "profile", "badge"]):
            continue
        if src and src not in seen_urls:
            seen_urls.add(src)
            high_res = re.sub(r'/thumbnail/', '/original/', src)
            high_res = re.sub(r'_thumbnail', '', high_res)

            # Detect gif
            if ".gif" in src.lower():
                filename = f"product_{gif_idx}.gif"
                gif_idx += 1
            else:
                filename = "cover_0.jpg" if img_idx == 0 else f"product_{img_idx}.jpg"

            ok = download_asset(high_res, product_folder, filename, cookies)
            if not ok:
                download_asset(src, product_folder, filename, cookies)

            img_idx += 1
            if img_idx >= MAX_PRODUCT_IMAGES:
                break

    print(f"   Gallery saved: {img_idx} images, {gif_idx} GIFs")

    # ── Videos ───────────────────────────────────────────────────
    print("   Looking for videos...")
    video_els = page.locator('video source, video[src]').all()
    for vel in video_els:
        src = vel.get_attribute("src") or ""
        if src and src not in seen_urls:
            seen_urls.add(src)
            filename = f"video_{video_idx}.mp4"
            ok = download_asset(src, product_folder, filename, cookies, stream=True)
            if ok:
                print(f"   Video saved: {filename}")
                video_idx += 1

    # Also check for video tags directly
    video_direct = page.locator('video[src]').all()
    for vel in video_direct:
        src = vel.get_attribute("src") or ""
        if src and src not in seen_urls and src.startswith("http"):
            seen_urls.add(src)
            filename = f"video_{video_idx}.mp4"
            ok = download_asset(src, product_folder, filename, cookies, stream=True)
            if ok:
                print(f"   Video saved: {filename}")
                video_idx += 1

    # ── Scroll + comment photos ───────────────────────────────────
    print("   Scrolling for comment/make photos...")
    last_height = page.evaluate("document.body.scrollHeight")

    for _ in range(SCROLL_ROUNDS):
        page.evaluate("window.scrollBy(0, 900)")
        time.sleep(1.2)

        comment_imgs = page.locator(
            '.comment img, [class*="comment"] img, '
            '[class*="make"] img, [class*="reply"] img'
        ).all()

        for img in comment_imgs:
            src = img.get_attribute("src") or ""
            if not src or src in seen_urls:
                continue
            if "bblmw.com" not in src:
                continue
            if any(skip in src for skip in ["avatar", "icon", "profile"]):
                continue
            seen_urls.add(src)
            download_asset(src, product_folder, f"comment_{comment_idx}.jpg", cookies)
            comment_idx += 1
            if comment_idx >= MAX_COMMENT_IMAGES:
                break

        new_height = page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height

    print(f"   Comment/make photos saved: {comment_idx}")

    # Scroll back to top
    page.evaluate("window.scrollTo(0, 0)")
    time.sleep(1)

    return img_idx, comment_idx, video_idx


# ──────────────────────────────────────────────────────────────────
#  3MF DOWNLOAD  (per print profile)
# ──────────────────────────────────────────────────────────────────

def slugify_profile(text):
    """Turn profile label into a safe filename component."""
    text = re.sub(r'[^\w\s\-.]', '', text)
    text = re.sub(r'\s+', '_', text.strip())
    return text[:60]


def download_3mf_for_profile(page, profile_el, profile_label, product_folder):
    """
    Click a profile row, then open the dropdown and click 'Download 3MF'.
    Returns True on success.
    """
    safe_label = slugify_profile(profile_label)
    print(f"      Profile: {profile_label[:60]}")

    try:
        # 1. Click the profile row to select it
        profile_el.click()
        time.sleep(1.5)

        # 2. Click the dropdown arrow (▼) — it's a separate button next to
        #    the main green button, usually has aria-label or a caret class
        dropdown_btn = page.locator(
            'button[class*="dropdownArrow"], '
            'button[class*="dropdown-arrow"], '
            'button[class*="arrowBtn"], '
            '[class*="splitBtn"] button:last-child, '
            '[class*="split-btn"] button:last-child, '
            'button[class*="caret"], '
            '[class*="downloadBtn"] button:nth-child(2)'
        ).first

        if not dropdown_btn.is_visible(timeout=4000):
            # Fallback: find the ▼ button near the green download button
            dropdown_btn = page.locator(
                'button:near([class*="primaryButton"]):last-of-type'
            ).first

        dropdown_btn.click()
        time.sleep(1)

        # 3. Click "Download 3MF" in the menu
        mf_option = page.get_by_text("Download 3MF", exact=True).first
        if not mf_option.is_visible(timeout=4000):
            mf_option = page.get_by_text("Download 3MF", exact=False).first

        filename_on_disk = f"profile_{safe_label}.3mf"

        with page.expect_download(timeout=120000) as dl_info:
            mf_option.click()

        dl = dl_info.value
        # Use the browser-suggested name but prefix with our label
        suggested = dl.suggested_filename or filename_on_disk
        final_name = f"profile_{safe_label}_{suggested}" if not suggested.startswith("profile_") else suggested
        save_path = os.path.join(product_folder, final_name)
        dl.save_as(save_path)
        print(f"      ✅ Saved: {final_name}")
        return True

    except Exception as e:
        print(f"      ❌ 3MF download failed for profile '{profile_label[:40]}': {e}")
        return False


def download_all_profiles(page, product_folder):
    """
    Find all print profile rows, download 3MF for each.
    Falls back to STL/CAD if no 3MF available anywhere.
    Returns (has_3mf, has_stl, profiles_count).
    """
    has_3mf = False
    has_stl = False
    profiles_downloaded = 0

    # ── Find profile rows ─────────────────────────────────────────
    profile_locators = [
        '[class*="printProfile"]',
        '[class*="print-profile"]',
        '[class*="profileCard"]',
        '[class*="profile-item"]',
        '[class*="profileItem"]',
    ]

    profile_els = []
    for loc in profile_locators:
        els = page.locator(loc).all()
        if els:
            profile_els = els
            break

    # ── Check if 3MF option exists in dropdown at all ─────────────
    # Open the dropdown once to check
    three_mf_available = False
    try:
        dropdown_btn = page.locator(
            'button[class*="dropdownArrow"], '
            'button[class*="dropdown-arrow"], '
            'button[class*="arrowBtn"], '
            '[class*="splitBtn"] button:last-child, '
            '[class*="split-btn"] button:last-child, '
            'button[class*="caret"]'
        ).first
        dropdown_btn.click(timeout=5000)
        time.sleep(0.8)
        if page.get_by_text("Download 3MF", exact=False).is_visible(timeout=2000):
            three_mf_available = True
        # Close dropdown by pressing Escape
        page.keyboard.press("Escape")
        time.sleep(0.5)
    except:
        pass

    # ── Download 3MF per profile ──────────────────────────────────
    if three_mf_available and profile_els:
        print(f"   Found {len(profile_els)} print profile(s). Downloading 3MF for each...")
        for i, profile_el in enumerate(profile_els):
            try:
                label_raw = profile_el.inner_text().strip().replace("\n", " | ")
                label = f"{i+1}_{label_raw[:80]}" if label_raw else f"profile_{i+1}"
            except:
                label = f"profile_{i+1}"

            ok = download_3mf_for_profile(page, profile_el, label, product_folder)
            if ok:
                has_3mf = True
                profiles_downloaded += 1
            time.sleep(random.uniform(1.5, 3.0))

    elif three_mf_available and not profile_els:
        # Single profile / no profile list visible — just download once
        print("   No profile list found, downloading single 3MF...")
        try:
            dropdown_btn = page.locator(
                'button[class*="dropdownArrow"], '
                'button[class*="dropdown-arrow"], '
                '[class*="splitBtn"] button:last-child'
            ).first
            dropdown_btn.click(timeout=5000)
            time.sleep(0.8)
            mf_option = page.get_by_text("Download 3MF", exact=False).first
            with page.expect_download(timeout=120000) as dl_info:
                mf_option.click()
            dl = dl_info.value
            save_path = os.path.join(product_folder, dl.suggested_filename or "model.3mf")
            dl.save_as(save_path)
            print(f"   ✅ Saved: {dl.suggested_filename}")
            has_3mf = True
            profiles_downloaded = 1
        except Exception as e:
            print(f"   ❌ Single 3MF download failed: {e}")

    # ── Fallback: STL/CAD ─────────────────────────────────────────
    if not has_3mf:
        print("   3MF not available — trying STL/CAD fallback...")
        stl_downloaded = _download_stl_fallback(page, product_folder)
        if stl_downloaded:
            has_stl = True

    return has_3mf, has_stl, profiles_downloaded


def _download_stl_fallback(page, product_folder):
    """Original 4-strategy STL/CAD download, fixed strategy-2 bug."""

    # Strategy 1
    try:
        btn = page.locator('span.primaryButton').first
        if btn.is_visible(timeout=4000):
            with page.expect_download(timeout=120000) as dl_info:
                btn.click()
            dl = dl_info.value          # ← inside the with block
            zip_path = os.path.join(product_folder, dl.suggested_filename)
            dl.save_as(zip_path)
            print(f"   Downloaded (S1): {dl.suggested_filename}")
            unzip_and_clean(zip_path, product_folder)
            return True
    except:
        pass

    # Strategy 2  (bug fixed: dl_info.value now inside with block)
    try:
        btn = page.locator('[class*="primaryButton"]').first
        if btn.is_visible(timeout=4000):
            with page.expect_download(timeout=120000) as dl_info:
                btn.click()
                dl = dl_info.value      # ← fixed: inside the with block
            zip_path = os.path.join(product_folder, dl.suggested_filename)
            dl.save_as(zip_path)
            print(f"   Downloaded (S2): {dl.suggested_filename}")
            unzip_and_clean(zip_path, product_folder)
            return True
    except:
        pass

    # Strategy 3 — JS click
    try:
        with page.expect_download(timeout=120000) as dl_info:
            page.evaluate("""
                () => {
                    const btn = document.querySelector(
                        'span.primaryButton, [class*="primaryButton"]'
                    );
                    if (btn) btn.click();
                }
            """)
        dl = dl_info.value
        zip_path = os.path.join(product_folder, dl.suggested_filename)
        dl.save_as(zip_path)
        print(f"   Downloaded (S3): {dl.suggested_filename}")
        unzip_and_clean(zip_path, product_folder)
        return True
    except Exception as e:
        print(f"   [S3 JS ERROR]: {e}")

    # Strategy 4 — text match
    for btn_text in ["Download STL", "STL/CAD", "Download"]:
        try:
            btn = page.get_by_text(btn_text, exact=False).first
            if btn.is_visible(timeout=3000):
                with page.expect_download(timeout=120000) as dl_info:
                    btn.click()
                dl = dl_info.value
                zip_path = os.path.join(product_folder, dl.suggested_filename)
                dl.save_as(zip_path)
                print(f"   Downloaded (S4): {dl.suggested_filename}")
                unzip_and_clean(zip_path, product_folder)
                return True
        except:
            continue

    print("   [SKIP] Could not download any files.")
    return False


# ──────────────────────────────────────────────────────────────────
#  MAIN BOT
# ──────────────────────────────────────────────────────────────────

def run_bot():
    os.makedirs(SAVE_ROOT, exist_ok=True)
    init_csv()

    print("=" * 60)
    print("    MAKERWORLD SCRAPER V3")
    print("    3MF per profile | metadata | videos | summary CSV")
    print("=" * 60)

    txt_file = input("\nPaste path to your URLs .txt file: ").strip().strip('"')
    urls = load_urls_from_file(txt_file)

    if not urls:
        print("❌ No valid MakerWorld model URLs found in file.")
        return

    completed = load_completed_urls()
    remaining = [u for u in urls if u not in completed]
    already_done = len(urls) - len(remaining)

    print(f"\n  Total in file   : {len(urls)}")
    if already_done:
        print(f"  Already done    : {already_done} (skipping)")
    print(f"  To process      : {len(remaining)}")

    if not remaining:
        print("\n✅ Everything already completed!")
        return

    confirm = input(f"\nStart processing {len(remaining)} models? (yes/no): ").strip().lower()
    if confirm != "yes":
        print("Cancelled.")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/123.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
            accept_downloads=True
        )
        page = context.new_page()

        if stealth_sync:
            stealth_sync(page)

        # ── Login ─────────────────────────────────────────────────
        print("\n--- LOGIN ---")
        page.goto("https://makerworld.com/en")
        print("1. Log into MakerWorld in the browser window.")
        print("2. Once fully logged in, press ENTER here.")
        input("Press ENTER to begin scraping...")

        try:
            page.get_by_role("button", name=re.compile("Accept", re.I)).click(timeout=3000)
        except:
            pass

        success = 0
        failed  = 0
        skipped_count = already_done

        for idx, url in enumerate(remaining, 1):
            print(f"\n{'─'*60}")
            print(f"[{idx}/{len(remaining)}] {url}")

            try:
                page.goto(url, wait_until="domcontentloaded")
                time.sleep(4)

                # ── Metadata ──────────────────────────────────────
                meta = scrape_metadata(page, url)
                title = sanitize(meta["title"]) or f"model_{idx}"
                print(f"   Title    : {title}")
                print(f"   Designer : {meta['designer']}")
                print(f"   Profiles : {len(meta['print_profiles'])}")

                # ── Folder check ──────────────────────────────────
                product_folder = os.path.join(SAVE_ROOT, title)
                if os.path.exists(product_folder) and len(os.listdir(product_folder)) > 0:
                    print(f"   [SKIP] Folder exists with content.")
                    mark_completed(url)
                    skipped_count += 1
                    continue

                os.makedirs(product_folder, exist_ok=True)

                # Save metadata JSON immediately
                meta_path = os.path.join(product_folder, "details.json")
                with open(meta_path, 'w', encoding='utf-8') as f:
                    json.dump(meta, f, ensure_ascii=False, indent=2)

                cookies = get_browser_cookies(page)

                # ── Media ─────────────────────────────────────────
                img_count, comment_count, video_count = scrape_media(
                    page, product_folder, cookies
                )
                total_media = img_count + comment_count + video_count
                print(f"   Media    : {img_count} images, {comment_count} comments, {video_count} videos")

                # ── Files ─────────────────────────────────────────
                print("   Downloading files...")
                has_3mf, has_stl, profiles_dl = download_all_profiles(page, product_folder)

                # ── Close any lingering popups ─────────────────────
                try:
                    close_btn = page.locator(
                        'button[aria-label="Close"], '
                        '[class*="close-btn"], '
                        '[class*="modal"] button'
                    ).first
                    if close_btn.is_visible(timeout=2000):
                        close_btn.click()
                except:
                    pass

                # ── CSV row ───────────────────────────────────────
                append_csv({
                    "title":           title,
                    "url":             url,
                    "folder":          product_folder,
                    "category":        meta["category"],
                    "designer":        meta["designer"],
                    "likes":           meta["likes"],
                    "downloads":       meta["downloads"],
                    "makes":           meta["makes"],
                    "comments":        meta["comments"],
                    "release_date":    meta["release_date"],
                    "profile_count":   profiles_dl,
                    "profiles_json":   json.dumps(meta["print_profiles"]),
                    "image_count":     total_media,
                    "files_downloaded": profiles_dl,
                    "has_3mf":         has_3mf,
                    "has_stl":         has_stl,
                    "scraped_at":      meta["scraped_at"]
                })

                mark_completed(url)
                success += 1
                print(f"   ✅ Done  ({success} success, {failed} failed so far)")

            except Exception as e:
                print(f"   ❌ Error: {e}")
                log_failed(url, str(e))
                failed += 1

            random_sleep()

        browser.close()

    print(f"\n{'='*60}")
    print(f"  FINISHED!")
    print(f"  ✅ Success  : {success}")
    print(f"  ⏭️  Skipped  : {skipped_count}")
    print(f"  ❌ Failed   : {failed}")
    if failed:
        print(f"  📄 Failed URLs : {LOG_FILE}")
    print(f"  📊 CSV summary : {CSV_FILE}")
    print(f"  📁 Files saved : {SAVE_ROOT}")
    print(f"{'='*60}")


if __name__ == "__main__":
    run_bot()
