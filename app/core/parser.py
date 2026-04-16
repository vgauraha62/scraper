from bs4 import BeautifulSoup
from typing import Dict, Any, List
import re
from urllib.parse import urljoin


def parse_html(html_content: str, url: str, extract_all: bool = False) -> Dict[str, Any]:
    """Extract meaningful data from raw HTML.
    
    Args:
        html_content: Raw HTML string
        url: Source URL
        extract_all: If True, extract all content like the v1 scraper
    """
    soup = BeautifulSoup(html_content, "html.parser")

    # Basic extraction
    data = {
        "url": url,
        "title": soup.title.string.strip() if soup.title else "No Title",
        "links_count": len(soup.find_all("a")),
        "images_count": len(soup.find_all("img")),
        "status": "parsed"
    }

    # Meta description
    meta_desc = soup.find("meta", attrs={"name": "description"})
    if meta_desc and meta_desc.get("content"):
        data["description"] = meta_desc.get("content")

    # If extract_all is True, do comprehensive extraction like v1
    if extract_all:
        data["headings"] = _extract_headings(soup)
        data["paragraphs"] = _extract_paragraphs(soup)
        data["links"] = _extract_links(soup, url)
        data["images"] = _extract_images(soup, url)

    return data


def _extract_headings(soup) -> List[Dict[str, str]]:
    """Extract all headings with their level."""
    headings = []
    for tag in ["h1", "h2", "h3", "h4", "h5", "h6"]:
        for h in soup.find_all(tag):
            text = h.get_text(strip=True)
            if text:
                headings.append({"level": tag, "text": text})
    return headings


def _extract_paragraphs(soup) -> List[str]:
    """Extract non-empty paragraphs."""
    paragraphs = []
    for p in soup.find_all(["p", "blockquote"]):
        text = p.get_text(strip=True)
        if text and len(text) > 20:
            paragraphs.append(text)
    return paragraphs


def _extract_links(soup, base_url: str) -> List[Dict[str, str]]:
    """Extract all links with absolute URLs."""
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        if text:
            full_url = urljoin(base_url, href)
            links.append({"text": text, "url": full_url})
    return links


def _extract_images(soup, base_url: str) -> List[Dict[str, str]]:
    """Extract all image URLs with alt text."""
    images = []
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if src:
            full_url = urljoin(base_url, src)
            images.append({
                "url": full_url,
                "alt": img.get("alt", "")
            })
    return images
