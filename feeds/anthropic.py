from playwright.sync_api import sync_playwright
from feeds.arxiv_base import safe_filename
import re, os
from datetime import datetime

COMPANY      = "Anthropic"
DOWNLOAD_DIR = "downloads/anthropic"
RESEARCH_URL = "https://www.anthropic.com/research"

DATE_PATTERN = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},\s+\d{4}"
)
CATEGORIES = [
    "Interpretability", "Alignment", "Societal Impacts",
    "Economic Research", "Policy", "Science", "Frontier Red Team"
]

def parse_date(p):
    try:
        return datetime.strptime(p["date"], "%b %d, %Y") if p["date"] else datetime.min
    except:
        return datetime.min

def get_papers(max_results=10):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page    = browser.new_page()
        print("🌐 Loading Anthropic research page...")
        page.goto(RESEARCH_URL)
        page.wait_for_load_state("domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)

        raw = page.eval_on_selector_all(
            "a[href^='/research/']",
            """els => els.map(el => {
                // try heading first, then first line only
                let heading = el.querySelector('h1,h2,h3,h4,h5');
                let title = heading
                    ? heading.innerText.trim()
                    : el.innerText.trim().split('\\n')[0].trim();

                // walk up DOM to find container with date
                let node = el;
                let parentText = '';
                for (let i = 0; i < 10; i++) {
                    node = node.parentElement;
                    if (!node) break;
                    parentText = node.innerText.trim();
                    if (/Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec/.test(parentText)) break;
                }
                return {
                    href:       el.getAttribute('href'),
                    title:      title,
                    parentText: parentText
                };
            })"""
        )
        browser.close()

    seen   = set()
    papers = []

    for item in raw:
        href   = item["href"] or ""
        title  = item["title"].strip()
        parent = item["parentText"].strip()

        # skip invalid links
        if not title or len(title) < 10:
            continue
        if title in CATEGORIES:
            continue
        if DATE_PATTERN.match(title):
            continue
        if not href.startswith("/research/") or href == "/research/":
            continue
        if href in seen:
            continue

        seen.add(href)
        url = f"https://www.anthropic.com{href}"

        # parse date + category from parent container
        date     = ""
        category = ""
        lines    = [l.strip() for l in parent.splitlines() if l.strip()]

        for line in lines:
            if DATE_PATTERN.match(line) and not date:
                date = line
            if line in CATEGORIES and not category:
                category = line

        # clean title of any extra whitespace
        title = re.sub(r'\s+', ' ', title).strip()

        papers.append({
            "company":  COMPANY,
            "title":    title,
            "date":     date,
            "category": category,
            "url":      url,
            "source":   RESEARCH_URL
        })

        # collect 3x more than needed so sort works correctly
        if len(papers) >= max_results * 3:
            break

    # sort by date descending FIRST, then trim
    papers.sort(key=parse_date, reverse=True)
    return papers[:max_results]

def show_papers(max_results=10):
    papers = get_papers(max_results)
    if not papers:
        print("❌ Could not fetch Anthropic papers")
        return []

    print(f"\n{'='*60}")
    print(f"  📚 Anthropic — Latest Research")
    print(f"  🔗 {RESEARCH_URL}")
    print(f"{'='*60}")

    for i, p in enumerate(papers, 1):
        print(f"\n[{i}] {p['title']}")
        print(f"    📅 {p['date']}  |  🏷️  {p['category']}")
        print(f"    🔗 {p['url']}")

    return papers

def download(paper, save_dir=DOWNLOAD_DIR):
    os.makedirs(save_dir, exist_ok=True)

    if not paper.get("url"):
        print("❌ No URL available")
        return None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page    = browser.new_page()
        page.goto(paper["url"])
        page.wait_for_load_state("domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        text = page.inner_text("body")
        browser.close()

    filename  = safe_filename(paper["title"]) + ".txt"
    save_path = os.path.join(save_dir, filename)

    with open(save_path, "w", encoding="utf-8") as f:
        f.write(f"Title:    {paper['title']}\n")
        f.write(f"Date:     {paper['date']}\n")
        f.write(f"Category: {paper['category']}\n")
        f.write(f"Source:   {paper['url']}\n\n")
        f.write(text)

    print(f"✅ Saved: {save_path}")
    return save_path