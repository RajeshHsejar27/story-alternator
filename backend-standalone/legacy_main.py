import os
import uuid
import sqlite3
import json
from typing import Optional
from fastapi import FastAPI, Request, File, UploadFile, Form, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from database import (
    init_db, get_db_connection,
    get_providers, get_provider_by_id, upsert_provider,
    delete_provider, update_provider_test,
)
from ai_engine import generate_alternate_storyline, get_manager, GenerationResult
from providers.base import ProviderConfig
from providers.manager import AIEngineManager

app = FastAPI(title="Story Alternator Standalone Backend (Non-GCP)")

# Global AI engine manager
ai_manager: Optional[AIEngineManager] = None

# Enable CORS for local React dev server (vite port 5173)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup():
    global ai_manager
    init_db()
    ai_manager = _build_manager_from_db()


def _build_manager_from_db() -> AIEngineManager:
    from providers.ollama import OllamaProvider
    from providers.openrouter import OpenRouterProvider
    from providers.groq import GroqProvider
    from providers.fallback import RuleBasedFallbackProvider

    providers = []
    rows = get_providers()
    for row in rows:
        config = ProviderConfig(
            id=row["id"],
            name=row["name"],
            type=row["type"],
            base_url=row["base_url"] or "",
            api_key=row["api_key"],
            default_model=row["default_model"],
            is_enabled=bool(row["is_enabled"]),
            priority=row["priority"] or 100,
            last_tested_at=row["last_tested_at"],
            last_test_status=row["last_test_status"],
            last_test_error=row["last_test_error"],
            available_models=json.loads(row["available_models"]) if row["available_models"] else [],
        )
        if row["type"] == "ollama":
            providers.append(OllamaProvider(config))
        elif row["type"] == "openrouter":
            providers.append(OpenRouterProvider(config))
        elif row["type"] == "groq":
            providers.append(GroqProvider(config))
        elif row["type"] == "fallback":
            providers.append(RuleBasedFallbackProvider(config))

    if not any(p.config.type == "fallback" for p in providers):
        providers.append(
            RuleBasedFallbackProvider(
                ProviderConfig(
                    id="fallback",
                    name="Offline Fallback",
                    type="fallback",
                    base_url="",
                    default_model="rule-based-fallback",
                    is_enabled=True,
                    priority=999,
                )
            )
        )

    return AIEngineManager(providers)

class ChatRequest(BaseModel):
    message: str
    book_id: str = "pride_and_prejudice"
    provider_id: Optional[str] = None
    model: Optional[str] = None

@app.get("/api/books")
def list_books():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM books")
    books = [dict(row) for row in cursor.fetchall()]

    for book in books:
        cursor.execute("SELECT * FROM branches WHERE book_id = ?", (book["id"],))
        branches = [dict(row) for row in cursor.fetchall()]
        book["branches"] = branches
        book["coverGradient"] = book.get("cover_gradient", "linear-gradient(135deg, #4f46e5, #7c3aed)")
        book["activeBranchId"] = branches[0]["id"] if branches else ""

    conn.close()
    return {"books": books}

@app.post("/api/chat")
async def process_chat(req: ChatRequest):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT title FROM books WHERE id = ?", (req.book_id,))
    book_row = cursor.fetchone()
    book_title = book_row["title"] if book_row else "Pride and Prejudice"

    # Generate alternate storyline via provider chain
    result = await generate_alternate_storyline(
        req.message, book_title,
        provider_id=req.provider_id,
        model=req.model,
    )
    alternate_text = result.text
    provider_used = result.provider

    branch_id = f"branch_{uuid.uuid4().hex[:8]}"
    branch_title = req.message[:30] + "..." if len(req.message) > 30 else req.message

    cursor.execute(
        "INSERT INTO branches (id, book_id, title, chapter, img, text, provider_used) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            branch_id,
            req.book_id,
            branch_title,
            f"{book_title} Alternate",
            "https://storage.googleapis.com/story-alternator-media-qwiklabs-gcp-02-f255a355adec/scene_e94e0ab1.jpg",
            alternate_text,
            provider_used,
        )
    )
    conn.commit()
    conn.close()

    return {
        "branch_id": branch_id,
        "title": branch_title,
        "text": alternate_text,
        "img": "https://storage.googleapis.com/story-alternator-media-qwiklabs-gcp-02-f255a355adec/scene_e94e0ab1.jpg",
        "provider_used": provider_used,
    }

@app.post("/api/upload")
async def upload_book(
    file: UploadFile = File(...),
    title: str = Form("Custom E-Book"),
    author: str = Form("Anonymous")
):
    content_bytes = await file.read()
    try:
        text = content_bytes.decode("utf-8")
    except Exception:
        text = content_bytes.decode("latin-1", errors="ignore")

    book_id = f"upload_{uuid.uuid4().hex[:8]}"
    branch_id = f"{book_id}_orig"

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO books VALUES (?, ?, ?, ?, ?, ?)",
        (
            book_id,
            title,
            author,
            "linear-gradient(135deg, #ec4899, #8b5cf6)",
            "Custom Upload",
            f"Uploaded e-book: {title}"
        )
    )

    cursor.execute(
        "INSERT INTO branches (id, book_id, title, chapter, img, text) VALUES (?, ?, ?, ?, ?, ?)",
        (
            branch_id,
            book_id,
            "Original Chapter 1",
            "Chapter 1",
            "",
            text[:5000]
        )
    )
    conn.commit()
    conn.close()

    return {"book_id": book_id, "title": title, "author": author}

@app.get("/api/export/{book_id}/{branch_id}")
def export_ebook(book_id: str, branch_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT title, author FROM books WHERE id = ?", (book_id,))
    book = cursor.fetchone()
    cursor.execute("SELECT title, chapter, text FROM branches WHERE id = ?", (branch_id,))
    branch = cursor.fetchone()
    conn.close()

    if not book or not branch:
        raise HTTPException(status_code=404, detail="Book or branch not found")

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>{book['title']} - {branch['title']}</title>
        <style>
            body {{ font-family: Georgia, serif; margin: 40px; line-height: 1.8; color: #1e293b; background: #fcfbf7; }}
            h1 {{ text-align: center; color: #0f172a; }}
            h2 {{ text-align: center; color: #6d28d9; font-style: italic; }}
            p {{ text-align: justify; margin-bottom: 20px; }}
        </style>
    </head>
    <body>
        <h1>{book['title']}</h1>
        <h2>By {book['author']} — {branch['chapter']}: {branch['title']}</h2>
        <hr/>
        {"".join(f"<p>{p}</p>" for p in branch['text'].split('\n\n'))}
    </body>
    </html>
    """
    return HTMLResponse(content=html_content, headers={"Content-Disposition": f"attachment; filename={branch_id}.html"})



# --- AI Provider Management Routes ---

from pydantic import BaseModel

class ProviderConfigRequest(BaseModel):
    id: str
    name: str
    type: str
    base_url: str = ""
    api_key: Optional[str] = None
    default_model: Optional[str] = None
    is_enabled: bool = True
    priority: int = 100


@app.get("/api/providers")
def list_providers():
    return {"providers": get_providers()}


@app.post("/api/providers")
def upsert_provider_endpoint(config: ProviderConfigRequest):
    provider_dict = config.model_dump()
    upsert_provider(provider_dict)
    # Rebuild manager to pick up changes
    global ai_manager
    ai_manager = _build_manager_from_db()
    return {"status": "ok", "provider": provider_dict}


@app.delete("/api/providers/{provider_id}")
def delete_provider_endpoint(provider_id: str):
    if provider_id == "fallback":
        raise HTTPException(status_code=400, detail="Cannot delete fallback provider")
    success = delete_provider(provider_id)
    if not success:
        raise HTTPException(status_code=404, detail="Provider not found")
    global ai_manager
    ai_manager = _build_manager_from_db()
    return {"status": "deleted"}


@app.post("/api/providers/{provider_id}/test")
async def test_provider_endpoint(provider_id: str):
    global ai_manager
    if ai_manager is None:
        raise HTTPException(status_code=503, detail="AI manager not initialized")
    result = await ai_manager.validate_provider(provider_id)
    # Persist test result
    from database import update_provider_test
    update_provider_test(
        provider_id,
        "connected" if result["valid"] else "error",
        result.get("error"),
        result.get("models", []),
    )
    # Rebuild manager to update config
    ai_manager = _build_manager_from_db()
    return result


@app.post("/api/providers/{provider_id}/set-default")
def set_default_provider_endpoint(provider_id: str):
    providers = get_providers()
    for p in providers:
        upsert_provider({
            **p,
            "priority": 5 if p["id"] == provider_id else (p["priority"] + 5),
        })
    global ai_manager
    ai_manager = _build_manager_from_db()
    return {"status": "ok", "default_provider": provider_id}

# Serve React static frontend if built in frontend-react/dist
static_dist = os.path.join(os.path.dirname(__file__), "..", "frontend-react", "dist")
if os.path.exists(static_dist):
    app.mount("/", StaticFiles(directory=static_dist, html=True), name="static")

