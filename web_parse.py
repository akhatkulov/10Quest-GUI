#!/usr/bin/env python3
import argparse
import sys
import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


def fetch_url(url: str, timeout: int = 20) -> requests.Response:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return resp


def extract_text(element) -> str:
    # Remove script/style/noscript
    for tag in element(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = element.get_text(" ", strip=True)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_html(url: str, html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    # Basic metadata
    title = (soup.title.string.strip() if soup.title and soup.title.string else "")
    description = ""
    og_title = None
    og_description = None
    og_image = None

    for tag in soup.find_all("meta"):
        name = (tag.get("name") or tag.get("property") or "").lower()
        content = tag.get("content")
        if not content:
            continue
        if name == "description":
            description = content.strip()
        elif name == "og:title":
            og_title = content.strip()
        elif name == "og:description":
            og_description = content.strip()
        elif name == "og:image":
            og_image = urljoin(url, content.strip())

    # Headings
    headings = {}
    for level in range(1, 7):
        tag = f"h{level}"
        headings[tag] = [extract_text(h) for h in soup.find_all(tag)]

    # Links
    links = []
    for a in soup.find_all("a", href=True):
        href = a.get("href").strip()
        resolved = urljoin(url, href)
        text = extract_text(a)
        links.append({
            "href": href,
            "url": resolved,
            "text": text,
        })

    # Main content: heuristic - look for the longest <article> or <main> or largest <div> by text length
    candidate_selectors = ["article", "main"]
    candidates = [
        (sel, el, len(extract_text(el)))
        for sel in candidate_selectors
        for el in soup.select(sel)
    ]
    if not candidates:
        # fallback: top-level divs
        candidates = [("div", el, len(extract_text(el))) for el in soup.find_all("div")]

    main_text = ""
    if candidates:
        _, best_el, _ = max(candidates, key=lambda t: t[2])
        main_text = extract_text(best_el)
    else:
        main_text = extract_text(soup.body or soup)

    return {
        "title": og_title or title,
        "description": og_description or description,
        "og_image": og_image,
        "headings": headings,
        "links": links,
        "text": main_text,
    }


def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Simple web page parser")
    parser.add_argument("url", help="Page URL to fetch and parse")
    parser.add_argument("--timeout", type=int, default=20, help="Request timeout seconds")
    parser.add_argument("--show-links", action="store_true", help="Print links after content")
    args = parser.parse_args(argv)

    if not is_valid_url(args.url):
        print("Error: provide a valid http(s) URL", file=sys.stderr)
        return 2

    try:
        resp = fetch_url(args.url, timeout=args.timeout)
    except requests.HTTPError as e:
        print(f"HTTP error: {e}", file=sys.stderr)
        return 1
    except requests.RequestException as e:
        print(f"Request failed: {e}", file=sys.stderr)
        return 1

    parsed = parse_html(args.url, resp.text)

    print(f"Title: {parsed['title']}")
    if parsed["description"]:
        print(f"Description: {parsed['description']}")
    if parsed["og_image"]:
        print(f"OG Image: {parsed['og_image']}")

    # Headings summary
    for level in range(1, 7):
        key = f"h{level}"
        values = parsed["headings"].get(key) or []
        if values:
            print(f"{key.upper()} ({len(values)}): {values[:5]}")

    print()
    # Print truncated main text
    text = parsed["text"]
    if text:
        snippet = text if len(text) <= 1200 else text[:1200] + "..."
        print(snippet)

    if args.show_links:
        print("\nLinks:")
        for i, link in enumerate(parsed["links"], start=1):
            print(f"{i:03d}. {link['text'][:80]} -> {link['url']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
