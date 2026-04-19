import requests
import json

conversation_history = []
current_paper_id     = None

def ask_model(prompt, model="llama3.2:3b", stream=False):
    response = requests.post(
        "http://localhost:11434/api/generate",
        json={
            "model":  model,
            "prompt": prompt,
            "stream": stream
        },
        stream=stream
    )

    if not stream:
        return response.json()["response"]

    full_response = ""
    for line in response.iter_lines():
        if line:
            chunk = json.loads(line).get("response", "")
            print(chunk, end="", flush=True)
            full_response += chunk
    print()
    return full_response

def ask_with_history(question, context, paper_id):
    global conversation_history, current_paper_id
    current_paper_id = paper_id

    # build history block
    history_text = ""
    if conversation_history:
        history_text = "PREVIOUS CONVERSATION:\n"
        history_text += "-" * 40 + "\n"
        for turn in conversation_history[-4:]:
            history_text += f"Q: {turn['question']}\n"
            history_text += f"A: {turn['answer'][:400]}\n\n"
        history_text += "-" * 40 + "\n\n"

    prompt = f"""You are an expert AI research paper analyst.
Your job is to help users deeply understand research papers.

PAPER CONTENT (use this as your knowledge base):
{context}

{history_text}
USER QUESTION: {question}

INSTRUCTIONS:
- Answer ONLY based on the paper content above
- If the question refers to previous conversation 
  (e.g. "that", "it", "more detail"), use PREVIOUS CONVERSATION section
- Give specific, detailed, accurate answers
- If the paper doesn't contain enough info, say so clearly
- Do NOT make up information not in the paper
- Structure your answer clearly with examples where possible

YOUR ANSWER:"""

    answer = ask_model(prompt)

    conversation_history.append({
        "question": question,
        "answer":   answer,
        "paper_id": paper_id
    })

    return answer

def generate_summary(context):
    prompt = f"""You are an expert AI research paper analyst.
Read this research paper content carefully and generate a structured summary.

PAPER CONTENT:
{context}

Generate a summary in EXACTLY this format:

WHAT IT'S ABOUT:
[Write 2-3 clear sentences explaining the core topic and goal of this paper]

KEY FINDINGS:
- [Most important finding or contribution]
- [Second important finding]
- [Third important finding]

METHODOLOGY:
[1-2 sentences on HOW they did the research]

BEST FOR:
[Who should read this: researchers/developers/students etc]

IMPORTANT: Base your summary ONLY on the paper content provided above.
Do not add information from your general knowledge."""

    return ask_model(prompt)

def clear_history():
    global conversation_history, current_paper_id
    conversation_history = []
    current_paper_id     = None
    print("🔄 Conversation history cleared")

def get_history_summary():
    if not conversation_history:
        return "📜 No conversation history yet."
    summary  = f"📜 **Conversation so far** ({len(conversation_history)} exchanges):\n\n"
    for i, turn in enumerate(conversation_history, 1):
        summary += f"**{i}.** Q: {turn['question'][:80]}\n\n"
    return summary