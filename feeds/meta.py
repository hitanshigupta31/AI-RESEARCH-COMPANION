from playwright.sync_api import sync_playwright
from feeds.arxiv_base import safe_filename
import requests
from bs4 import BeautifulSoup
import re, os

COMPANY      = "Meta"
DOWNLOAD_DIR = "downloads/meta"
RESEARCH_URL = "https://ai.meta.com/blog/"

def get_papers(max_results=10):
    # try requests first (faster)
    try:
        headers  = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        response = requests.get(RESEARCH_URL, headers=headers, timeout=15)
        response.raise_for_status()

        soup   = BeautifulSoup(response.text, "html.parser")
        papers = []
        seen   = set()

        for link in soup.find_all("a", href=True):
            href      = link["href"]
            link_text = link.get_text(strip=True)

            if not link_text or len(link_text) < 10:
                continue
            if href in seen:
                continue
            if href.rstrip("/") in ["/blog", "https://ai.meta.com/blog"]:
                continue
            if "/blog/" not in href:
                continue

            seen.add(href)
            url = href if href.startswith("http") else f"https://ai.meta.com{href}"

            date   = ""
            parent = link.find_parent()
            for _ in range(8):
                if parent is None:
                    break
                parent_text = parent.get_text(" ", strip=True)
                date_match  = re.search(
                    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{1,2},?\s+\d{4}",
                    parent_text
                )
                if date_match:
                    date = date_match.group()
                    break
                parent = parent.find_parent()

            title = re.sub(r'\s+', ' ', link_text).strip()

            papers.append({
                "company": COMPANY,
                "title":   title,
                "date":    date,
                "url":     url,
                "source":  RESEARCH_URL
            })

            if len(papers) >= max_results:
                break

        if papers:
            return papers

    except Exception as e:
        print(f"⚠️  requests failed ({e}), trying browser...")

    # fallback: Playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page    = browser.new_page()
        print("🌐 Loading Meta AI blog (browser)...")
        page.goto(RESEARCH_URL)
        page.wait_for_load_state("domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        raw = page.eval_on_selector_all(
            "a[href*='/blog/']",
            """els => els.map(el => {
                let node = el;
                let parentText = '';
                for (let i = 0; i < 8; i++) {
                    node = node.parentElement;
                    if (!node) break;
                    parentText = node.innerText.trim();
                    if (/Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec/.test(parentText)) break;
                }
                return {
                    href:       el.getAttribute('href'),
                    linkText:   el.innerText.trim(),
                    parentText: parentText
                };
            })"""
        )
        browser.close()

    seen   = set()
    papers = []

    for item in raw:
        href      = item["href"] or ""
        link_text = item["linkText"].strip()

        if not link_text or len(link_text) < 10:
            continue
        if href in seen:
            continue
        if href.rstrip("/") in ["/blog", "https://ai.meta.com/blog"]:
            continue

        seen.add(href)
        url = href if href.startswith("http") else f"https://ai.meta.com{href}"

        date = ""
        date_match = re.search(
            r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{1,2},?\s+\d{4}",
            item["parentText"]
        )
        if date_match:
            date = date_match.group()

        title = re.sub(r'\s+', ' ', link_text).strip()

        papers.append({
            "company": COMPANY,
            "title":   title,
            "date":    date,
            "url":     url,
            "source":  RESEARCH_URL
        })

        if len(papers) >= max_results:
            break

    return papers

def show_papers(max_results=10):
    print("🌐 Loading Meta AI blog...")
    papers = get_papers(max_results)

    if not papers:
        print("❌ Could not fetch Meta papers")
        return []

    print(f"\n{'='*60}")
    print(f"  📚 Meta AI — Latest Research & News")
    print(f"  🔗 {RESEARCH_URL}")
    print(f"{'='*60}")

    for i, p in enumerate(papers, 1):
        print(f"\n[{i}] {p['title']}")
        if p['date']:
            print(f"    📅 {p['date']}")
        else:
            print(f"    📅 Date not found")
        print(f"    🔗 {p['url']}")

    return papers

def download(paper, save_dir=DOWNLOAD_DIR):
    os.makedirs(save_dir, exist_ok=True)

    if not paper.get("url"):
        print("❌ No URL available")
        return None

    try:
        headers  = {"User-Agent": "Mozilla/5.0"}
        response = requests.get(paper["url"], headers=headers, timeout=15)
        soup     = BeautifulSoup(response.text, "html.parser")
        text     = soup.get_text(separator="\n", strip=True)
    except Exception as e:
        print(f"❌ Failed to download: {e}")
        return None

    filename  = safe_filename(paper["title"]) + ".txt"
    save_path = os.path.join(save_dir, filename)

    with open(save_path, "w", encoding="utf-8") as f:
        f.write(f"Title:   {paper['title']}\n")
        f.write(f"Date:    {paper['date']}\n")
        f.write(f"Source:  {paper['url']}\n\n")
        f.write(text)

    print(f"✅ Saved: {save_path}")
    return save_path