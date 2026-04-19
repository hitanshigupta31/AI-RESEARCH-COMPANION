import chromadb
from sentence_transformers import SentenceTransformer
from core.pdf_handler import extract_text, smart_chunk

# single ChromaDB instance shared across ALL company feeds
chroma_client = chromadb.PersistentClient(path="./chroma_db")
collection = chroma_client.get_or_create_collection("research_papers")
embedder = SentenceTransformer("all-MiniLM-L6-v2")

def index_paper(pdf_path, paper_id, company="unknown"):
    text = extract_text(pdf_path)
    chunks = smart_chunk(text)
    embeddings = embedder.encode(chunks).tolist()
    
    collection.add(
        documents=chunks,
        embeddings=embeddings,
        ids=[f"{paper_id}_chunk_{i}" for i in range(len(chunks))],
        metadatas=[{
            "paper": paper_id,
            "company": company,   # ← tag which company
            "chunk": i
        } for i in range(len(chunks))]
    )
    print(f"✅ Indexed {len(chunks)} chunks from '{paper_id}' [{company}]")

def is_indexed(paper_id):
    existing = collection.get(where={"paper": paper_id})
    return len(existing["documents"]) > 0

def ask_about_paper(question, paper_id, embedder=embedder):
    query_embedding = embedder.encode([question]).tolist()
    results = collection.query(
        query_embeddings=query_embedding,
        n_results=3,
        where={"paper": paper_id}
    )
    context = "\n\n".join(results["documents"][0])
    return context  # returns context, llm.py handles the answer

def list_indexed_papers():
    all_docs = collection.get()
    if not all_docs["metadatas"]:
        return []
    seen = {}
    for m in all_docs["metadatas"]:
        paper_id = m["paper"]
        if paper_id not in seen:
            seen[paper_id] = m["company"]
    return seen  # returns {paper_id: company}

def get_full_context(paper_id, max_chunks=10):
    """Get more chunks for summarization (not just 3)"""
    all_docs = collection.get(where={"paper": paper_id})
    if not all_docs["documents"]:
        return ""
    # take first max_chunks chunks for summary
    chunks = all_docs["documents"][:max_chunks]
    return "\n\n".join(chunks)