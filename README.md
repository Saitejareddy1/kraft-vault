# Kraft. — Vault

![Python](https://img.shields.io/badge/python-3.10+-blue?style=flat-square&logo=python&logoColor=white)
![Backend](https://img.shields.io/badge/backend-Flask-orange?style=flat-square&logo=flask&logoColor=white)
![VectorDB](https://img.shields.io/badge/vector%20db-ChromaDB-brightgreen?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-orange?style=flat-square)

A local RAG-based knowledge management system, **AI Personal Tutor**, and **zero-omission textbook PDF generator**. Built on **Flask**, **ChromaDB**, **Google Gemini**, and **ReportLab**, Kraft. Vault indexes your PDFs and notes locally so you can chat with your sources, generate interactive flashcards and quizzes, and compile full structured textbook PDFs in a clean light-themed dashboard.

## Preview

| AI Personal Tutor & Sources | Zero-Omission PDF & Flashcards |
| :---: | :---: |
| ![Tutor View](assets/tutor_preview.png) | ![Textbook View](assets/textbook_preview.png) |

*(Add screenshots to an `assets/` folder or remove this table if you don't want image placeholders yet.)*

## Key Features

- **Web-Based Ingestion (`ingest.py`):** Upload and index `.pdf`, `.txt`, and `.md` files directly from the browser into a local ChromaDB vector store (`vault_db/`).
- **AI Personal Tutor (`query.py`):** Ask questions across all indexed files or a specific source with step-by-step explanations, source citations, and responsive Markdown rendering via `marked.js`.
- **Three-Pass Map-Reduce Textbook Generator (`make_textbook.py`):** Compiles zero-omission study guides and textbook PDFs using a 3-pass pipeline (**Audit → Batch Write → Summary/Quiz**) with live progress tracking and ReportLab PDF rendering.
- **One-Click Quiz & Flashcards:** Generate interactive flip-cards and quiz questions directly from any selected source inside the dashboard.
- **Source Management:** View chunk counts, browse indexed files, download generated PDFs, and delete sources cleanly from the UI.
- **Light-Themed Responsive UI (`templates/index.html`):** Clean Kraft. white/orange/slate aesthetic with no build step required.
- **Multi-Agent Ready:** Runs on port `5001` so it pairs seamlessly alongside **Kraft. — Gmail Agent** (port `5000`) via a single launcher (`start_kraft.bat`).

## Architecture

```mermaid
flowchart LR
    A[Browser UI<br/>index.html] <--> B[Flask Server<br/>app.py :5001]
    B --> C[ingest.py<br/>Chunk & Embed]
    C --> D[(ChromaDB<br/>vault_db)]
    B --> E[query.py<br/>RAG Tutor & Quiz]
    E <--> D
    E <--> F[Google Gemini API]
    B --> G[make_textbook.py<br/>3-Pass Pipeline]
    G <--> D
    G <--> F
    G --> H[ReportLab PDF<br/>outputs/]
```

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend & API** | Python, Flask |
| **Vector Database** | ChromaDB |
| **AI Models** | Google Gemini (`gemini-embedding-001`, `gemini-3.5-flash-lite`) |
| **PDF Generation** | ReportLab |
| **Frontend UI** | Vanilla HTML, CSS, JavaScript, `marked.js` (modern Kraft. white/orange/slate theme) |

## Project Structure

```text
kraft-vault/
├── assets/               # Screenshots for README preview
├── templates/
│   └── index.html        # Kraft. Vault light-theme dashboard UI
├── app.py                # Flask backend API & background job tracker (port 5001)
├── ingest.py             # PDF/TXT/MD chunking & ChromaDB ingestion
├── query.py              # RAG retrieval, AI tutor & quiz/flashcard logic
├── make_textbook.py      # 3-pass Map-Reduce zero-omission PDF generator
├── requirements.txt      # Python dependencies
├── .gitignore            # Excludes venv, .env, vault_db, docs, outputs
└── LICENSE               # MIT license
```

## Complete Setup & Configuration

### Prerequisites
Before you start, make sure you have:
- **Python 3.10+** installed and added to `PATH`
- A **Google Gemini API Key** (from Google AI Studio)

### 1. Clone the repository
```bash
git clone [https://github.com/Saitejareddy1/kraft-vault.git](https://github.com/Saitejareddy1/kraft-vault.git)
cd kraft-vault
```

### 2. Create a virtual environment & install dependencies
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Environment Variables (`.env`)
Create a `.env` file in the project root and fill in your key:

| Variable | Required | Default | Description |
| :--- | :---: | :---: | :--- |
| `GEMINI_API_KEY` | Yes | — | API key from Google AI Studio for embeddings, RAG tutor answers, quizzes, and textbook generation. |

```env
GEMINI_API_KEY=your_api_key_here
```

### 4. Run Kraft. Vault
```bash
python app.py
```
Then open **`http://127.0.0.1:5001`** in your browser.

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
