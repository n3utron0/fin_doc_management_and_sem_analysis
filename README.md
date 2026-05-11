# 📄 Financial Document Management API

A FastAPI-based backend for managing financial documents with semantic search powered by RAG (Retrieval-Augmented Generation).

---

## Features

- JWT-based user authentication
- Role-Based Access Control (RBAC) — Admin, Analyst, Auditor, Client
- PDF document upload, retrieval, and deletion
- Semantic search using sentence embeddings + ChromaDB
- RAG pipeline: PDF → Text Extraction → Chunking → Embeddings → Vector DB

---

## Tech Stack

| Layer | Technology |
|---|---|
| Framework | FastAPI |
| Database | SQLite + SQLAlchemy |
| Vector DB | ChromaDB |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers) |
| Auth | JWT (PyJWT) |
| PDF Parsing | pdfplumber |
| Text Splitting | LangChain RecursiveCharacterTextSplitter |

---

## Installation

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd <project-folder>
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the server

```bash
uvicorn main:app --reload
```

The API will be available at `http://127.0.0.1:8000`  
Interactive docs at `http://127.0.0.1:8000/docs`

---

## Requirements

```
fastapi
uvicorn
sqlalchemy
bcrypt
pydantic
pydantic[email]
pyjwt[crypto]
python-multipart
pdfplumber
langchain-text-splitters
sentence-transformers
chromadb
```

---

## API Reference

### Auth

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Register a new user |
| POST | `/auth/login` | Login and receive JWT token |

### Documents

| Method | Endpoint | Description |
|---|---|---|
| POST | `/documents/upload` | Upload a PDF document |
| GET | `/documents` | List all accessible documents |
| GET | `/documents/{document_id}` | Get document details |
| DELETE | `/documents/{document_id}` | Delete a document |
| GET | `/documents/search?query=` | Search documents by company name |

### Roles & Permissions

| Method | Endpoint | Description |
|---|---|---|
| POST | `/roles/create` | List available roles (admin only) |
| POST | `/users/assign-role` | Assign role to a user (admin only) |
| GET | `/users/{user_id}/roles` | Get roles of a user (admin only) |
| GET | `/users/{user_id}/permissions` | Get permissions of a user (admin only) |

### RAG

| Method | Endpoint | Description |
|---|---|---|
| POST | `/rag/index-document` | Index a document into the vector DB |
| DELETE | `/rag/remove-document/{document_id}` | Remove document embeddings |
| POST | `/rag/search` | Semantic search across indexed documents |
| GET | `/rag/context/{document_id}` | Retrieve stored chunks for a document |

---

## Role Permissions

| Role | Upload | Read | Delete | Manage Users |
|---|---|---|---|---|
| Admin | ✅ | ✅ All | ✅ All | ✅ |
| Analyst | ✅ | ✅ Own | ✅ Own | ❌ |
| Auditor | ❌ | ✅ Own | ❌ | ❌ |
| Client | ❌ | ✅ Own | ❌ | ❌ |

---

## Usage Examples

### Register & Login

```bash
# Register
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "email": "alice@example.com", "password": "secret"}'

# Login
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "password": "secret"}'
```

### Upload a Document

```bash
curl -X POST http://localhost:8000/documents/upload \
  -H "Authorization: Bearer <token>" \
  -F "title=Q3 Report" \
  -F "company_name=Acme Corp" \
  -F "document_type=report" \
  -F "file=@/path/to/document.pdf"
```

### Semantic Search

```bash
curl -X POST http://localhost:8000/rag/search \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"query": "financial risk related to high debt ratio"}'
```

---

## Project Structure

```
.
├── main.py          # All API route handlers
├── auth.py          # JWT creation and verification
├── models.py        # SQLAlchemy ORM models (User, Document)
├── schemas.py       # Pydantic request/response schemas
├── database.py      # DB engine and session setup
├── rag.py           # PDF processing, embedding, and semantic search
├── utils.py         # Utility dependencies (e.g. admin_required)
├── requirements.txt # Python dependencies
├── uploads/         # Uploaded PDF files (auto-created)
└── chroma_db/       # Persistent ChromaDB vector store (auto-created)
```

---

## Notes

- Only PDF files are accepted for upload.
- Documents are automatically indexed into ChromaDB upon upload.
- Admins can access and manage all documents; other roles are scoped to their own uploads.
- The JWT secret key is hardcoded for development — replace it with an environment variable before deploying to production.