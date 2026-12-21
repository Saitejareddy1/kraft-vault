import os
import re
import json
import uuid
import threading
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import chromadb
from google import genai

import ingest
import make_textbook

load_dotenv()

DOCS_DIR = Path("docs")
OUTPUT_DIR = Path("outputs")
DOCS_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

DB_DIR = "vault_db"
COLLECTION_NAME = "kraft_vault"
EMBED_MODEL = "gemini-embedding-001"
GEN_MODEL = "gemini-3.5-flash-lite"

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
chroma = chromadb.PersistentClient(path=DB_DIR)
collection = chroma.get_or_create_collection(name=COLLECTION_NAME)

app = Flask(__name__)
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}

# In-memory job tracker for live textbook progress
JOBS = {}


def get_sources():
    data = collection.get()
    metas = data.get("metadatas", [])
    return sorted({m.get("source", "unknown") for m in metas})


def get_outputs():
    return sorted([f.name for f in OUTPUT_DIR.glob("*.pdf")])


@app.route("/")
def index():
    return render_template(
        "index.html",
        chunk_count=collection.count(),
        sources=get_sources(),
        pdfs=get_outputs(),
    )


@app.route("/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400

    filename = secure_filename(f.filename)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return jsonify({"error": "Only .pdf, .txt, and .md files are allowed"}), 400

    save_path = DOCS_DIR / filename
    f.save(str(save_path))
    ingest.main()

    return jsonify(
        {
            "message": f"Uploaded and indexed {filename}",
            "chunk_count": collection.count(),
            "sources": get_sources(),
        }
    )


@app.route("/delete_source", methods=["POST"])
def delete_source():
    data = request.get_json() or {}
    source = (data.get("source") or "").strip()
    if not source:
        return jsonify({"error": "No source specified"}), 400

    # Delete from ChromaDB
    collection.delete(where={"source": source})

    # Delete physical file from docs/ if it exists
    file_path = DOCS_DIR / source
    if file_path.exists():
        file_path.unlink()

    return jsonify(
        {
            "message": f"Deleted {source}",
            "chunk_count": collection.count(),
            "sources": get_sources(),
        }
    )


@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json() or {}
    question = (data.get("question") or "").strip()
    source_filter = (data.get("source") or "ALL").strip()

    if not question:
        return jsonify({"error": "Please enter a question"}), 400
    if collection.count() == 0:
        return jsonify({"answer": "Your Vault is empty. Upload a file first!", "sources": []})

    q_emb = client.models.embed_content(
        model=EMBED_MODEL,
        contents=question,
    ).embeddings[0].values

    query_kwargs = {"query_embeddings": [q_emb], "n_results": 5}
    if source_filter and source_filter != "ALL":
        query_kwargs["where"] = {"source": source_filter}

    results = collection.query(**query_kwargs)
    docs = results["documents"][0] if results["documents"] else []
    metas = results["metadatas"][0] if results["metadatas"] else []

    if not docs:
        return jsonify({"answer": "No matching content found for that source.", "sources": []})

    context_blocks = []
    sources = []
    for doc, meta in zip(docs, metas):
        src = meta.get("source", "unknown")
        if src not in sources:
            sources.append(src)
        context_blocks.append(f"\n{doc}")

    prompt = (
        "You are Kraft. Vault, an encouraging and crystal-clear personal tutor. "
        "Teach the user using ONLY the context below: explain concepts step-by-step, "
        "highlight important formulas (with variable meanings), describe any circuits "
        "or diagrams clearly (using simple ASCII diagrams inside triple backticks ``` if helpful), "
        "and give a quick example or analogy when useful. Use clean Markdown formatting. "
        "If the answer isn't in the context, say so clearly.\n\n"
        f"CONTEXT:\n{chr(10).join(context_blocks)}\n\n"
        f"QUESTION: {question}"
    )

    resp = client.models.generate_content(model=GEN_MODEL, contents=prompt)
    return jsonify({"answer": resp.text.strip(), "sources": sources})


@app.route("/generate_quiz", methods=["POST"])
def generate_quiz():
    data = request.get_json() or {}
    source = data.get("source") or "ALL"
    mode = data.get("mode") or "flashcards"

    if source == "ALL":
        items, _ = make_textbook.fetch_ordered_chunks(None)
    else:
        items, _ = make_textbook.fetch_ordered_chunks(source)

    if not items:
        return jsonify({"error": "No content found in the Vault."}), 400

    # Sample up to 8 chunks for quick generation
    sample_text = "\n\n".join(d for d, _ in items[:8])

    if mode == "flashcards":
        prompt = f"""
Create 6 high-yield study flashcards from the material below.
Return ONLY valid JSON as a list of objects with keys "front" and "back".
No markdown fences, no extra text.

MATERIAL:
{sample_text}
"""
    else:
        prompt = f"""
Create 5 exam-style quiz questions with concise answers from the material below.
Return ONLY valid JSON as a list of objects with keys "front" (the question) and "back" (the answer).
No markdown fences, no extra text.

MATERIAL:
{sample_text}
"""

    resp = client.models.generate_content(model=GEN_MODEL, contents=prompt)
    raw = resp.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()

    try:
        cards = json.loads(raw)
    except Exception:
        return jsonify({"error": "Could not parse quiz response. Try again."}), 500

    return jsonify({"cards": cards, "mode": mode})


def run_textbook_job(job_id: str, source: str | None, title: str):
    try:
        items, used_sources = make_textbook.fetch_ordered_chunks(source)
        if not items:
            JOBS[job_id] = {"status": "error", "progress": 0, "message": "No chunks found."}
            return

        batches = [
            items[i : i + make_textbook.CHUNKS_PER_BATCH]
            for i in range(0, len(items), make_textbook.CHUNKS_PER_BATCH)
        ]

        JOBS[job_id] = {
            "status": "running",
            "progress": 15,
            "message": f"Pass 1/3: Auditing {len(items)} chunks...",
        }
        checklist = make_textbook.extract_topic_checklist(items)

        sections = []
        total_b = len(batches)
        for idx, batch in enumerate(batches, 1):
            pct = 20 + int((idx / total_b) * 60)
            JOBS[job_id] = {
                "status": "running",
                "progress": pct,
                "message": f"Pass 2/3: Writing batch {idx}/{total_b}...",
            }
            sections.append(make_textbook.write_batch_section(batch, idx, total_b))

        JOBS[job_id] = {
            "status": "running",
            "progress": 88,
            "message": "Pass 3/3: Generating summary, quiz & PDF...",
        }
        summary_and_quiz = make_textbook.write_summary_and_quiz(checklist, title)

        full_md = "\n\n".join(
            [
                f"# {title}",
                summary_and_quiz,
                "## Complete Detailed Chapters",
                "\n\n".join(sections),
                "## Exhaustive Coverage Checklist (Audit)",
                checklist,
            ]
        )

        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", title).strip("_") or "Study_Guide"
        md_path = OUTPUT_DIR / f"{safe_name}.md"
        pdf_path = OUTPUT_DIR / f"{safe_name}.pdf"

        md_path.write_text(full_md, encoding="utf-8")
        make_textbook.save_pdf(full_md, pdf_path, title, used_sources)

        JOBS[job_id] = {
            "status": "done",
            "progress": 100,
            "message": f"Generated {pdf_path.name}!",
            "pdfs": get_outputs(),
        }
    except Exception as e:
        JOBS[job_id] = {"status": "error", "progress": 0, "message": str(e)}


@app.route("/generate_textbook", methods=["POST"])
def generate_textbook():
    data = request.get_json() or {}
    source = data.get("source") or None
    if source == "ALL":
        source = None
    title = (data.get("title") or "Study Guide").strip()

    job_id = str(uuid.uuid4())
    JOBS[job_id] = {"status": "running", "progress": 5, "message": "Starting pipeline..."}

    t = threading.Thread(target=run_textbook_job, args=(job_id, source, title), daemon=True)
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/job_status/<job_id>")
def job_status(job_id):
    return jsonify(JOBS.get(job_id, {"status": "error", "progress": 0, "message": "Job not found"}))


@app.route("/outputs/<path:filename>")
def download_pdf(filename):
    return send_from_directory(str(OUTPUT_DIR.resolve()), filename, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True, port=5001)