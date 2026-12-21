import os
from dotenv import load_dotenv
import chromadb
from google import genai

load_dotenv()

DB_DIR = "vault_db"
COLLECTION_NAME = "kraft_vault"
EMBED_MODEL = "gemini-embedding-001"
GEN_MODEL = "gemini-3.5-flash-lite"

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
chroma = chromadb.PersistentClient(path=DB_DIR)
collection = chroma.get_or_create_collection(name=COLLECTION_NAME)


def ask(question: str, top_k: int = 4):
    if collection.count() == 0:
        print("Vault is empty. Run: python ingest.py")
        return

    q_emb = client.models.embed_content(
        model=EMBED_MODEL,
        contents=question,
    ).embeddings[0].values

    results = collection.query(query_embeddings=[q_emb], n_results=top_k)
    docs = results["documents"][0]
    metas = results["metadatas"][0]

    context_blocks = []
    sources = []
    for doc, meta in zip(docs, metas):
        src = meta.get("source", "unknown")
        if src not in sources:
            sources.append(src)
        context_blocks.append(f"[Source: {src}]\n{doc}")

    prompt = (
        "You are Kraft. Vault, an encouraging and crystal-clear personal tutor. "
        "Teach the user using the context below: explain concepts step-by-step, "
        "highlight important formulas (with variable meanings), describe any circuits "
        "or diagrams clearly (using simple ASCII diagrams if helpful), and give a quick "
        "example or analogy when useful. If the answer isn't in the context, say so clearly.\n\n"
        f"CONTEXT:\n{chr(10).join(context_blocks)}\n\n"
        f"QUESTION: {question}"
    )

    resp = client.models.generate_content(model=GEN_MODEL, contents=prompt)
    print("\n--- Kraft. Vault ---")
    print(resp.text.strip())
    print("\nSources:", ", ".join(sources))
    print("--------------------\n")


if __name__ == "__main__":
    print(f"Kraft. Vault ready ({collection.count()} chunks loaded). Type 'exit' to quit.\n")
    while True:
        q = input("Ask > ").strip()
        if not q or q.lower() in {"exit", "quit"}:
            break
        ask(q)