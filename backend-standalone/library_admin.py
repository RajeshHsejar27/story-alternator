"""Offline library maintenance. Restore always creates a new library directory."""
import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from library.books import paragraphs
from library.store import connect, initialize
from reader_service import lock_workspace

def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()

def backup(root, target):
    if not (root/"library.sqlite").is_file():
        raise ValueError("No existing library at the selected path.")
    with lock_workspace(root), tempfile.TemporaryDirectory(dir=target.parent) as work:
        stage = Path(work)
        with connect(root) as src, sqlite3.connect(stage/"library.sqlite") as dest:
            src.backup(dest)
        files = {"library.sqlite":stage/"library.sqlite"}
        files.update({"sources/"+p.name:p for p in (root/"sources").iterdir() if not p.name.endswith(".part")})
        with ZipFile(stage/"backup.zip","w",ZIP_DEFLATED) as archive:
            for name,path in files.items():
                archive.write(path,name)
            archive.writestr("manifest.json",json.dumps({name:digest(path) for name,path in files.items()}))
        (stage/"backup.zip").chmod(0o600)
        os.link(stage/"backup.zip",target)

def restore(archive, target):
    if target.exists():
        raise ValueError("Choose a new destination directory.")
    with tempfile.TemporaryDirectory(dir=target.parent) as temp, ZipFile(archive) as z:
        stage = Path(temp)/"restored"
        (stage/"sources").mkdir(parents=True,mode=0o700)
        manifest = json.loads(z.read("manifest.json"))
        if "library.sqlite" not in manifest:
            raise ValueError("Backup has no database.")
        for name,checksum in manifest.items():
            if name!="library.sqlite" and not re.fullmatch(r"sources/[0-9a-f]{64}",name):
                raise ValueError("Unexpected file in backup.")
            path = stage/name
            with z.open(name) as src, path.open("xb") as dest:
                shutil.copyfileobj(src,dest)
            if digest(path)!=checksum:
                raise ValueError("Backup checksum mismatch.")
        with connect(stage) as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Backup failed integrity checks.")
        stage.rename(target)

def migrate(root, source):
    with lock_workspace(root):
        initialize(root)
        src = sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)
        src.row_factory = sqlite3.Row
        try:
            with connect(root) as db:
                for book in src.execute("SELECT id,title,author FROM books"):
                    key = hashlib.sha256(("legacy-book:"+book["id"]).encode()).hexdigest()[:32]
                    branches = src.execute("SELECT id,title,chapter,text FROM branches WHERE book_id=? ORDER BY rowid",(book["id"],)).fetchall()
                    if not branches or db.execute("SELECT 1 FROM books WHERE id=?", (key,)).fetchone():
                        continue
                    db.execute("INSERT INTO books(id,title,author,kind) VALUES(?,?,?,'legacy')",(key,book["title"],book["author"]))
                    for branch in branches:
                        node = hashlib.sha256(("legacy-node:"+branch["id"]).encode()).hexdigest()[:32]
                        db.execute("INSERT INTO nodes(id,book,title,origin) VALUES(?,?,?,'Legacy excerpt')",(node,key,branch["title"]))
                        db.executemany("INSERT INTO passages VALUES(?,?,?,?)",((node,i,branch["chapter"],p) for i,p in enumerate(paragraphs(branch["text"]))))
                        if not db.execute("SELECT 1 FROM passages WHERE node=?", (node,)).fetchone():
                            db.execute("INSERT INTO passages VALUES(?,0,?,'')",(node,branch["chapter"]))
                        db.execute("UPDATE books SET last_node=coalesce(last_node,?) WHERE id=?",(node,key))
        finally:
            src.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["backup","restore","migrate"])
    parser.add_argument("library",type=Path,help="Library directory (new destination for restore)")
    parser.add_argument("file",type=Path,help="Backup ZIP or legacy SQLite file")
    args=parser.parse_args()
    if args.command=="backup":
        backup(args.library,args.file)
    elif args.command=="restore":
        restore(args.file,args.library)
    else:
        migrate(args.library,args.file)
