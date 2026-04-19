import feeds.anthropic as anthropic
import feeds.meta as meta
import feeds.huggingface as huggingface
from core.vector_store import index_paper, is_indexed, list_indexed_papers
from core.vector_store import ask_about_paper, get_full_context
from core.LLM import (ask_model, generate_summary, ask_with_history,
                      clear_history, get_history_summary, current_paper_id)

FEEDS = {
    "1": ("Anthropic",                anthropic),
    "2": ("Meta",                     meta),
    "3": ("HuggingFace Daily Papers", huggingface)
}

def print_summary(paper_id, paper_title):
    print(f"\n⏳ Generating summary...")
    context = get_full_context(paper_id, max_chunks=4)

    if not context:
        print("⚠️  No content found to summarize")
        return

    summary = generate_summary(context)

    print(f"""
📋 PAPER SUMMARY
{'━'*50}
📄 {paper_title}
{'━'*50}
{summary}
{'━'*50}
💬 Now ask me anything about this paper!
    (go to Option 3 from main menu)
""")

def main():
    print("=" * 50)
    print("    AI RESEARCH COMPANION")
    print("=" * 50)

    while True:
        print("\nOptions:")
        print("  1. Browse latest papers by company")
        print("  2. Upload + index your own PDF")
        print("  3. Ask question about a paper")
        print("  4. List all indexed papers")
        print("  5. Exit")

        choice = input("\nChoose (1-5): ").strip()

        # ── BROWSE FEED ─────────────────────────────────────
        if choice == "1":
            print("\nCompanies:")
            for k, (name, _) in FEEDS.items():
                print(f"  {k}. {name}")

            c = input("Choose company (1-3): ").strip()
            if c not in FEEDS:
                print("❌ Invalid choice")
                continue

            name, feed = FEEDS[c]
            papers = feed.show_papers(max_results=5)

            if not papers:
                continue

            dl = input("\nDownload + index a paper? Enter number or N: ").strip()

            if dl.isdigit():
                idx = int(dl) - 1
                if 0 <= idx < len(papers):
                    paper = papers[idx]
                    path  = feed.download(paper)

                    if path:
                        paper_id = paper.get("arxiv_id") or \
                                   paper["title"][:40]\
                                   .lower()\
                                   .replace(" ", "_")\
                                   .replace("/", "_")\
                                   .strip("_")

                        if not is_indexed(paper_id):
                            print(f"📥 Indexing into ChromaDB...")
                            index_paper(path, paper_id, name)
                            print_summary(paper_id, paper["title"])
                        else:
                            print(f"⚡ Already indexed!")
                            want_summary = input("Generate summary? (y/n): ").strip().lower()
                            if want_summary == "y":
                                print_summary(paper_id, paper["title"])
                    else:
                        print("❌ Download failed, cannot index.")
                else:
                    print("❌ Invalid number")

        # ── UPLOAD OWN PDF ───────────────────────────────────
        elif choice == "2":
            pdf_path = input("Enter PDF path: ").strip().strip('"').strip("'")
            paper_id = input("Give it a name/ID: ").strip()
            company  = input("Company (press Enter to skip): ").strip() or "unknown"

            if not is_indexed(paper_id):
                print(f"📥 Indexing...")
                index_paper(pdf_path, paper_id, company)
                print(f"✅ '{paper_id}' indexed!")
                print_summary(paper_id, paper_id)
            else:
                print(f"⚡ '{paper_id}' already indexed!")
                want_summary = input("Generate summary? (y/n): ").strip().lower()
                if want_summary == "y":
                    print_summary(paper_id, paper_id)

        # ── ASK QUESTION ─────────────────────────────────────
        elif choice == "3":
            indexed = list_indexed_papers()
            if not indexed:
                print("⚠️  No papers indexed yet! Download one first.")
                continue

            print("\n📚 Indexed papers:")
            paper_list = list(indexed.items())
            for i, (pid, company) in enumerate(paper_list, 1):
                print(f"  {i}. [{company}] {pid}")

            sel = input("\nEnter number or paper ID: ").strip()

            if sel.isdigit():
                idx = int(sel) - 1
                if 0 <= idx < len(paper_list):
                    new_paper_id = paper_list[idx][0]
                else:
                    print("❌ Invalid number")
                    continue
            else:
                new_paper_id = sel

            # import current_paper_id fresh to get latest value
            import core.LLM as llm_module
            if llm_module.current_paper_id != new_paper_id:
                clear_history()
                print(f"🔄 Switched to new paper — history cleared")
            else:
                print(f"📜 Continuing previous conversation...")

            paper_id = new_paper_id

            print(f"\n💬 Chatting about: {paper_id}")
            print("   Commands:")
            print("   'summary'  → regenerate paper summary")
            print("   'history'  → see what we discussed so far")
            print("   'clear'    → clear conversation history")
            print("   'back'     → return to main menu\n")

            # ── INNER CHAT LOOP ──────────────────────────────
            while True:
                question = input("Your question: ").strip()

                if not question:
                    continue

                if question.lower() == "back":
                    break

                if question.lower() == "summary":
                    print_summary(paper_id, paper_id)
                    continue

                if question.lower() == "history":
                    print(get_history_summary())
                    continue

                if question.lower() == "clear":
                    clear_history()
                    continue

                print("\n⏳ Thinking...")
                context = ask_about_paper(question, paper_id)
                answer  = ask_with_history(question, context, paper_id)

                print(f"\n💡 Answer:\n{answer}\n")
                print("-" * 50)

        # ── LIST PAPERS ──────────────────────────────────────
        elif choice == "4":
            indexed = list_indexed_papers()
            if not indexed:
                print("📭 No papers indexed yet.")
            else:
                print(f"\n📚 Indexed Papers ({len(indexed)} total):")
                for pid, company in indexed.items():
                    print(f"  [{company}] {pid}")

        # ── EXIT ─────────────────────────────────────────────
        elif choice == "5":
            print("Goodbye!")
            break

        else:
            print("❌ Invalid choice, enter 1-5")

if __name__ == "__main__":
    main()