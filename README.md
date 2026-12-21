# Kraft. Vault

A local RAG-based personal AI tutor and zero-omission textbook PDF generator built with Flask, ChromaDB, Google Gemini, and ReportLab.

## Features
- **Web-based Ingestion:** Upload and index `.pdf`, `.txt`, and `.md` files directly into a local ChromaDB vector database.
- **AI Personal Tutor:** Ask questions across all sources or a specific document, with responsive Markdown rendering (`marked.js`) and source citations.
- **Zero-Omission Textbook Generator:** Runs a 3-pass Map-Reduce pipeline (Audit, Batch Write, Summary/Quiz) with live progress tracking to generate downloadable PDF textbooks via ReportLab.
- **Quick Quiz & Flashcards:** One-click interactive flashcards and quiz generation from your indexed notes.
- **Source Management:** View and remove indexed documents directly from the light-themed web UI.

## Tech Stack
- **Backend:** Python, Flask
- **Vector Database:** ChromaDB
- **AI Models:** Google Gemini (`gemini-embedding-001`, `gemini-3.5-flash-lite`)
- **PDF Generation:** ReportLab
- **Frontend:** HTML/CSS (Light Theme), JavaScript, `marked.js`

## Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/Saitejareddy1/kraft-vault.git](https://github.com/Saitejareddy1/kraft-vault.git)
   cd kraft-vault
