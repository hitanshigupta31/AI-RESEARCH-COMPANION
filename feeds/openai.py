# feeds/openai.py
import requests
from bs4 import BeautifulSoup
import re, os

COMPANY      = "OpenAI"
DOWNLOAD_DIR = "downloads/openai"
RESEARCH_URL = "https://openai.com/news/research/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

DATE_PATTERN = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{1,2},?\s+\d{4}"
)

def get_papers(max_results=10):
    try:
        response = requests.get(RESEARCH_URL, headers=HEADERS, timeout=15)
        response.raise_for_status()
    except Exception as e:
        print(f"❌ Failed to fetch OpenAI page: {e}")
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
        if not any(x in href for x in ["/research/", "/blog/", "/index/"]):
            continue

        seen.add(href)
        url = href if href.startswith("http") else f"https://openai.com{href}"

        # look for date in surrounding text
        date     = ""
        parent   = link.find_parent()
        for _ in range(6):
            if parent is None:
                break
            parent_text = parent.get_text(" ", strip=True)
            match = DATE_PATTERN.search(parent_text)
            if match:
                date = match.group()
                break
            parent = parent.find_parent()

        papers.append({
            "company": COMPANY,
            "title":   link_text,
            "date":    date,
            "url":     url,
            "source":  RESEARCH_URL
        })

        if len(papers) >= max_results:
            break

    return papers

def show_papers(max_results=10):
    print("🌐 Loading OpenAI research page...")
    papers = get_papers(max_results)

    if not papers:
        print("❌ Could not fetch OpenAI papers")
        return []

    print(f"\n{'='*60}")
    print(f"  📚 OpenAI — Latest Research")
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
        response = requests.get(paper["url"], headers=HEADERS, timeout=15)
        soup     = BeautifulSoup(response.text, "html.parser")
        text     = soup.get_text(separator="\n", strip=True)
    except Exception as e:
        print(f"❌ Failed to download: {e}")
        return None

    safe = paper["title"][:50].replace(" ", "_").replace("/", "_")
    path = os.path.join(save_dir, f"{safe}.txt")

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"Title:   {paper['title']}\n")
        f.write(f"Date:    {paper['date']}\n")
        f.write(f"Source:  {paper['url']}\n\n")
        f.write(text)

    print(f"✅ Saved: {path}")
    return path