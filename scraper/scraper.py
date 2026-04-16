import requests
from bs4 import BeautifulSoup
import os
from datetime import datetime
from urllib.parse import urljoin, urlparse
import re
from dotenv import load_dotenv

load_dotenv()

PROXY_ENABLED = os.getenv("PROXY_ENABLED", "false").lower() == "true"
PROXY_LIST = os.getenv("PROXY_LIST", "")
PROXY_ROTATION = os.getenv("PROXY_ROTATION", "random")
SSL_VERIFY = os.getenv("SSL_VERIFY", "true").lower() == "true"


def get_proxies():
    """Parse proxy list from .env and return list of SOCKS5 proxy URLs"""
    if not PROXY_LIST:
        return []

    proxies = []
    for entry in PROXY_LIST.split(";"):
        entry = entry.strip()
        if not entry:
            continue

        parts = entry.split(":")
        if len(parts) >= 4:
            host = parts[0]
            port = parts[1]
            user = parts[2]
            passwd = parts[3]
            proxy_url = f"socks5h://{user}:{passwd}@{host}:{port}"
            proxies.append(proxy_url)
        elif len(parts) == 2:
            host, port = parts
            proxy_url = f"socks5h://{host}:{port}"
            proxies.append(proxy_url)

    return proxies


PROXY_POOL = get_proxies() if PROXY_ENABLED else []


def get_session(proxy_url=None, verify_ssl=True):
    """Create a requests session with optional proxy"""
    session = requests.Session()
    if proxy_url:
        session.proxies = {
            "http": proxy_url,
            "https": proxy_url,
        }
    session.verify = verify_ssl
    return session


import random as random_module

PROXY_INDEX = 0


def rotate_proxy():
    """Rotate to next proxy based on rotation strategy"""
    global PROXY_INDEX
    if not PROXY_POOL:
        return None
    if PROXY_ROTATION == "round_robin":
        proxy = PROXY_POOL[PROXY_INDEX % len(PROXY_POOL)]
        PROXY_INDEX += 1
    else:
        proxy = random_module.choice(PROXY_POOL)
    return proxy


# =============================================================================
# CONFIGURATION: Add your URLs here
# =============================================================================
URLS = [
    "https://www.pib.gov.in/indexd.aspx?reg=3&lang=1",
    # Add more URLs here:
    # "https://example.com/page1",
    # "https://example.com/page2",
]

# Set headers to mimic Brave browser
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# Define base output directory
BASE_OUTPUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs_scraper"
)


def sanitize_filename(name, max_length=80):
    """Create a safe filename from text"""
    name = re.sub(r"[^\w\s-]", "", name)
    name = re.sub(r"\s+", "_", name)
    return name.strip("_")[:max_length]


def scrape_page(url):
    """Scrape a single URL and return results"""

    # Counters for serial naming (reset per page)
    serial_counter = 0
    image_counter = 0

    def get_serial():
        nonlocal serial_counter
        serial_counter += 1
        return serial_counter

    def get_image_serial():
        nonlocal image_counter
        image_counter += 1
        return image_counter

    def download_image(img_url, serial, context_name="", output_images_dir=""):
        """Download an image and save it with a meaningful name"""
        try:
            full_url = urljoin(url, img_url)
            parsed = urlparse(full_url)
            ext = os.path.splitext(parsed.path)[1]
            if not ext or ext.lower() not in [
                ".jpg",
                ".jpeg",
                ".png",
                ".gif",
                ".webp",
                ".svg",
                ".ico",
            ]:
                ext = ".jpg"

            context_part = f"_{context_name}" if context_name else ""
            filename = f"img_{serial:03d}{context_part}{ext}"
            filepath = os.path.join(output_images_dir, filename)

            img_response = session.get(full_url, headers=headers, timeout=10)
            img_response.raise_for_status()

            with open(filepath, "wb") as f:
                f.write(img_response.content)

            return f"images/{filename}"
        except Exception as e:
            print(f"  ⚠ Failed to download image: {img_url} - {e}")
            return img_url

    try:
        proxy_url = rotate_proxy() if PROXY_ENABLED else None
        if proxy_url:
            print(f"🔹 Using proxy: {proxy_url}")

        print(f"\n{'=' * 80}")
        print(f"🌐 Fetching: {url}")
        print(f"{'=' * 80}")

        session = get_session(proxy_url, verify_ssl=SSL_VERIFY)
        response = session.get(url, headers=headers, timeout=30)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        page_title = soup.title.string if soup.title else "Untitled"
        print(f"📄 Page Title: {page_title}")

        # Create timestamped output folder for this scrape session
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_dir = os.path.join(BASE_OUTPUT_DIR, f"scrape_{timestamp}")
        safe_folder = sanitize_filename(page_title, max_length=60)
        final_output_dir = os.path.join(session_dir, safe_folder)
        images_dir = os.path.join(final_output_dir, "images")

        os.makedirs(images_dir, exist_ok=True)

        master_md_file = os.path.join(final_output_dir, "000_full_page.md")
        markdown_lines = []

        markdown_lines.append(f"# {page_title}\n")
        markdown_lines.append(f"**Source URL:** {url}\n")
        markdown_lines.append(
            f"**Scraped on:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        )
        markdown_lines.append("---\n\n")

        # Find main content area
        main_content = None
        for selector in [
            "main",
            "article",
            '[role="main"]',
            ".main-content",
            "#main-content",
            ".content",
        ]:
            main_content = soup.select_one(selector)
            if main_content:
                print(f"📦 Found main content container: {selector}")
                break

        if not main_content:
            main_content = soup.body
            print("⚠ Using entire body as content container")

        print("\n🔍 Extracting all content serially...\n")

        processed = set()

        def process_element(element, parent_context="", depth=0):
            nonlocal serial_counter, image_counter

            results = []

            if not element or not hasattr(element, "name") or not element.name:
                return results

            # Skip non-content elements
            if element.name in [
                "script",
                "style",
                "nav",
                "footer",
                "header",
                "noscript",
                "iframe",
            ]:
                return results

            elem_id = id(element)
            if elem_id in processed:
                return results
            processed.add(elem_id)

            context_name = ""

            # HEADINGS
            if element.name in ["h1", "h2", "h3", "h4", "h5", "h6"]:
                text = element.get_text(strip=True)
                if text:
                    level = int(element.name[1])
                    context_name = sanitize_filename(text, max_length=40)
                    heading_serial = get_serial()

                    heading_file = os.path.join(
                        final_output_dir,
                        f"{heading_serial:03d}_heading_{context_name}.md",
                    )
                    with open(heading_file, "w", encoding="utf-8") as f:
                        f.write(f"{'#' * level} {text}\n")

                    markdown_lines.append(f"{'#' * level} {text}\n\n")
                    results.append(("heading", heading_serial, text, context_name))
                    print(f"  ✓ H{level}: {text}")

            # IMAGES
            elif element.name == "img":
                img_src = (
                    element.get("src")
                    or element.get("data-src")
                    or element.get("data-lazy-src")
                )
                if img_src:
                    img_serial = get_image_serial()
                    alt_text = element.get("alt", "")
                    context_name = sanitize_filename(
                        alt_text or f"image_{img_serial}", max_length=30
                    )

                    local_path = download_image(
                        img_src, img_serial, context_name, images_dir
                    )

                    img_file = os.path.join(
                        final_output_dir, f"{img_serial:03d}_image_{context_name}.md"
                    )
                    with open(img_file, "w", encoding="utf-8") as f:
                        f.write(f"![{alt_text}]({local_path})\n")
                        if element.get("title"):
                            f.write(f"\n**Title:** {element['title']}\n")

                    markdown_lines.append(f"![{alt_text}]({local_path})\n\n")
                    results.append(("image", img_serial, local_path, context_name))
                    print(f"  🖼 Image: {alt_text or img_src}")

            # TEXT BLOCKS
            elif element.name in ["p", "li", "td", "th", "blockquote"]:
                text = element.get_text(strip=True)

                if text and len(text) > 20:
                    # Filter out navigation/noise
                    lower_text = text.lower()
                    noise_patterns = [
                        "skip to",
                        "main menu",
                        "cookie policy",
                        "privacy policy",
                        "all rights reserved",
                        "javascript",
                        "your browser does not support",
                    ]
                    if any(pattern in lower_text for pattern in noise_patterns):
                        return results

                    serial = get_serial()
                    context_name = sanitize_filename(text[:50], max_length=40)
                    elem_type = element.name

                    text_file = os.path.join(
                        final_output_dir, f"{serial:03d}_{elem_type}_{context_name}.md"
                    )
                    with open(text_file, "w", encoding="utf-8") as f:
                        f.write(text + "\n")

                    markdown_lines.append(f"{text}\n\n")
                    results.append(("text", serial, text[:50], context_name))

                    if elem_type in ["p", "blockquote"]:
                        print(f"  📝 {elem_type.upper()}: {text[:60]}...")

            # DIVs with substantial content
            elif element.name == "div":
                text = element.get_text(strip=True)
                if text and len(text) > 50:
                    # Check if it has child headings to avoid duplicating
                    has_heading_child = element.find(
                        ["h1", "h2", "h3", "h4", "h5", "h6"]
                    )
                    if not has_heading_child:
                        lower_text = text.lower()
                        noise_patterns = [
                            "skip to",
                            "main menu",
                            "cookie policy",
                            "privacy policy",
                            "all rights reserved",
                        ]
                        if not any(pattern in lower_text for pattern in noise_patterns):
                            serial = get_serial()
                            context_name = sanitize_filename(text[:50], max_length=40)

                            text_file = os.path.join(
                                final_output_dir, f"{serial:03d}_div_{context_name}.md"
                            )
                            with open(text_file, "w", encoding="utf-8") as f:
                                f.write(text + "\n")

                            markdown_lines.append(f"{text}\n\n")
                            results.append(("text", serial, text[:50], context_name))

            # LINKS (meaningful ones)
            elif element.name == "a":
                href = element.get("href", "")
                text = element.get_text(strip=True)

                if text and len(text) > 5 and href:
                    serial = get_serial()
                    context_name = sanitize_filename(text, max_length=40)
                    full_href = urljoin(url, href)

                    link_file = os.path.join(
                        final_output_dir, f"{serial:03d}_link_{context_name}.md"
                    )
                    with open(link_file, "w", encoding="utf-8") as f:
                        f.write(f"[{text}]({full_href})\n")

                    markdown_lines.append(f"- [{text}]({full_href})\n")

            # LISTS
            elif element.name in ["ul", "ol"]:
                items = element.find_all("li")
                if items:
                    serial = get_serial()
                    list_type = element.name
                    context_name = f"{list_type}_list_{serial:03d}"

                    list_text = element.get_text(strip=True)
                    if len(list_text) > 20:
                        list_file = os.path.join(
                            final_output_dir, f"{serial:03d}_{context_name}.md"
                        )
                        with open(list_file, "w", encoding="utf-8") as f:
                            f.write(list_text)

                        markdown_lines.append(f"\n{list_text}\n\n")
                        print(f"  📋 {list_type.upper()} with {len(items)} items")

            # TABLES
            elif element.name == "table":
                rows = element.find_all("tr")
                if rows:
                    serial = get_serial()
                    context_name = f"table_{serial:03d}"

                    table_text = element.get_text(strip=True)
                    if len(table_text) > 50:
                        table_file = os.path.join(
                            final_output_dir, f"{serial:03d}_{context_name}.md"
                        )
                        with open(table_file, "w", encoding="utf-8") as f:
                            f.write(table_text)

                        markdown_lines.append(f"\n{table_text}\n\n")
                        print(f"  📊 TABLE with {len(rows)} rows")

            # Process children (limit depth to avoid noise)
            if depth < 6:
                for child in element.children:
                    if hasattr(child, "name"):
                        results.extend(
                            process_element(
                                child, parent_context=context_name, depth=depth + 1
                            )
                        )

            return results

        # Process the page
        all_results = process_element(main_content)

        # Extract additional images from picture/figure tags
        print("\n🖼 Searching for additional images...\n")
        all_imgs = main_content.find_all(["img", "picture", "figure"])
        for img_elem in all_imgs:
            if id(img_elem) in processed:
                continue

            if img_elem.name in ["picture", "figure"]:
                nested_img = img_elem.find("img")
                if nested_img:
                    img_elem = nested_img
                else:
                    continue

            img_src = (
                img_elem.get("src")
                or img_elem.get("data-src")
                or img_elem.get("data-lazy-src")
            )
            if img_src:
                img_serial = get_image_serial()
                alt_text = img_elem.get("alt", "")
                context_name = sanitize_filename(
                    alt_text or f"additional_{img_serial}", max_length=30
                )

                local_path = download_image(
                    img_src, img_serial, context_name, images_dir
                )

                img_file = os.path.join(
                    final_output_dir, f"{img_serial:03d}_image_{context_name}.md"
                )
                with open(img_file, "w", encoding="utf-8") as f:
                    f.write(f"![{alt_text}]({local_path})\n")

                markdown_lines.append(f"![{alt_text}]({local_path})\n\n")
                print(f"  🖼 Additional image: {alt_text or img_src}")

        # Save master markdown file
        with open(master_md_file, "w", encoding="utf-8") as f:
            f.writelines(markdown_lines)

        # Print summary
        print(f"\n{'=' * 80}")
        print(f"✅ Successfully scraped: {url}")
        print(f"📁 Output directory: {final_output_dir}")
        print(f"📄 Master file: {master_md_file}")
        print(f"📊 Stats:")
        print(f"   - Headings: {sum(1 for r in all_results if r[0] == 'heading')}")
        print(f"   - Text blocks: {sum(1 for r in all_results if r[0] == 'text')}")
        print(f"   - Images: {image_counter}")
        print(f"   - Total files: {len(os.listdir(final_output_dir))}")
        print(f"{'=' * 80}\n")

        return True

    except requests.exceptions.RequestException as e:
        print(f"❌ Error fetching {url}: {e}")
        return False
    except Exception as e:
        import traceback

        print(f"❌ An error occurred while scraping {url}: {e}")
        traceback.print_exc()
        return False


# =============================================================================
# MAIN EXECUTION: Scrape all URLs
# =============================================================================
if __name__ == "__main__":
    print(f"🚀 Starting scraper for {len(URLS)} URL(s)")

    success_count = 0
    failed_count = 0

    for i, url in enumerate(URLS, 1):
        print(f"\n📌 Processing URL {i}/{len(URLS)}")
        success = scrape_page(url)

        if success:
            success_count += 1
        else:
            failed_count += 1

        # Add a small delay between requests to be respectful
        if i < len(URLS):
            import time

            print("⏳ Waiting 2 seconds before next URL...")
            time.sleep(2)

    print(f"\n{'=' * 80}")
    print(f"🎉 Scraping session complete!")
    print(f"✅ Successful: {success_count}")
    print(f"❌ Failed: {failed_count}")
    print(f"📁 All outputs saved to: {BASE_OUTPUT_DIR}")
    print(f"{'=' * 80}")
