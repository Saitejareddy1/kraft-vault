import os
import hashlib
from pathlib import Path
from dotenv import load_dotenv
from pypdf import PdfReader
import chromadb
from google import genai

load_dotenv()

DOCS_DIR = Path("docs")
DB_DIR = "vault_db"
COLLECTION_NAME = "kraft_vault"
EMBED_MODEL = "gemini-embedding-001"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
chroma = chromadb.PersistentClient(path=DB_DIR)
collection = chroma.get_or_create_collection(name=COLLECTION_NAME)


def read_file(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if ext in {".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="ignore")
    return ""


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
    text = " ".join(text.split())
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        start += size - overlap
    return chunks


def embed_texts(texts: list[str]) -> list[list[float]]:
    resp = client.models.embed_content(model=EMBED_MODEL, contents=texts)
    return [e.values for e in resp.embeddings]


def main():
    files = [p for p in DOCS_DIR.rglob("*") if p.is_file() and p.suffix.lower() in {".pdf", ".txt", ".md"}]
    if not files:
        print("No .pdf, .txt, or .md files found in docs/")
        return

    total_chunks = 0
    for f in files:
        print(f"Reading: {f.name}")
        content = read_file(f)
        chunks = chunk_text(content)
        if not chunks:
            print(f"  Skipped (no extractable text)")
            continue

        ids = [
            hashlib.md5(f"{f.name}:{i}:{c[:50]}".encode()).hexdigest()
            for i, c in enumerate(chunks)
        ]
        metadatas = [{"source": f.name, "chunk": i} for i in range(len(chunks))]

        # Embed in small batches
        batch_size = 20
        for i in range(0, len(chunks), batch_size):
            b_chunks = chunks[i : i + batch_size]
            b_ids = ids[i : i + batch_size]
            b_meta = metadatas[i : i + batch_size]
            b_embs = embed_texts(b_chunks)
            collection.upsert(
                ids=b_ids,
                documents=b_chunks,
                embeddings=b_embs,
                metadatas=b_meta,
            )

        print(f"  Indexed {len(chunks)} chunks.")
        total_chunks += len(chunks)

    print(f"\nDone! Total chunks indexed this run: {total_chunks}")
    print(f"Total chunks in Vault DB: {collection.count()}")


if __name__ == "__main__":
    main()