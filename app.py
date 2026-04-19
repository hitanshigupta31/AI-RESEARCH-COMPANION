import gradio as gr
import re
import os
import feeds.anthropic as anthropic
import feeds.meta as meta
import feeds.huggingface as huggingface
from core.vector_store import (index_paper, is_indexed,
                                list_indexed_papers,
                                ask_about_paper, get_full_context)
from core.LLM import (ask_with_history, clear_history,
                      get_history_summary, generate_summary,
                      ask_model)
import core.LLM as llm_module

# ── feed map ─────────────────────────────────────────────────
FEEDS = {
    "Anthropic":                anthropic,
    "Meta":                     meta,
    "HuggingFace Daily Papers": huggingface
}

fetched_papers = []

# ────────────────────────────────────────────────────────────
# HELPER
# ────────────────────────────────────────────────────────────

def find_source_url(pid):
    download_dirs = [
        "downloads/anthropic",
        "downloads/meta",
        "downloads/huggingface",
        "downloads/hf_daily",
    ]
    for folder in download_dirs:
        if not os.path.exists(folder):
            continue
        for fname in os.listdir(folder):
            full_path = os.path.join(folder, fname)
            if not os.path.isfile(full_path):
                continue
            pid_words   = [w for w in re.split(r'[_:\s,]+', pid.lower()) if len(w) > 3]
            fname_clean = re.sub(r'[_\-\s]+', '', fname.lower())
            matches     = sum(1 for w in pid_words if w in fname_clean)
            if matches >= 2:
                try:
                    with open(full_path, "r", encoding="utf-8") as f:
                        for line in f.readlines()[:8]:
                            if line.startswith("Source:"):
                                return line.replace("Source:", "").strip()
                except:
                    pass
    return ""

# ────────────────────────────────────────────────────────────
# TAB 1 — BROWSE
# ────────────────────────────────────────────────────────────

def browse_papers(company):
    global fetched_papers
    if not company:
        return "Please select a company.", gr.update(choices=[])

    feed   = FEEDS[company]
    papers = feed.show_papers(max_results=8)
    fetched_papers = papers

    if not papers:
        return "❌ Could not fetch papers.", gr.update(choices=[])

    display = f"### 📚 {company} — Latest Research\n\n"
    choices = []
    for i, p in enumerate(papers):
        display += f"**[{i+1}] {p['title']}**\n"
        if p.get("date"):
            display += f"📅 {p['date']}"
        if p.get("category"):
            display += f"  |  🏷️ {p['category']}"
        display += f"\n🔗 {p.get('url','')}\n\n"
        choices.append(f"[{i+1}] {p['title'][:60]}")

    return display, gr.update(choices=choices, value=None)


def download_and_index(paper_choice, company):
    global fetched_papers
    if not paper_choice or not fetched_papers:
        return "⚠️ Please browse papers first and select one."

    try:
        idx = int(paper_choice.split("]")[0].replace("[", "")) - 1
    except:
        return "❌ Invalid selection."

    if idx < 0 or idx >= len(fetched_papers):
        return "❌ Invalid paper index."

    paper = fetched_papers[idx]
    feed  = FEEDS[company]
    path  = feed.download(paper)

    if not path:
        return "❌ Download failed."

    paper_id = paper.get("arxiv_id") or \
               paper["title"][:40].lower()\
               .replace(" ", "_").replace("/", "_").strip("_")

    if is_indexed(paper_id):
        status = "⚡ Already indexed"
    else:
        index_paper(path, paper_id, company)
        status = "✅ Successfully downloaded and indexed"

    result  = f"## {status}\n\n"
    result += f"📄 **{paper['title']}**\n\n"
    result += f"- 🏢 Company: `{company}`\n"
    result += f"- 🔑 Paper ID: `{paper_id}`\n\n"
    result += f"> 💬 Go to **Chat with Papers** tab to ask questions!\n\n"
    result += f"---\n\n## 📋 Auto-Generated Summary\n\n"

    context = get_full_context(paper_id, max_chunks=4)
    if context:
        result += generate_summary(context)
    else:
        result += "⚠️ Could not generate summary — content may be limited."

    return result

# ────────────────────────────────────────────────────────────
# TAB 2 — CHAT
# ────────────────────────────────────────────────────────────

def get_indexed_choices():
    indexed = list_indexed_papers()
    if not indexed:
        return []
    return [f"[{company}] {pid}" for pid, company in indexed.items()]


def start_chat(paper_choice):
    if not paper_choice:
        return [], "⚠️ Please select a paper first."
    paper_id = paper_choice.split("] ", 1)[-1].strip()
    if llm_module.current_paper_id != paper_id:
        clear_history()
        msg = f"🔄 Switched to **{paper_id}** — history cleared. Ask anything!"
    else:
        msg = f"📜 Continuing conversation about **{paper_id}**"
    return [], msg


def chat(message, history, paper_choice):
    if not paper_choice:
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": "⚠️ Please select a paper from the dropdown first."})
        return history, ""

    if not message.strip():
        return history, ""

    paper_id = paper_choice.split("] ", 1)[-1].strip()

    # User asks for history
    if message.lower() == "history":
        response = get_history_summary()
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": response})
        return history, ""

    # User clears history
    if message.lower() == "clear":
        clear_history()
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": "🔄 Conversation history cleared!"})
        return history, ""

    # User asks for summary
    if message.lower() == "summary":
        context = get_full_context(paper_id, max_chunks=4)
        history.append({"role": "user", "content": message})
        if context:
            summary = generate_summary(context)
            history.append({"role": "assistant", "content": f"📋 **Summary:**\n\n{summary}"})
        else:
            history.append({"role": "assistant", "content": "⚠️ No content found for this paper."})
        return history, ""

    # Normal question (RAG Pipeline)
    context  = ask_about_paper(message, paper_id)
    response = ask_with_history(message, context, paper_id)
    
    # Append the user's question and the LLM's answer as dictionaries
    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": response})
    
    return history, ""
# ────────────────────────────────────────────────────────────
# TAB 3 — UPLOAD PDF
# ────────────────────────────────────────────────────────────

def upload_and_index(file, paper_id, company):
    if file is None:
        return "⚠️ Please upload a PDF file."
    if not paper_id.strip():
        return "⚠️ Please enter a Paper ID / Name."

    company  = company.strip() or "unknown"
    pdf_path = file.name
    filename = os.path.basename(pdf_path)

    if is_indexed(paper_id):
        result = f"⚡ **Already indexed:** `{paper_id}`\n\n"
    else:
        index_paper(pdf_path, paper_id, company)
        # ── save a metadata txt so library can find it ──────
        meta_dir  = f"downloads/{company.lower()}"
        os.makedirs(meta_dir, exist_ok=True)
        meta_path = os.path.join(meta_dir, f"{paper_id[:50]}.txt")
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write(f"Title:   {paper_id}\n")
            f.write(f"Source:  Local upload — {filename}\n")
            f.write(f"Company: {company}\n\n")
            f.write(f"[Content indexed from: {pdf_path}]\n")
        result = f"✅ **Successfully indexed:** `{paper_id}`\n\n"

    result += f"- 🏢 Company: `{company}`\n"
    result += f"- 🔑 Paper ID: `{paper_id}`\n"
    result += f"- 📁 File: `{filename}`\n\n"
    result += f"> 💬 Go to **Chat with Papers** tab to start asking questions!\n\n"
    result += f"---\n\n## 📋 Auto-Generated Summary\n\n"

    context = get_full_context(paper_id, max_chunks=4)
    if context:
        result += generate_summary(context)
    else:
        result += "⚠️ Could not generate summary."

    return result

# ────────────────────────────────────────────────────────────
# TAB 4 — LIBRARY
# ────────────────────────────────────────────────────────────

def show_library():
    indexed = list_indexed_papers()
    if not indexed:
        return "📭 No papers indexed yet. Browse and download papers first!"

    display = f"## 📚 Your Research Library ({len(indexed)} papers)\n\n"

    for i, (pid, company) in enumerate(indexed.items(), 1):
        title = re.sub(r'[_:,]+', ' ', pid).title().strip()
        display += f"### {i}. {title}\n"
        display += f"- 🏢 **Company:** {company}\n"
        display += f"- 🔑 **Paper ID:** `{pid}`\n"

        clean_pid = pid.strip()

        # ArXiv papers — direct PDF link
        if re.match(r"^\d{4}\.\d+", clean_pid):
            arxiv_url = f"https://arxiv.org/pdf/{pid}"
            display  += f"- 📄 **PDF:** [{arxiv_url}]({arxiv_url})\n"
        else:
            source_url = find_source_url(pid)
            if source_url and source_url.startswith("http"):
                # web source
                display += f"- 🔗 **Source:** [{source_url}]({source_url})\n"
            elif source_url and "Local upload" in source_url:
                # local uploaded file
                display += f"- 📁 **{source_url}**\n"
            else:
                display += f"- 🔗 **Source:** Not available\n"

        display += "\n---\n"

    return display

# ────────────────────────────────────────────────────────────
# CSS
# ────────────────────────────────────────────────────────────

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

* { font-family: 'Inter', sans-serif !important; box-sizing: border-box; }
code, pre { font-family: 'JetBrains Mono', monospace !important; }

body, .gradio-container, .main {
    background: #000000 !important;
    min-height: 100vh;
}
.gradio-container { max-width: 1300px !important; padding: 24px !important; }

.header-card {
    background: linear-gradient(135deg, #0a0a0a 0%, #111111 100%);
    border: 1px solid #222222;
    border-radius: 20px;
    padding: 40px 32px;
    margin-bottom: 28px;
    text-align: center;
    position: relative;
    overflow: hidden;
}
.header-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 1px;
    background: linear-gradient(90deg, transparent, #3b82f6, #60a5fa, transparent);
}

.tab-nav {
    background: #0a0a0a !important;
    border: 1px solid #1e1e1e !important;
    border-radius: 14px !important;
    padding: 5px !important;
    gap: 3px !important;
}
.tab-nav button {
    border-radius: 10px !important;
    padding: 9px 18px !important;
    font-weight: 500 !important;
    font-size: 13px !important;
    color: #555555 !important;
    background: transparent !important;
    border: none !important;
    transition: all 0.25s ease !important;
    letter-spacing: 0.2px !important;
}
.tab-nav button.selected {
    background: #111827 !important;
    color: #60a5fa !important;
    border: 1px solid #1d4ed8 !important;
    box-shadow: 0 0 20px rgba(59,130,246,0.15) !important;
}
.tab-nav button:hover:not(.selected) {
    background: #111111 !important;
    color: #888888 !important;
}

.gr-group, .gr-box, .contain, .panel, .block, .form {
    background: #0a0a0a !important;
    border: 1px solid #1a1a1a !important;
    border-radius: 14px !important;
}

input[type=text], textarea, .gr-input {
    background: #0f0f0f !important;
    border: 1px solid #222222 !important;
    border-radius: 10px !important;
    color: #e0e0e0 !important;
    font-size: 14px !important;
    transition: all 0.2s ease !important;
    caret-color: #3b82f6 !important;
}
input:focus, textarea:focus {
    border-color: #2563eb !important;
    box-shadow: 0 0 0 2px rgba(37,99,235,0.2) !important;
    outline: none !important;
}

.gr-dropdown select, select {
    background: #0f0f0f !important;
    border: 1px solid #222222 !important;
    border-radius: 10px !important;
    color: #e0e0e0 !important;
}

.gr-button {
    border-radius: 10px !important;
    font-weight: 500 !important;
    font-size: 13px !important;
    padding: 9px 18px !important;
    transition: all 0.2s ease !important;
    letter-spacing: 0.2px !important;
    border: none !important;
}
.gr-button-primary {
    background: #1d4ed8 !important;
    color: #ffffff !important;
    border: 1px solid #2563eb !important;
    box-shadow: 0 0 20px rgba(29,78,216,0.3) !important;
}
.gr-button-primary:hover {
    background: #2563eb !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 25px rgba(37,99,235,0.4) !important;
}
.gr-button-secondary {
    background: #111111 !important;
    color: #666666 !important;
    border: 1px solid #222222 !important;
}
.gr-button-secondary:hover {
    background: #1a1a1a !important;
    color: #888888 !important;
    border-color: #333333 !important;
}

.chatbot {
    background: #050505 !important;
    border: 1px solid #1a1a1a !important;
    border-radius: 14px !important;
}
.chatbot .message.user {
    background: #1d4ed8 !important;
    color: #ffffff !important;
    border-radius: 16px 16px 4px 16px !important;
    padding: 12px 16px !important;
    max-width: 78% !important;
    margin-left: auto !important;
    font-size: 14px !important;
    box-shadow: 0 2px 12px rgba(29,78,216,0.3) !important;
}
.chatbot .message.bot {
    background: #0f0f0f !important;
    border: 1px solid #1e1e1e !important;
    color: #d1d5db !important;
    border-radius: 16px 16px 16px 4px !important;
    padding: 12px 16px !important;
    max-width: 85% !important;
    font-size: 14px !important;
    line-height: 1.6 !important;
}

.gr-markdown, .prose, .gr-markdown p {
    color: #9ca3af !important;
    line-height: 1.7 !important;
    font-size: 14px !important;
}
.gr-markdown h1, .gr-markdown h2, .gr-markdown h3 {
    color: #e0e0e0 !important;
    font-weight: 600 !important;
    margin-top: 16px !important;
}
.gr-markdown h1 { font-size: 1.4em !important; }
.gr-markdown h2 { font-size: 1.2em !important; }
.gr-markdown h3 { font-size: 1.05em !important; }
.gr-markdown a {
    color: #3b82f6 !important;
    text-decoration: none !important;
}
.gr-markdown a:hover {
    color: #60a5fa !important;
    text-decoration: underline !important;
}
.gr-markdown code {
    background: #111111 !important;
    color: #60a5fa !important;
    padding: 2px 7px !important;
    border-radius: 5px !important;
    font-size: 13px !important;
    border: 1px solid #1e1e1e !important;
}
.gr-markdown strong { color: #e0e0e0 !important; }
.gr-markdown hr {
    border: none !important;
    border-top: 1px solid #1a1a1a !important;
    margin: 16px 0 !important;
}
.gr-markdown blockquote {
    border-left: 3px solid #2563eb !important;
    padding-left: 12px !important;
    color: #6b7280 !important;
    margin: 8px 0 !important;
}

label, .gr-label, .label-wrap span {
    color: #4b5563 !important;
    font-size: 12px !important;
    font-weight: 500 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.5px !important;
}

.gr-file, .file-preview {
    background: #080808 !important;
    border: 1.5px dashed #1d4ed8 !important;
    border-radius: 12px !important;
    transition: all 0.2s ease !important;
}
.gr-file:hover { border-color: #3b82f6 !important; }

::-webkit-scrollbar { width: 4px; height: 4px; }
::-webkit-scrollbar-track { background: #050505; }
::-webkit-scrollbar-thumb { background: #1e1e1e; border-radius: 2px; }
::-webkit-scrollbar-thumb:hover { background: #2a2a2a; }

.eta-bar { background: #1d4ed8 !important; }
footer { display: none !important; }
"""

# ────────────────────────────────────────────────────────────
# BUILD UI
# ────────────────────────────────────────────────────────────

with gr.Blocks(
    title="AI Research Companion",
    theme=gr.themes.Base(
        primary_hue="blue",
        neutral_hue="slate",
    ),
    css=CSS
) as app:

    # ── HEADER ───────────────────────────────────────────────
    gr.Markdown("""
<div class="header-card">
<h1 style="font-size:2em; font-weight:700; color:#ffffff; margin:0 0 6px 0; letter-spacing:-0.5px;">
🔬 AI Research Companion
</h1>
<p style="color:#374151; font-size:0.95em; margin:0; font-weight:400; letter-spacing:0.5px;">
EXPLORE &nbsp;·&nbsp; UNDERSTAND &nbsp;·&nbsp; INTERACT
</p>
</div>
    """)

    with gr.Tabs():

        # ── TAB 1: BROWSE ────────────────────────────────────
        with gr.Tab("📰 Browse Papers"):
            gr.Markdown("#### Browse latest research from top AI companies")

            with gr.Row():
                company_dd = gr.Dropdown(
                    choices=list(FEEDS.keys()),
                    label="Company",
                    value="HuggingFace Daily Papers",
                    scale=2
                )
                browse_btn = gr.Button(
                    "🔍 Fetch Papers",
                    variant="primary",
                    scale=1
                )

            paper_display = gr.Markdown(
                value="*Select a company and click Fetch Papers*"
            )

            gr.Markdown("---")
            gr.Markdown("#### Download & Index a Paper")

            with gr.Row():
                paper_select = gr.Dropdown(
                    choices=[],
                    label="Select Paper",
                    scale=3
                )
                download_btn = gr.Button(
                    "⬇️ Download + Index",
                    variant="primary",
                    scale=1
                )

            summary_output = gr.Markdown(value="")

            browse_btn.click(
                browse_papers,
                inputs=[company_dd],
                outputs=[paper_display, paper_select]
            )
            download_btn.click(
                lambda: "⏳ **Downloading and indexing paper...**\n\nThis may take 1-2 minutes. Please wait.",
                outputs=[summary_output]
            ).then(
                download_and_index,
                inputs=[paper_select, company_dd],
                outputs=[summary_output]
            )
        # ── TAB 2: CHAT ──────────────────────────────────────
        with gr.Tab("💬 Chat with Papers"):
            gr.Markdown("#### Ask anything about your indexed papers")

            with gr.Row():
                paper_dd    = gr.Dropdown(
                    choices=get_indexed_choices(),
                    label="Select Paper",
                    scale=3
                )
                refresh_btn = gr.Button("🔄 Refresh", scale=1)
                start_btn   = gr.Button(
                    "▶️ Start Chat",
                    variant="primary",
                    scale=1
                )

            chat_status = gr.Markdown(
                "*Select a paper and click Start Chat*"
            )

            chatbot = gr.Chatbot(
                label="Conversation",
                height=450,
                
            )

            with gr.Row():
                msg_input = gr.Textbox(
                    placeholder="Ask a question... (or type 'summary', 'history', 'clear')",
                    label="Your Question",
                    scale=4,
                    lines=2
                )
                send_btn = gr.Button(
                    "Send 📤",
                    variant="primary",
                    scale=1
                )

            clear_btn = gr.Button("🗑️ Clear Chat", variant="secondary")

            gr.Markdown(
                "**Commands:** `summary` → paper summary &nbsp;|&nbsp; "
                "`history` → conversation history &nbsp;|&nbsp; "
                "`clear` → clear history"
            )

            refresh_btn.click(
                lambda: gr.update(choices=get_indexed_choices()),
                outputs=[paper_dd]
            )
            start_btn.click(
                start_chat,
                inputs=[paper_dd],
                outputs=[chatbot, chat_status]
            )
            send_btn.click(
                chat,
                inputs=[msg_input, chatbot, paper_dd],
                outputs=[chatbot, msg_input]
            )
            msg_input.submit(
                chat,
                inputs=[msg_input, chatbot, paper_dd],
                outputs=[chatbot, msg_input]
            )
            clear_btn.click(
                lambda: ([], ""),
                outputs=[chatbot, msg_input]
            )

        # ── TAB 3: UPLOAD ────────────────────────────────────
        with gr.Tab("📤 Upload PDF"):
            gr.Markdown("#### Upload your own research paper PDF")

            with gr.Row():
                pdf_upload = gr.File(
                    label="Upload PDF",
                    file_types=[".pdf"],
                    scale=2
                )
                with gr.Column(scale=2):
                    pid_input  = gr.Textbox(
                        label="Paper ID / Name",
                        placeholder="e.g. attention_is_all_you_need"
                    )
                    comp_input = gr.Textbox(
                        label="Company / Source (optional)",
                        placeholder="e.g. Google, OpenAI"
                    )
                    upload_btn = gr.Button(
                        "📥 Index Paper",
                        variant="primary"
                    )

            upload_output = gr.Markdown(
                value="*Upload a PDF, fill in the details, then click Index Paper*"
            )

            upload_btn.click(
                lambda: "⏳ **Indexing paper and generating summary...**\n\nThis may take 1-2 minutes. Please wait.",
                outputs=[upload_output]
            ).then(
                upload_and_index,
                inputs=[pdf_upload, pid_input, comp_input],
                outputs=[upload_output]
            )

        # ── TAB 4: LIBRARY ───────────────────────────────────
        with gr.Tab("📚 My Library"):
            gr.Markdown("#### All your indexed research papers")

            lib_refresh_btn = gr.Button(
                "🔄 Refresh Library",
                variant="primary"
            )
            library_display = gr.Markdown(show_library())

            lib_refresh_btn.click(
                show_library,
                outputs=[library_display]
            )

# ── LAUNCH ───────────────────────────────────────────────────
if __name__ == "__main__":
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        inbrowser=True
    )