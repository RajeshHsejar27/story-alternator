from .context import context_recap
import sqlite3
import uuid
from contextlib import contextmanager

def uid():
    return uuid.uuid4().hex

@contextmanager
def connect(root):
    db = sqlite3.connect(root / "library.sqlite", timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            yield db
    finally:
        db.close()

def initialize(root):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    (root / "sources").mkdir(exist_ok=True, mode=0o700)
    with connect(root) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] > 3:
            raise RuntimeError("A newer application is required for this library.")
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS books(id TEXT PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL,
          source TEXT UNIQUE, kind TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
          last_node TEXT, last_at INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS nodes(id TEXT PRIMARY KEY, book TEXT NOT NULL REFERENCES books ON DELETE CASCADE,
          parent TEXT REFERENCES nodes, pivot INTEGER, title TEXT NOT NULL, archived INTEGER DEFAULT 0, origin TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS children ON nodes(book,parent);
        CREATE TABLE IF NOT EXISTS revisions(node TEXT PRIMARY KEY REFERENCES nodes ON DELETE CASCADE,
          source TEXT NOT NULL UNIQUE, format TEXT NOT NULL, parser_version INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS passages(node TEXT REFERENCES nodes ON DELETE CASCADE, pos INTEGER,
          chapter TEXT NOT NULL, text TEXT NOT NULL, PRIMARY KEY(node,pos));
        CREATE TABLE IF NOT EXISTS reading_activity(sequence INTEGER PRIMARY KEY AUTOINCREMENT,node TEXT UNIQUE REFERENCES nodes ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS positions(node TEXT PRIMARY KEY REFERENCES nodes ON DELETE CASCADE, pos INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS context_blocks(node TEXT REFERENCES nodes ON DELETE CASCADE,
          start INTEGER,end INTEGER,version INTEGER,fingerprint TEXT NOT NULL,evidence TEXT NOT NULL,
          PRIMARY KEY(node,start,end,version));
        CREATE TABLE IF NOT EXISTS analyses(book TEXT NOT NULL REFERENCES books ON DELETE CASCADE,scope TEXT NOT NULL,node TEXT NOT NULL,at INTEGER,version INTEGER NOT NULL,result TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(book,scope,node,at,version));
        CREATE TABLE IF NOT EXISTS recaps(node TEXT REFERENCES nodes ON DELETE CASCADE, pos INTEGER, version INTEGER,
          evidence TEXT NOT NULL, PRIMARY KEY(node,pos,version));
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, kind TEXT NOT NULL, state TEXT NOT NULL,
          payload TEXT NOT NULL, book TEXT REFERENCES books ON DELETE CASCADE, result TEXT, error TEXT);
        CREATE INDEX IF NOT EXISTS job_state ON jobs(state);
        INSERT OR IGNORE INTO revisions(node,source,format,parser_version)
          SELECT n.id,b.source,b.kind,1 FROM books b JOIN nodes n ON n.book=b.id
          WHERE n.origin='source' AND b.source IS NOT NULL;
        PRAGMA user_version=3;
        """)
        db.execute("UPDATE jobs SET state='queued' WHERE state='running' AND kind IN ('import','analysis')")
        db.execute("UPDATE jobs SET state='failed',error='Generation was interrupted. Review before submitting again.' WHERE state='running'")

def path_segments(db, node, at):
    """Return ordered (node, last included passage) pairs for a paragraph-end pivot."""
    segments = []
    while node:
        segments.append((node, at))
        row = db.execute("SELECT parent,pivot FROM nodes WHERE id=?", (node,)).fetchone()
        node, at = row
    return reversed(segments)

def path_rows(db, node, at):
    for owner, stop in path_segments(db, node, at):
        yield from db.execute("SELECT * FROM passages WHERE node=? AND pos<=? ORDER BY pos", (owner, stop))

def recap(db, node, at):
    return context_recap(db,node,at,path_segments(db,node,at))
