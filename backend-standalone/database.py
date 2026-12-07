import sqlite3
import os
import json
from typing import List, Dict, Optional, Any

DB_PATH = os.path.join(os.path.dirname(__file__), "story_database.sqlite")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS books (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        author TEXT NOT NULL,
        cover_gradient TEXT,
        badge TEXT,
        description TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS branches (
        id TEXT PRIMARY KEY,
        book_id TEXT NOT NULL,
        title TEXT NOT NULL,
        chapter TEXT NOT NULL,
        img TEXT,
        text TEXT NOT NULL,
        provider_used TEXT,
        FOREIGN KEY (book_id) REFERENCES books (id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS memories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        memory_text TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # AI Providers configuration table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ai_providers (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        type TEXT NOT NULL,
        base_url TEXT,
        api_key TEXT,
        default_model TEXT,
        is_enabled BOOLEAN DEFAULT 1,
        priority INTEGER DEFAULT 100,
        last_tested_at TIMESTAMP,
        last_test_status TEXT,
        last_test_error TEXT,
        available_models TEXT
    )
    """)

    # Migrate: add provider_used column if not exists (for existing databases)
    try:
        cursor.execute("ALTER TABLE branches ADD COLUMN provider_used TEXT")
    except sqlite3.OperationalError:
        pass  # Column already exists

    conn.commit()

    # Seed default books if empty
    cursor.execute("SELECT COUNT(*) as count FROM books")
    if cursor.fetchone()["count"] == 0:
        seed_default_data(cursor)
        conn.commit()

    # Seed default providers if empty
    cursor.execute("SELECT COUNT(*) as count FROM ai_providers")
    if cursor.fetchone()["count"] == 0:
        seed_default_providers(cursor)
        conn.commit()

    conn.close()

def seed_default_data(cursor):
    books = [
        (
            "pride_and_prejudice",
            "Pride and Prejudice",
            "Jane Austen",
            "linear-gradient(135deg, #4f46e5, #7c3aed)",
            "Classic Romance",
            "Elizabeth Bennet navigates issues of manners, upbringing, and marriage in Regency England."
        ),
        (
            "great_gatsby",
            "The Great Gatsby",
            "F. Scott Fitzgerald",
            "linear-gradient(135deg, #059669, #0d9488)",
            "Modernist Classic",
            "Jay Gatsby's obsessive pursuit of Daisy Buchanan amidst the roaring twenties."
        ),
        (
            "frankenstein",
            "Frankenstein",
            "Mary Shelley",
            "linear-gradient(135deg, #d97706, #b45309)",
            "Gothic Horror",
            "Victor Frankenstein creates a sentient creature with unforeseen catastrophic consequences."
        )
    ]

    cursor.executemany("INSERT INTO books VALUES (?, ?, ?, ?, ?, ?)", books)

    branches = [
        (
            "pride_orig",
            "pride_and_prejudice",
            "Original Chapter 34",
            "Chapter 34",
            "https://storage.googleapis.com/story-alternator-media-qwiklabs-gcp-02-f255a355adec/scene_e94e0ab1.jpg",
            "Elizabeth was sitting by herself, reading Jane's letters again, and finding little in them to console her. She was suddenly disturbed by the sound of the door bell, and her surprise was great on finding it to be Mr. Darcy. He entered the room in a hurried manner, and inquired after her health, imputing his visit to a wish of hearing that she were better.\n\nHe sat down for a few moments, and then getting up, walked about the room. Elizabeth was surprised, but said not a word. After a silence of several minutes, he came towards her in an agitated manner, and thus began:\n\n\"In vain have I struggled. It will not do. My feelings will not be repressed. You must allow me to tell you how ardently I admire and love you.\" Elizabeth's astonishment was beyond expression."
        ),
        (
            "pride_apology",
            "pride_and_prejudice",
            "Darcy's Humble Apology",
            "Chapter 34 Alternate",
            "https://storage.googleapis.com/story-alternator-media-qwiklabs-gcp-02-f255a355adec/scene_e94e0ab1.jpg",
            "Mr. Darcy paused at the doorway, his posture softening as Elizabeth's sharp words hung in the air. Instead of leaving in wounded pride, he turned back to face her with quiet humility.\n\n\"Miss Bennet,\" he said softly, \"I realize now how deeply my pride has blinded me to the distress I have caused. I ask for your patience to let me explain my actions regarding your sister and Mr. Wickham before I take my leave forever.\" Elizabeth looked at him, surprised by the sudden vulnerability in his voice."
        ),
        (
            "gatsby_orig",
            "great_gatsby",
            "Original Chapter 5 (Reunion)",
            "Chapter 5",
            "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?auto=format&fit=crop&w=800&q=80",
            "Gatsby, his hands still in his pockets, was reclining against the mantelpiece in a strained counterfeit of perfect ease. His head leaned back so far that it rested against the face of an extinct mantelpiece clock.\n\n\"We've met before,\" muttered Gatsby. His eyes met Nick's, and a faint smile crossed his face."
        ),
        (
            "frankenstein_orig",
            "frankenstein",
            "Original Summit Encounter",
            "Chapter 10",
            "https://images.unsplash.com/photo-1509198397868-475647b2a1e5?auto=format&fit=crop&w=800&q=80",
            "It was nearly noon when I reached the summit of the Montanvert. I suddenly beheld the figure of a man, advancing towards me with superhuman speed. The stature of the man exceeded that of a man. It was the wretch whom I had created."
        )
    ]

    cursor.executemany("INSERT INTO branches (id, book_id, title, chapter, img, text) VALUES (?, ?, ?, ?, ?, ?)", branches)


def seed_default_providers(cursor):
    """Seed default AI providers into the database."""
    providers = [
        (
            "ollama",
            "Local Ollama",
            "ollama",
            "http://localhost:11434/api/generate",
            None,
            "mistral",
            1,
            10,
            None,
            None,
            None,
            json.dumps(["mistral"]),
        ),
        (
            "openrouter",
            "OpenRouter",
            "openrouter",
            "https://openrouter.ai/api/v1",
            None,
            "mistralai/mistral-7b-instruct",
            0,
            50,
            None,
            None,
            None,
            json.dumps([]),
        ),
        (
            "groq",
            "Groq",
            "groq",
            "https://api.groq.com/openai/v1",
            None,
            "llama3-8b-8192",
            0,
            60,
            None,
            None,
            None,
            json.dumps([]),
        ),
        (
            "fallback",
            "Offline Fallback",
            "fallback",
            "",
            None,
            "rule-based-fallback",
            1,
            999,
            None,
            "connected",
            None,
            json.dumps(["rule-based-fallback"]),
        ),
    ]

    cursor.executemany(
        "INSERT INTO ai_providers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        providers,
    )


# --- Provider CRUD ---

def get_providers() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM ai_providers ORDER BY priority ASC, name ASC"
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_provider_by_id(provider_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM ai_providers WHERE id = ?", (provider_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def upsert_provider(provider: Dict[str, Any]) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO ai_providers (id, name, type, base_url, api_key, default_model, is_enabled, priority, last_tested_at, last_test_status, last_test_error, available_models)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name,
            type=excluded.type,
            base_url=excluded.base_url,
            api_key=excluded.api_key,
            default_model=excluded.default_model,
            is_enabled=excluded.is_enabled,
            priority=excluded.priority,
            last_tested_at=excluded.last_tested_at,
            last_test_status=excluded.last_test_status,
            last_test_error=excluded.last_test_error,
            available_models=excluded.available_models
        """,
        (
            provider.get("id"),
            provider.get("name"),
            provider.get("type"),
            provider.get("base_url"),
            provider.get("api_key"),
            provider.get("default_model"),
            1 if provider.get("is_enabled") else 0,
            provider.get("priority", 100),
            provider.get("last_tested_at"),
            provider.get("last_test_status"),
            provider.get("last_test_error"),
            provider.get("available_models"),
        ),
    )
    conn.commit()
    conn.close()


def delete_provider(provider_id: str) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM ai_providers WHERE id = ?", (provider_id,))
    deleted = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


def update_provider_test(provider_id: str, status: str, error: Optional[str], models: List[str]) -> None:
    import datetime
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE ai_providers
        SET last_tested_at = ?, last_test_status = ?, last_test_error = ?, available_models = ?
        WHERE id = ?
        """,
        (
            datetime.datetime.utcnow().isoformat(),
            status,
            error,
            json.dumps(models),
            provider_id,
        ),
    )
    conn.commit()
    conn.close()
