# feeds/openai.py
# Renamed purpose: fetches from HuggingFace daily papers
# (OpenAI blocks all scrapers, HF papers covers everything)

import requests
from bs4 import BeautifulSoup
import re, os
from feeds.arxiv_base import fetch_arxiv_papers, download_paper, display_papers, safe_filename



COMPANY      = "HuggingFace Daily"
DOWNLOAD_DIR = "downloads/hf_daily"
RESEARCH_URL = "https://huggingface.co/papers"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
}

def get_papers(max_results=10):
    try:
        response = requests.get(RESEARCH_URL, headers=HEADERS, timeout=15)
        response.raise_for_status()
    except Exception as e:
        print(f"❌ Failed to fetch HuggingFace papers: {e}")
        return []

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

        # HF paper links look like /papers/2604.xxxxx
        if not re.match(r"^/papers/\d{4}\.\d+", href):
            continue

        seen.add(href)
        url = f"https://huggingface.co{href}"

        # get arxiv PDF url from the paper ID
        arxiv_id  = href.replace("/papers/", "")
        pdf_url   = f"https://arxiv.org/pdf/{arxiv_id}"

        # find upvotes + date from parent
        upvotes = ""
        date    = ""
        parent  = link.find_parent()
        for _ in range(8):
            if parent is None:
                break
            parent_text = parent.get_text(" ", strip=True)

            # look for date
            date_match = re.search(
                r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{1,2},?\s+\d{4}",
                parent_text
            )
            if date_match and not date:
                date = date_match.group()

            # look for upvote count
            upvote_match = re.search(r"(\d+)\s*upvote", parent_text, re.IGNORECASE)
            if upvote_match and not upvotes:
                upvotes = upvote_match.group(1)

            parent = parent.find_parent()

        papers.append({
            "company":  COMPANY,
            "title":    link_text,
            "date":     date,
            "upvotes":  upvotes,
            "url":      url,
            "pdf_url":  pdf_url,
            "arxiv_id": arxiv_id,
            "source":   RESEARCH_URL
        })

        if len(papers) >= max_results:
            break

    return papers

def show_papers(max_results=10):
    print("🌐 Loading HuggingFace Daily Papers...")
    papers = get_papers(max_results)

    if not papers:
        print("❌ Could not fetch papers")
        return []

    print(f"\n{'='*60}")
    print(f"  📚 HuggingFace Daily Papers")
    print(f"  🔗 {RESEARCH_URL}")
    print(f"{'='*60}")

    for i, p in enumerate(papers, 1):
        print(f"\n[{i}] {p['title']}")
        if p['date']:
            print(f"    📅 {p['date']}")
        if p['upvotes']:
            print(f"    👍 {p['upvotes']} upvotes")
        print(f"    🔗 {p['url']}")
        print(f"    📄 PDF: {p['pdf_url']}")

    return papers

def download(paper, save_dir=DOWNLOAD_DIR):
    import urllib.request
    os.makedirs(save_dir, exist_ok=True)

    if not paper.get("pdf_url"):
        print("❌ No PDF URL available")
        return None

    filename = safe_filename(paper["title"]) + ".pdf"
    pdf_path = os.path.join(save_dir, filename)

    if os.path.exists(pdf_path):
        print(f"⚡ Already downloaded: {pdf_path}")
        return pdf_path

    try:
        print(f"⬇️  Downloading PDF...")
        urllib.request.urlretrieve(paper["pdf_url"], pdf_path)
        print(f"✅ Saved: {pdf_path}")
        return pdf_path
    except Exception as e:
        print(f"❌ Download failed: {e}")
        return None