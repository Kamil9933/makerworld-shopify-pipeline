import os
import time
import json
import requests
import re
import zipfile
from playwright.sync_api import sync_playwright

try:
    from playwright_stealth import stealth_sync
except ImportError:
    print("Stealth library not found. Running without it...")
    stealth_sync = None

# ── CONFIG ─────────────────────────────────────────────────────────
# Output directory. Override with the SCRAPE_OUTPUT_DIR environment variable.
SAVE_ROOT = os.environ.get("SCRAPE_OUTPUT_DIR", "output")
os.makedirs(SAVE_ROOT, exist_ok=True)
LOG_FILE = os.path.join(SAVE_ROOT, "failed_urls.txt")
DONE_FILE = os.path.join(SAVE_ROOT, "completed_urls.txt")


def sanitize(name):
    clean = re.sub(r'[\\/*?:"<>|]', "", name).strip()
    return clean[:100]


def download_asset(url, folder, filename, cookies=None):
    if not url:
        return False
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Referer": "https://makerworld.com/"
        }
        response = requests.get(url, headers=headers, cookies=cookies, timeout=15)
        if response.status_code == 200:
            with open(os.path.join(folder, filename), 'wb') as f:
                f.write(response.content)
            return True
    except Exception as e:
        print(f"   [ASSET ERROR]: {e}")
    return False


def unzip_and_clean(zip_path, extract_to):
    try:
        if zipfile.is_zipfile(zip_path):
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_to)
            os.remove(zip_path)
            print("   [CLEANUP]: ZIP extracted and deleted.")
        else:
            print("   [ZIP]: File is not a valid ZIP.")
    except Exception as e:
        print(f"   [ZIP ERROR]: {e}")


def get_browser_cookies(page):
    raw = page.context.cookies()
    return {c['name']: c['value'] for c in raw}


def load_urls_from_file(filepath):
    """Read URLs from txt file, skip empty lines and comments."""
    urls = []
    filepath = filepath.strip().strip('"')
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    # Clean up URL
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
    """Load already completed URLs to skip them."""
    if not os.path.exists(DONE_FILE):
        return set()
    with open(DONE_FILE, 'r', encoding='utf-8') as f:
        return set(line.strip() for line in f if line.strip())


def mark_completed(url):
    """Mark a URL as completed."""
    with open(DONE_FILE, 'a', encoding='utf-8') as f:
        f.write(url + '\n')


def log_failed(url, reason):
    """Log failed URL for retry later."""
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(f"{url} | {reason}\n")


def scrape_images(page, product_folder, cookies):
    """Scrape product gallery images + comment/make photos."""
    img_idx = 0
    seen_urls = set()

    print("   Scraping product gallery images...")
    gallery_imgs = page.locator(
        'img[src*="bblmw.com"], img[src*="makerworld"]'
    ).all()

    for img in gallery_imgs:
        src = img.get_attribute("src") or ""
        if any(skip in src for skip in ["avatar", "icon", "logo", "profile"]):
            continue
        if src and src not in seen_urls:
            seen_urls.add(src)
            high_res = re.sub(r'/thumbnail/', '/original/', src)
            high_res = re.sub(r'_thumbnail', '', high_res)
            success = download_asset(high_res, product_folder, f"product_{img_idx}.jpg", cookies)
            if not success:
                download_asset(src, product_folder, f"product_{img_idx}.jpg", cookies)
            img_idx += 1
            if img_idx >= 15:
                break

    print(f"   Product images saved: {img_idx}")

    print("   Scrolling for comment/make photos...")
    comment_idx = 0
    last_height = page.evaluate("document.body.scrollHeight")

    for scroll_attempt in range(8):
        page.evaluate("window.scrollBy(0, 900)")
        time.sleep(1.5)

        comment_imgs = page.locator(
            '.comment img, [class*="comment"] img, [class*="make"] img, [class*="reply"] img'
        ).all()

        for img in comment_imgs:
            src = img.get_attribute("src") or ""
            if src and src not in seen_urls and "bblmw.com" in src:
                if any(skip in src for skip in ["avatar", "icon", "profile"]):
                    continue
                seen_urls.add(src)
                download_asset(src, product_folder, f"comment_{comment_idx}.jpg", cookies)
                comment_idx += 1

        new_height = page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height

    print(f"   Comment/make photos saved: {comment_idx}")
    page.evaluate("window.scrollTo(0, 0)")
    time.sleep(1)

    return img_idx + comment_idx


def download_model_files(page, product_folder):
    """Try multiple strategies to click the Download STL/CAD Files button."""
    downloaded = False

    try:
        btn = page.locator('span.primaryButton').first
        if btn.is_visible(timeout=5000):
            with page.expect_download(timeout=120000) as dl_info:
                btn.click()
            dl = dl_info.value
            zip_path = os.path.join(product_folder, dl.suggested_filename)
            dl.save_as(zip_path)
            print(f"   Downloaded: {dl.suggested_filename}")
            unzip_and_clean(zip_path, product_folder)
            downloaded = True
    except:
        pass

    if not downloaded:
        try:
            btn = page.locator('[class*="primaryButton"]').first
            if btn.is_visible(timeout=5000):
                with page.expect_download(timeout=120000) as dl_info:
                    btn.click()
            dl = dl_info.value
            zip_path = os.path.join(product_folder, dl.suggested_filename)
            dl.save_as(zip_path)
            print(f"   Downloaded: {dl.suggested_filename}")
            unzip_and_clean(zip_path, product_folder)
            downloaded = True
        except:
            pass

    if not downloaded:
        try:
            with page.expect_download(timeout=120000) as dl_info:
                page.evaluate("""
                    () => {
                        const btn = document.querySelector('span.primaryButton, [class*="primaryButton"]');
                        if (btn) btn.click();
                    }
                """)
            dl = dl_info.value
            zip_path = os.path.join(product_folder, dl.suggested_filename)
            dl.save_as(zip_path)
            print(f"   Downloaded: {dl.suggested_filename}")
            unzip_and_clean(zip_path, product_folder)
            downloaded = True
        except Exception as e:
            print(f"   [JS CLICK ERROR]: {e}")

    if not downloaded:
        try:
            for btn_text in ["Download STL", "STL/CAD", "Download"]:
                try:
                    btn = page.get_by_text(btn_text, exact=False).first
                    if btn.is_visible(timeout=3000):
                        with page.expect_download(timeout=120000) as dl_info:
                            btn.click()
                        dl = dl_info.value
                        zip_path = os.path.join(product_folder, dl.suggested_filename)
                        dl.save_as(zip_path)
                        print(f"   Downloaded: {dl.suggested_filename}")
                        unzip_and_clean(zip_path, product_folder)
                        downloaded = True
                        break
                except:
                    continue
        except Exception as e:
            print(f"   [TEXT CLICK ERROR]: {e}")

    if not downloaded:
        print("   [SKIP]: Could not find download button.")

    return downloaded


def run_bot():
    os.makedirs(SAVE_ROOT, exist_ok=True)

    print("=" * 55)
    print("    MAKERWORLD SCRAPER V2 — URL FILE MODE")
    print("=" * 55)

    # ── Ask for txt file ──────────────────────────────────────────
    txt_file = input("\nPaste path to your URLs txt file: ").strip().strip('"')
    urls = load_urls_from_file(txt_file)

    if not urls:
        print("❌ No valid MakerWorld URLs found in file.")
        return

    # ── Check already completed ───────────────────────────────────
    completed = load_completed_urls()
    remaining = [u for u in urls if u not in completed]
    skipped = len(urls) - len(remaining)

    print(f"\n✅ Total URLs in file : {len(urls)}")
    if skipped > 0:
        print(f"⏭️  Already done       : {skipped} (skipping)")
    print(f"📋 To process         : {len(remaining)}")

    if not remaining:
        print("\n✅ All URLs already completed!")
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
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = context.new_page()

        if stealth_sync:
            stealth_sync(page)

        # ── Login pause ───────────────────────────────────────────
        print("\n--- LOGIN REQUIRED ---")
        page.goto("https://makerworld.com/en")
        print("1. Log into your MakerWorld account in the browser.")
        print("2. Once logged in, press ENTER here.")
        input("Press ENTER to begin...")

        try:
            page.get_by_role("button", name=re.compile("Accept", re.I)).click(timeout=3000)
        except:
            pass

        # ── Process each URL ──────────────────────────────────────
        success = 0
        failed = 0

        for idx, url in enumerate(remaining, 1):
            print(f"\n[{idx}/{len(remaining)}] {url}")
            try:
                page.goto(url, wait_until="domcontentloaded")
                time.sleep(5)

                # Get title
                title_raw = ""
                try:
                    title_raw = page.locator("h1").first.inner_text()
                except:
                    title_raw = url.split("/")[-1]

                title = sanitize(title_raw)

                # Skip if folder already has files
                product_folder = os.path.join(SAVE_ROOT, title)
                if os.path.exists(product_folder) and len(os.listdir(product_folder)) > 0:
                    print(f"   [SKIP] Folder already exists with files: {title}")
                    mark_completed(url)
                    skipped += 1
                    continue

                os.makedirs(product_folder, exist_ok=True)
                print(f"   Title: {title}")

                cookies = get_browser_cookies(page)

                # Scrape images
                total_imgs = scrape_images(page, product_folder, cookies)
                print(f"   Total images: {total_imgs}")

                # Download files
                download_model_files(page, product_folder)

                # Close popups
                try:
                    close_btn = page.locator(
                        'button[aria-label="Close"], [class*="close-btn"], [class*="modal"] button'
                    ).first
                    if close_btn.is_visible(timeout=2000):
                        close_btn.click()
                except:
                    pass

                mark_completed(url)
                success += 1
                print(f"   ✅ Done ({success} completed, {failed} failed)")

            except Exception as e:
                print(f"   ❌ Error: {e}")
                log_failed(url, str(e))
                failed += 1

            time.sleep(3)

        browser.close()

    print(f"\n{'='*55}")
    print(f"  FINISHED!")
    print(f"  ✅ Success : {success}")
    print(f"  ❌ Failed  : {failed}")
    if failed > 0:
        print(f"  📄 Failed URLs saved to: {LOG_FILE}")
    print(f"  📁 Files saved to: {SAVE_ROOT}")
    print(f"{'='*55}")


if __name__ == "__main__":
    run_bot()