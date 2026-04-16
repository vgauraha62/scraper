import requests
from bs4 import BeautifulSoup
import os
from datetime import datetime
from urllib.parse import urljoin, urlparse
import re

# 1. The URL you want to scrape
#url = "https://www.pwc.com/us/en/services/consulting/business-transformation/data-analytics/erp-data-modernization.html"
#url = "https://icar-crida.res.in/CP-2012/"
url = "https://www.pib.gov.in/indexd.aspx?reg=3&lang=1"


# 2. Set headers to mimic Brave browser
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# 3. Define output directory with timestamp
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
BASE_OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs_scraper")
OUTPUT_DIR = os.path.join(BASE_OUTPUT_DIR, f"scrape_{timestamp}")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
CONTENT_DIR = os.path.join(OUTPUT_DIR, "content")

os.makedirs(IMAGES_DIR, exist_ok=True)
os.makedirs(CONTENT_DIR, exist_ok=True)

# Counters for serial naming
serial_counter = 0
image_counter = 0

def get_serial():
    """Get next serial number"""
    global serial_counter
    serial_counter += 1
    return serial_counter

def get_image_serial():
    """Get next image serial number"""
    global image_counter
    image_counter += 1
    return image_counter

def sanitize_filename(name, max_length=80):
    """Create a safe filename from text"""
    # Remove special chars and limit length
    name = re.sub(r'[^\w\s-]', '', name)
    name = re.sub(r'\s+', '_', name)
    return name.strip('_')[:max_length]

def download_image(img_url, serial, context_name=""):
    """Download an image and save it with a meaningful name"""
    try:
        # Make relative URL absolute
        full_url = urljoin(url, img_url)
        
        # Get image extension
        parsed = urlparse(full_url)
        ext = os.path.splitext(parsed.path)[1]
        if not ext or ext.lower() not in ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.ico']:
            ext = '.jpg'  # Default
        
        # Create filename with serial and context
        context_part = f"_{context_name}" if context_name else ""
        filename = f"img_{serial:03d}{context_part}{ext}"
        filepath = os.path.join(IMAGES_DIR, filename)
        
        # Download
        img_response = requests.get(full_url, headers=headers, timeout=10)
        img_response.raise_for_status()
        
        with open(filepath, 'wb') as f:
            f.write(img_response.content)
        
        return f"images/{filename}"
    except Exception as e:
        print(f"  ⚠ Failed to download image: {img_url} - {e}")
        return img_url  # Return original URL if download fails

def extract_text_block(element):
    """Extract clean text from an element"""
    return element.get_text(strip=True)

try:
    # 4. Send the HTTP Request
    print(f"Fetching {url}...")
    response = requests.get(url, headers=headers)
    response.raise_for_status()

    # 5. Parse the HTML Content
    soup = BeautifulSoup(response.text, "html.parser")

    # --- SCRAPING LOGIC START ---

    # Extract the page title
    page_title = soup.title.string if soup.title else "Untitled"
    print(f"Page Title: {page_title}")
    print("=" * 80)

    # Create output folder with safe name
    safe_folder = sanitize_filename(page_title, max_length=60)
    final_output_dir = os.path.join(OUTPUT_DIR, safe_folder)
    os.makedirs(final_output_dir, exist_ok=True)

    # Create master markdown file
    master_md_file = os.path.join(final_output_dir, "000_full_page.md")
    markdown_lines = []

    markdown_lines.append(f"# {page_title}\n")
    markdown_lines.append(f"**Source URL:** {url}\n")
    markdown_lines.append(f"**Scraped on:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    markdown_lines.append("---\n\n")

    # Get the main content area (try common containers)
    main_content = None
    for selector in ['main', 'article', '[role="main"]', '.main-content', '#main-content', '.content']:
        main_content = soup.select_one(selector)
        if main_content:
            print(f"\n📦 Found main content container: {selector}")
            break
    
    if not main_content:
        main_content = soup.body
        print("\n⚠ Using entire body as content container")

    # Extract ALL elements in order
    print("\n🔍 Extracting all content serially...\n")

    # Walk through all elements
    all_elements = main_content.find_all(True)  # True matches all tags
    
    current_heading = "Introduction"
    text_blocks_saved = 0
    images_saved = 0

    # Track what we've already processed to avoid duplicates
    processed = set()

    # Better approach: iterate through direct children and their content
    def process_element(element, parent_context="", depth=0):
        """Recursively process elements and save them"""
        global serial_counter
        
        results = []
        
        if not element or not hasattr(element, 'name') or not element.name:
            return results
        
        # Skip script/style/nav elements
        if element.name in ['script', 'style', 'nav', 'footer', 'header']:
            return results
        
        elem_id = id(element)
        if elem_id in processed:
            return results
        processed.add(elem_id)

        context_name = ""
        
        # Check if it's a heading
        if element.name in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
            text = element.get_text(strip=True)
            if text:
                level = int(element.name[1])
                context_name = sanitize_filename(text, max_length=40)
                heading_serial = get_serial()
                
                # Save as individual file
                heading_file = os.path.join(final_output_dir, f"{heading_serial:03d}_heading_{context_name}.md")
                with open(heading_file, 'w', encoding='utf-8') as f:
                    f.write(f"{'#' * level} {text}\n")
                
                markdown_lines.append(f"{'#' * level} {text}\n\n")
                results.append(('heading', heading_serial, text, context_name))
                print(f"  ✓ H{level}: {text}")
        
        # Check for images
        elif element.name == 'img':
            img_src = element.get('src') or element.get('data-src') or element.get('data-lazy-src')
            if img_src:
                img_serial = get_image_serial()
                alt_text = element.get('alt', '')
                context_name = sanitize_filename(alt_text or f"image_{img_serial}", max_length=30)
                
                local_path = download_image(img_src, img_serial, context_name)
                
                # Save image reference
                img_file = os.path.join(final_output_dir, f"{img_serial:03d}_image_{context_name}.md")
                with open(img_file, 'w', encoding='utf-8') as f:
                    f.write(f"![{alt_text}]({local_path})\n")
                    if element.get('title'):
                        f.write(f"\n**Title:** {element['title']}\n")
                
                markdown_lines.append(f"![{alt_text}]({local_path})\n\n")
                results.append(('image', img_serial, local_path, context_name))
                print(f"  🖼 Image: {alt_text or img_src}")
        
        # Check for text content blocks
        elif element.name in ['p', 'li', 'td', 'th', 'blockquote', 'span', 'div']:
            text = element.get_text(strip=True)
            
            # Only save if there's meaningful content
            if text and len(text) > 20:
                # Skip if this is just navigation or menu
                lower_text = text.lower()
                if any(skip in lower_text for skip in ['skip to', 'menu', 'cookie', 'privacy policy', 'all rights reserved']):
                    return results

                serial = get_serial()
                context_name = sanitize_filename(text[:50], max_length=40)
                elem_type = element.name
                
                # Save text block
                text_file = os.path.join(final_output_dir, f"{serial:03d}_{elem_type}_{context_name}.md")
                with open(text_file, 'w', encoding='utf-8') as f:
                    f.write(text)
                    f.write("\n")
                
                markdown_lines.append(f"{text}\n\n")
                results.append(('text', serial, text[:50], context_name))
                
                if elem_type in ['p', 'blockquote']:
                    print(f"  📝 {elem_type.upper()}: {text[:60]}...")

        # Check for links (important ones only)
        elif element.name == 'a':
            href = element.get('href', '')
            text = element.get_text(strip=True)
            
            if text and len(text) > 5 and href:
                serial = get_serial()
                context_name = sanitize_filename(text, max_length=40)
                
                # Make relative URLs absolute
                full_href = urljoin(url, href)
                
                # Save link reference
                link_file = os.path.join(final_output_dir, f"{serial:03d}_link_{context_name}.md")
                with open(link_file, 'w', encoding='utf-8') as f:
                    f.write(f"[{text}]({full_href})\n")
                
                markdown_lines.append(f"- [{text}]({full_href})\n")
        
        # Check for lists
        elif element.name in ['ul', 'ol']:
            items = element.find_all('li')
            if items:
                serial = get_serial()
                list_type = element.name
                context_name = f"{list_type}_list_{serial:03d}"
                
                list_text = element.get_text(strip=True)
                if len(list_text) > 20:
                    list_file = os.path.join(final_output_dir, f"{serial:03d}_{context_name}.md")
                    with open(list_file, 'w', encoding='utf-8') as f:
                        f.write(list_text)
                    
                    markdown_lines.append(f"\n{list_text}\n\n")
                    print(f"  📋 {list_type.upper()} with {len(items)} items")

        # Process children (but avoid going too deep into navigation)
        if depth < 5:  # Limit depth to avoid noise
            for child in element.children:
                if hasattr(child, 'name'):
                    results.extend(process_element(child, parent_context=context_name, depth=depth+1))
        
        return results

    # Start processing
    all_results = process_element(main_content)

    # Also extract ALL images that might be lazy-loaded or in background
    print("\n🖼 Searching for additional images...\n")
    all_imgs = main_content.find_all(['img', 'picture', 'figure'])
    for img_elem in all_imgs:
        if id(img_elem) in processed:
            continue
        
        if img_elem.name in ['picture', 'figure']:
            # Find img inside
            nested_img = img_elem.find('img')
            if nested_img:
                img_elem = nested_img
            else:
                continue
        
        img_src = img_elem.get('src') or img_elem.get('data-src') or img_elem.get('data-lazy-src')
        if img_src:
            img_serial = get_image_serial()
            alt_text = img_elem.get('alt', '')
            context_name = sanitize_filename(alt_text or f"additional_{img_serial}", max_length=30)
            
            local_path = download_image(img_src, img_serial, context_name)
            
            img_file = os.path.join(final_output_dir, f"{img_serial:03d}_image_{context_name}.md")
            with open(img_file, 'w', encoding='utf-8') as f:
                f.write(f"![{alt_text}]({local_path})\n")
            
            markdown_lines.append(f"![{alt_text}]({local_path})\n\n")
            print(f"  🖼 Additional image: {alt_text or img_src}")

    # Save master markdown file
    with open(master_md_file, 'w', encoding='utf-8') as f:
        f.writelines(markdown_lines)

    # Print summary
    print("\n" + "=" * 80)
    print(f"✅ Scraping complete!")
    print(f"📁 Output directory: {final_output_dir}")
    print(f"📄 Master file: {master_md_file}")
    print(f"📊 Stats:")
    print(f"   - Text blocks saved: {sum(1 for r in all_results if r[0] == 'text')}")
    print(f"   - Images saved: {image_counter}")
    print(f"   - Headings extracted: {sum(1 for r in all_results if r[0] == 'heading')}")
    print(f"   - Total files: {len(os.listdir(final_output_dir))}")

    # --- SCRAPING LOGIC END ---

except requests.exceptions.RequestException as e:
    print(f"Error fetching the URL: {e}")
except Exception as e:
    import traceback
    print(f"An error occurred: {e}")
    traceback.print_exc()
