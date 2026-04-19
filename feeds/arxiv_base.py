# shared ArXiv logic — all company feeds import from here
import arxiv
import urllib.request
import os,re

def safe_filename(title, max_length=50):
    """Convert any title to a safe Windows filename"""
    safe = title[:max_length]
    safe = re.sub(r'[\\/*?:"<>|,\n\r\t]', '', safe)
    safe = safe.replace(" ", "_")
    safe = re.sub(r'_+', '_', safe)  # remove double underscores
    safe = safe.strip("_").strip()
    return safe or "untitled"

def fetch_arxiv_papers(query, max_results=5):
    search = arxiv.Search(
        query=query,
        max_results=max_results,
        sort_by=arxiv.SortCriterion.SubmittedDate
    )
    
    papers = []
    for result in search.results():
        papers.append({
            "title": result.title,
            "authors": [a.name for a in result.authors],
            "summary": result.summary,
            "pdf_url": result.pdf_url,
            "published": str(result.published)[:10],  # just date
            "arxiv_id": result.entry_id.split("/")[-1]
        })
    return papers

def download_paper(pdf_url, save_path):
    if os.path.exists(save_path):
        print(f"⚡ Already downloaded: {save_path}")
        return save_path
    
    print(f"⬇️  Downloading: {pdf_url}")
    urllib.request.urlretrieve(pdf_url, save_path)
    print(f"✅ Saved to: {save_path}")
    return save_path

def display_papers(papers, company):
    if not papers:
        print(f"❌ No papers found for {company}")
        return
    
    print(f"\n{'='*60}")
    print(f"  📚 {company} — Latest Papers")
    print(f"{'='*60}")
    
    for i, p in enumerate(papers, 1):
        print(f"\n[{i}] {p['title']}")
        print(f"    👤 {', '.join(p['authors'][:2])}")
        print(f"    📅 {p['published']}")
        print(f"    🔗 {p['pdf_url']}")
        print(f"    📝 {p['summary'][:200]}...")