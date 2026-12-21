import os
import re
from pathlib import Path
from dotenv import load_dotenv
import chromadb
from google import genai
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Preformatted

load_dotenv()

DB_DIR = "vault_db"
COLLECTION_NAME = "kraft_vault"
GEN_MODEL = "gemini-3.5-flash-lite"
OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

CHUNKS_PER_BATCH = 8  # Smaller batches = higher detail, zero skipped topics

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
chroma = chromadb.PersistentClient(path=DB_DIR)
collection = chroma.get_or_create_collection(name=COLLECTION_NAME)


def fetch_ordered_chunks(source_name: str | None = None):
    if source_name:
        data = collection.get(where={"source": source_name})
    else:
        data = collection.get()

    docs = data.get("documents", [])
    metas = data.get("metadatas", [])
    if not docs:
        return [], []

    items = list(zip(docs, metas))
    # Sort strictly by source file, then chunk index so nothing is out of order
    items.sort(key=lambda x: (x[1].get("source", ""), int(x[1].get("chunk", 0))))
    sources = sorted({m.get("source", "unknown") for _, m in items})
    return items, sources


def extract_topic_checklist(items: list) -> str:
    """Pass 1: Exhaustively list every single topic, formula, and circuit across all chunks."""
    all_topics = []
    for i in range(0, len(items), CHUNKS_PER_BATCH):
        batch = items[i : i + CHUNKS_PER_BATCH]
        batch_text = "\n\n".join(
            f"[{m.get('source')} | chunk {m.get('chunk')}]\n{d}" for d, m in batch
        )
        prompt = f"""
Extract an EXHAUSTIVE bullet list of EVERY topic, subtopic, definition, formula, equation,
circuit, diagram, law, theorem, and example mentioned in the text below.
Do NOT summarize or skip small details. List every single item concisely.

TEXT:
{batch_text}
"""
        resp = client.models.generate_content(model=GEN_MODEL, contents=prompt)
        all_topics.append(resp.text.strip())
    return "\n".join(all_topics)


def write_batch_section(batch: list, section_num: int, total_batches: int) -> str:
    """Pass 2: Write full tutor-style textbook notes for a single batch without truncating."""
    batch_text = "\n\n".join(
        f"[{m.get('source')} | chunk {m.get('chunk')}]\n{d}" for d, m in batch
    )
    prompt = f"""
You are an expert professor and personal tutor writing Part {section_num} of {total_batches} of a complete textbook.

STRICT RULE: Cover 100% of the material in this section. Do NOT skip ANY topic, subtopic, definition, edge case, formula, or circuit.

For every concept in this section, write:
- Clear step-by-step explanation in simple language (as if teaching a beginner)
- Worked example or analogy where helpful
- **Formulas & Equations** (plain readable text, every variable and unit defined)
- **Circuits, Diagrams & Systems** (component-by-component explanation + clean ASCII diagram inside triple backticks ``` whenever applicable)

Use `##` for main topics and `###` for subtopics. Output ONLY the textbook content for this section.

MATERIAL:
{batch_text}
"""
    resp = client.models.generate_content(model=GEN_MODEL, contents=prompt)
    return resp.text.strip()


def write_summary_and_quiz(checklist: str, title: str) -> str:
    """Pass 3: Executive summary, master formula/circuit index, and self-test questions."""
    prompt = f"""
Using the exhaustive topic checklist below for "{title}", write:

## Executive Summary
A clear overview of everything covered.

## Master Quick-Review & Self-Test
8-10 exam-style practice questions covering the major and minor topics, with concise answers/hints.

TOPIC CHECKLIST:
{checklist}
"""
    resp = client.models.generate_content(model=GEN_MODEL, contents=prompt)
    return resp.text.strip()


def escape_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def save_pdf(md_text: str, pdf_path: Path, title: str, sources: list[str]):
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        rightMargin=45,
        leftMargin=45,
        topMargin=50,
        bottomMargin=50,
        title=title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "KraftTitle",
        parent=styles["Title"],
        fontSize=24,
        textColor=colors.HexColor("#0f0f0f"),
        spaceAfter=12,
    )
    h1_style = ParagraphStyle(
        "KraftH1",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#f95700"),
        spaceBefore=16,
        spaceAfter=8,
    )
    h2_style = ParagraphStyle(
        "KraftH2",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#0f0f0f"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "KraftBody",
        parent=styles["BodyText"],
        fontSize=10.5,
        leading=15,
        spaceAfter=6,
    )
    code_style = ParagraphStyle(
        "KraftCode",
        fontName="Courier",
        fontSize=8.5,
        leading=11,
        backColor=colors.HexColor("#f3f4f6"),
        borderPadding=6,
        spaceBefore=6,
        spaceAfter=8,
    )

    story = [
        Spacer(1, 120),
        Paragraph("Kraft. Vault — Complete Textbook Guide", h1_style),
        Paragraph(escape_xml(title), title_style),
        Spacer(1, 12),
        Paragraph(f"<b>Sources:</b> {escape_xml(', '.join(sources))}", body_style),
        Paragraph("<i>Zero-Omission Mode: Every uploaded chunk processed in sequence.</i>", body_style),
        PageBreak(),
    ]

    in_code = False
    code_lines = []

    for raw_line in md_text.splitlines():
        line = raw_line.rstrip()

        if line.startswith("```"):
            if in_code:
                story.append(Preformatted("\n".join(code_lines), code_style))
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue

        if in_code:
            code_lines.append(line)
            continue

        if not line.strip():
            story.append(Spacer(1, 6))
            continue

        safe = escape_xml(line)
        safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)

        if line.startswith("# "):
            story.append(Paragraph(safe[2:].strip(), h1_style))
        elif line.startswith("## "):
            story.append(Paragraph(safe[3:].strip(), h1_style))
        elif line.startswith("### "):
            story.append(Paragraph(safe[4:].strip(), h2_style))
        elif line.startswith(("- ", "* ")):
            story.append(Paragraph(f"&bull; {safe[2:].strip()}", body_style))
        else:
            story.append(Paragraph(safe, body_style))

    if code_lines:
        story.append(Preformatted("\n".join(code_lines), code_style))

    doc.build(story)


def main():
    if collection.count() == 0:
        print("Vault is empty. Put files in docs/ and run: python ingest.py")
        return

    all_data = collection.get()
    sources = sorted({m.get("source", "unknown") for m in all_data.get("metadatas", [])})
    print("\nAvailable sources in Vault:")
    for i, s in enumerate(sources, 1):
        print(f"  {i}. {s}")
    print("  0. ALL sources combined")

    choice = input("\nChoose source number [0]: ").strip() or "0"
    selected_source = None
    if choice != "0":
        selected_source = sources[int(choice) - 1]

    title = input("Textbook title [Study Guide]: ").strip() or "Study Guide"
    items, used_sources = fetch_ordered_chunks(selected_source)
    batches = [items[i : i + CHUNKS_PER_BATCH] for i in range(0, len(items), CHUNKS_PER_BATCH)]

    print(f"\nPass 1/3: Auditing all {len(items)} chunks to build exhaustive topic checklist...")
    checklist = extract_topic_checklist(items)

    print(f"Pass 2/3: Writing detailed chapters across {len(batches)} batch(es)...")
    sections = []
    for idx, batch in enumerate(batches, 1):
        print(f"  -> Writing batch {idx}/{len(batches)} ({len(batch)} chunks)...")
        sections.append(write_batch_section(batch, idx, len(batches)))

    print("Pass 3/3: Generating Executive Summary & Self-Test Quiz...")
    summary_and_quiz = write_summary_and_quiz(checklist, title)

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
    save_pdf(full_md, pdf_path, title, used_sources)

    print("\nDone! Zero chunks skipped.")
    print(f"  Markdown saved: {md_path}")
    print(f"  Textbook PDF:   {pdf_path}")


if __name__ == "__main__":
    main()