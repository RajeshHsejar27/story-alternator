"""Story Alternator web and desktop entry point. The cloud demo remains separate."""
import base64
import hashlib
import json
import os
import secrets
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from library.books import MAX_BYTES, export_epub
from library.store import connect, initialize, path_rows, recap, uid
from library.work import Worker, accept, providers
from library.provider_settings import read as read_provider_settings, save as save_provider_settings

def lock_workspace(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = (root / ".lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise RuntimeError("This library is already open in another service.") from None
    return handle

class Pivot(BaseModel):
    at: int = Field(ge=0)

class Draft(Pivot):
    request_id: UUID
    choice: str = Field(min_length=1,max_length=240)
    provider: str = "manual"
    text: str = Field(default="",max_length=32000)
    allow_remote: bool = False

def require_node(db, book, node, at=None, allow_archived=False):
    row = db.execute("SELECT * FROM nodes WHERE id=? AND book=?", (node,book)).fetchone()
    if not row:
        raise HTTPException(404,"This path does not belong to this book.")
    if row["archived"] and not allow_archived:
        raise HTTPException(410,"This path is archived. Restore it from the path map.")
    if at is not None and not db.execute("SELECT 1 FROM passages WHERE node=? AND pos=?", (node,at)).fetchone():
        raise HTTPException(404,"The passage is missing from this path.")
    return row

def cleanup_sources(root):
    with connect(root) as db:
        keep = {r[0] for r in db.execute("SELECT source FROM revisions")}
        keep.update(json.loads(r[0])["source"] for r in db.execute("SELECT payload FROM jobs WHERE kind='import' AND state IN ('queued','running')"))
    for path in (root / "sources").iterdir():
        if path.name not in keep:
            path.unlink()

from library.location import LibraryLocation

class AnalysisRequest(BaseModel):
    scope: str = "full"
    node: str
    at: int = Field(ge=0)

class AlternationRequest(BaseModel):
    request_id: UUID
    node: str
    at: int = Field(ge=0)
    premise: str = Field(min_length=8,max_length=1600)
    outline: str = Field(min_length=20,max_length=12000)
    provider: str = "ollama"
    allow_remote: bool = False

class OutlineRequest(BaseModel):
    request_id: UUID
    node: str
    at: int = Field(ge=0)
    premise: str = Field(min_length=8,max_length=1600)
    provider: str = "ollama"
    allow_remote: bool = False

class LocationRequest(BaseModel):
    directory: str = Field(min_length=1,max_length=4096)

class ProviderSettingsRequest(BaseModel):
    api_key: str | None = Field(default=None,max_length=4096)
    model: str | None = Field(default=None,min_length=1,max_length=200)
    remove_key: bool = False

def create_app(root=None, static=None):
    location = LibraryLocation(root)
    root = location.active
    static = Path(static or os.getenv("STORY_STATIC") or Path(__file__).resolve().parents[1]/"frontend-react/dist").resolve()
    worker = Worker(root)
    @asynccontextmanager
    async def lifespan(_):
        with lock_workspace(root):
            initialize(root)
            cleanup_sources(root)
            worker.thread.start()
            try:
                yield
            finally:
                worker.stop.set()
                worker.wake.set()
                worker.thread.join(timeout=5)
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    token = os.getenv("STORY_DESKTOP_TOKEN")
    password = os.getenv("STORY_WEB_PASSWORD")
    if os.getenv("STORY_HOSTED") and not password and not token:
        raise RuntimeError("Set STORY_WEB_PASSWORD before starting the hosted library.")
    allowed = {"localhost","127.0.0.1","[::1]"}
    if os.getenv("STORY_WEB_HOST") and password:
        allowed.add(os.environ["STORY_WEB_HOST"].lower())

    @app.middleware("http")
    async def guard(request, next_call):
        host = request.headers.get("host","").lower()
        if host.split(":")[0] not in allowed and not host.startswith("[::1]:") and host != "[::1]":
            return Response(status_code=403)
        length = request.headers.get("content-length")
        if length and (not length.isdecimal() or int(length) > MAX_BYTES+65536):
            return JSONResponse({"detail":"Request exceeds the 16 MiB file limit."},status_code=413)
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc.lower() != host:
            return Response(status_code=403)
        if token and not secrets.compare_digest(request.headers.get("x-story-token","").encode(),token.encode()):
            return Response(status_code=403)
        if password and not token:
            expected = "Basic "+base64.b64encode(("reader:"+password).encode()).decode()
            if not secrets.compare_digest(request.headers.get("authorization","").encode(),expected.encode()):
                return Response(status_code=401,headers={"WWW-Authenticate":'Basic realm="Story Alternator"'})
        response = await next_call(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/v1/health")
    def health():
        return {"ready":worker.thread.is_alive(),"desktop":bool(token),"api_version":12}

    @app.get("/api/v1/storage")
    def storage():
        pending = None if location.fixed else location.selected()
        return {"active":str(root),"next":str(pending) if pending and pending!=root else None,
                "picker":("desktop" if token and not location.fixed else "local" if location.picker() else None)}

    @app.post("/api/v1/storage/choose")
    def choose_storage(request:Request, selection:LocationRequest|None=None):
        try:
            if token and selection:
                location.choose(selection.directory)
            elif not token and not selection and location.picker() and request.client and request.client.host in ("127.0.0.1","::1") and request.headers.get("origin"):
                location.pick_local()
            else:
                raise HTTPException(403,"Folder selection is available on the library owner’s device.")
        except (OSError, ValueError) as exc:
            raise HTTPException(422,str(exc)) from exc
        return storage()

    @app.get("/api/v1/alterations")
    def alterations():
        with connect(root) as db:
            return [dict(r) for r in db.execute("""SELECT n.id,n.book,n.title,n.pivot,b.title book_title,
              coalesce(p.pos,0) saved,n.origin FROM nodes n JOIN books b ON b.id=n.book
              LEFT JOIN positions p ON p.node=n.id LEFT JOIN reading_activity a ON a.node=n.id
              WHERE n.parent IS NOT NULL AND n.archived=0 ORDER BY a.sequence DESC,n.rowid DESC""")]

    @app.get("/api/v1/books/{book}/analysis")
    def book_analysis(book:str,scope:str="full",node:str="",at:int=0,provider:str="local",allow_remote:bool=False):
        if scope not in ("full","progress"):raise HTTPException(422,"Choose whole book or story so far.")
        if provider!="local" and provider not in providers(root):raise HTTPException(422,"The selected analysis provider is unavailable. Configure it in Settings first.")
        if provider in ("openrouter","groq") and not allow_remote:raise HTTPException(422,"Confirm sending book text to the selected remote AI provider.")
        with connect(root) as db:
            book_row=db.execute("SELECT id FROM books WHERE id=?",(book,)).fetchone()
            if not book_row:raise HTTPException(404,"Book unavailable.")
            selected=node or db.execute("SELECT id FROM nodes WHERE book=? AND parent IS NULL AND origin='source' ORDER BY rowid DESC LIMIT 1",(book,)).fetchone()[0]
            require_node(db,book,selected,at if scope=="progress" else None)
            cached=db.execute("SELECT result FROM analyses WHERE book=? AND scope=? AND node=? AND at IS ? AND version=1",(book,scope,selected,at if scope=="progress" else None)).fetchone()
            if cached and (provider=="local" or json.loads(cached[0]).get("provider_id")==provider):return {"state":"ready","result":json.loads(cached[0])}
            running=db.execute("SELECT * FROM jobs WHERE kind='analysis' AND book=? AND state IN ('queued','running') AND json_extract(payload,'$.scope')=? AND json_extract(payload,'$.node')=? AND json_extract(payload,'$.provider')=? AND json_extract(payload,'$.at') IS ?",(book,scope,selected,provider,at if scope=="progress" else None)).fetchone()
            if running:return {"state":running["state"],"job":running["id"]}
            key=uid();payload=json.dumps(dict(book=book,scope=scope,node=selected,at=at if scope=="progress" else None,provider=provider))
            db.execute("INSERT INTO jobs(id,kind,state,payload,book) VALUES(?,'analysis','queued',?,?)",(key,payload,book))
        worker.wake.set()
        return {"state":"queued","job":key}

    @app.get("/api/v1/books")
    def books():
        with connect(root) as db:
            return [dict(r) for r in db.execute("""SELECT id,title,author,kind,last_node,last_at,
              (SELECT count(*) FROM nodes WHERE book=books.id AND parent IS NOT NULL AND archived=0) AS branches FROM books ORDER BY (SELECT max(sequence) FROM reading_activity a JOIN nodes n ON n.id=a.node WHERE n.book=books.id) DESC,created DESC,rowid DESC""")]

    @app.post("/api/v1/imports",status_code=202)
    def upload(file: UploadFile=File(...), title: str=Form("",max_length=240), author: str=Form("",max_length=240), revision_of:str=Form(""), opening:int=Form(0,ge=0)):
        name = Path(file.filename or "Untitled")
        kind = name.suffix.lower()
        if kind not in (".txt",".epub"):
            raise HTTPException(415,"Choose a TXT or reflowable EPUB file.")
        job = uid()
        temp = root/"sources"/(job+".part")
        digest = hashlib.sha256()
        size = 0
        try:
            with temp.open("xb") as out:
                while data := file.file.read(65536):
                    size += len(data)
                    if size > MAX_BYTES:
                        raise HTTPException(413,"Files must be 16 MiB or smaller.")
                    digest.update(data)
                    out.write(data)
                out.flush()
                os.fsync(out.fileno())
            source = digest.hexdigest()
            with connect(root) as db:
                db.execute("BEGIN IMMEDIATE")
                if revision_of and not db.execute("SELECT 1 FROM books WHERE id=?", (revision_of,)).fetchone():
                    raise HTTPException(404,"Book for revision unavailable.")
                temp.replace(root/"sources"/source)
                payload = dict(title=title.strip() or name.stem[:240],author=author.strip() or "Unknown author",source=source,kind=kind,revision_of=revision_of,opening=opening)
                db.execute("INSERT INTO jobs(id,kind,state,payload,book) VALUES(?,'import','queued',?,?)",(job,json.dumps(payload),revision_of or None))
        except OSError as exc:
            raise HTTPException(507,"Could not store the source file. Check library storage.") from exc
        finally:
            temp.unlink(missing_ok=True)
        worker.wake.set()
        return {"id":job}

    @app.get("/api/v1/jobs")
    def pending():
        with connect(root) as db:
            return [dict(r) for r in db.execute("""SELECT id,kind,state,book,json_extract(payload,'$.choice') AS choice,
              json_extract(payload,'$.title') AS title FROM jobs WHERE state IN ('queued','running','failed')
              OR (kind IN ('draft','alternation','analysis') AND state='ready') ORDER BY rowid DESC LIMIT 100""")]

    @app.get("/api/v1/jobs/{job}")
    def job_status(job: str):
        with connect(root) as db:
            r = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
            if not r:
                raise HTTPException(404,"Job unavailable.")
            payload = json.loads(r["payload"])
            return dict(id=job,kind=r["kind"],state=r["state"],error=r["error"],result=json.loads(r["result"] or "null"),
                        book=r["book"],node=payload.get("node"),at=payload.get("at"),choice=payload.get("choice"),provider=payload.get("provider"),scope=payload.get("scope"),premise=payload.get("premise"),outline=payload.get("outline"))

    @app.post("/api/v1/jobs/{job}/retry")
    def retry(job:str,allow_remote:bool=False):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM jobs WHERE id=? AND kind='draft'", (job,)).fetchone()
            if not row or row["state"]!="failed":
                raise HTTPException(409,"Only a failed draft can be retried.")
            p=json.loads(row["payload"])
            require_node(db,p["book"],p["node"],p["at"])
            if p["provider"] not in ("manual","ollama") and not allow_remote:
                raise HTTPException(422,"Confirm another request to the selected remote provider.")
            db.execute("UPDATE jobs SET state='queued',error=NULL WHERE id=?", (job,))
        worker.wake.set()
        return {"id":job}

    @app.delete("/api/v1/jobs/{job}")
    def cancel(job:str):
        with connect(root) as db:
            db.execute("UPDATE jobs SET state='cancelled',result=NULL WHERE id=? AND state IN ('queued','running','ready','failed') AND state!='accepted'", (job,))
        return {"id":job}

    @app.get("/api/v1/books/{book}/nodes")
    def nodes(book:str):
        with connect(root) as db:
            return [dict(r) for r in db.execute("""SELECT nodes.*,coalesce(positions.pos,0) AS saved FROM nodes
              LEFT JOIN positions ON positions.node=nodes.id WHERE book=? ORDER BY nodes.rowid""",(book,))]

    @app.get("/api/v1/books/{book}/nodes/{node}")
    def passage(book:str,node:str,at:int=0):
        with connect(root) as db:
            require_node(db,book,node,at)
            r = db.execute("SELECT * FROM passages WHERE node=? AND pos=?", (node,at)).fetchone()
            count = db.execute("SELECT max(pos)+1 FROM passages WHERE node=?", (node,)).fetchone()[0]
            return dict(**r,count=count)

    @app.get("/api/v1/books/{book}/nodes/{node}/chapters")
    def chapters(book:str,node:str):
        with connect(root) as db:
            require_node(db,book,node)
            return [dict(r) for r in db.execute("""SELECT chapter,pos FROM (SELECT chapter,pos,lag(chapter)
                OVER(ORDER BY pos) AS previous FROM passages WHERE node=?) WHERE previous IS NULL OR previous!=chapter""",(node,))]

    @app.put("/api/v1/books/{book}/nodes/{node}/position")
    def position(book:str,node:str,p:Pivot):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            require_node(db,book,node,p.at)
            db.execute("INSERT OR REPLACE INTO positions VALUES(?,?)",(node,p.at))
            db.execute("UPDATE books SET last_node=?,last_at=? WHERE id=?",(node,p.at,book))
            db.execute("INSERT OR REPLACE INTO reading_activity(node) VALUES(?)",(node,))
        return {"at":p.at}

    @app.get("/api/v1/books/{book}/nodes/{node}/recap")
    def summary(book:str,node:str,at:int):
        with connect(root) as db:
            require_node(db,book,node,at)
            return recap(db,node,at)

    @app.get("/api/v1/books/{book}/nodes/{node}/choices")
    def choices(book:str,node:str,at:int):
        with connect(root) as db:
            require_node(db,book,node,at)
            evidence = recap(db,node,at)
            if not evidence:
                return []
            event = evidence[-1]["text"]
            if len(event)>90:
                event=event[:87].rsplit(" ",1)[0]+"…"
            return [f'Interrupt the moment “{event}” with an unexpected visitor.',
                    f'Retell “{event}” from another character’s point of view.',
                    f'Let “{event}” lead to the opposite outcome.']

    @app.get("/api/v1/providers")
    def registry():
        saved=read_provider_settings(root)
        return [dict(id=k,name=p.config.name,model=p.config.default_model,remote=k!="ollama",
          configured=bool(p.config.api_key) if k!="ollama" else True,
          saved_key=bool(saved.get(k,{}).get("api_key"))) for k,p in providers(root).items()]

    @app.put("/api/v1/providers/{key}/settings")
    def set_provider(key:str,request:ProviderSettingsRequest):
        if key not in ("openrouter","groq"):
            raise HTTPException(422,"Choose a remote provider.")
        api_key=request.api_key.strip() if request.api_key is not None else None
        if api_key is not None and not api_key and not request.remove_key:
            raise HTTPException(422,"Enter an API key.")
        if request.model is not None and not request.model.strip():
            raise HTTPException(422,"Choose a model.")
        save_provider_settings(root,key,api_key,request.model.strip() if request.model else None,request.remove_key)
        engine=providers(root)[key]
        return {"id":key,"model":engine.config.default_model,"configured":bool(engine.config.api_key),
                "saved_key":bool(read_provider_settings(root).get(key,{}).get("api_key"))}

    @app.post("/api/v1/providers/{key}/test")
    async def test_provider(key:str):
        engine = providers(root).get(key)
        if not engine:
            raise HTTPException(404,"Provider unavailable.")
        result = await engine.validate_connection()
        models=result.get("models",[])
        model_ok=not models or engine.config.default_model in models or (key=="ollama" and any(m.split(":")[0]==engine.config.default_model for m in models))
        return {"valid":result["valid"] and model_ok,"models":models,
                "error":(("Model '"+str(engine.config.default_model)+"' is not installed. Run `ollama pull "+str(engine.config.default_model)+"`." if key=="ollama" else "Selected model is not available from "+engine.config.name+". Choose another discovered model.") if result["valid"] and not model_ok else result.get("error"))}

    @app.get("/api/v1/providers/{key}/models")
    async def discover_provider_models(key:str):
        if key not in ("openrouter","groq"):
            raise HTTPException(404,"Model discovery is unavailable for this provider.")
        engine=providers(root)[key]
        if not engine.config.api_key:
            raise HTTPException(422,"Save an API key before discovering models.")
        result=await engine.validate_connection()
        if not result["valid"]:
            raise HTTPException(502,result.get("error") or "Unable to load models from the provider.")
        return {"models":result.get("models",[])}

    @app.post("/api/v1/books/{book}/alternations",status_code=202)
    def alternation(book:str,request:AlternationRequest):
        if request.provider not in providers(root):raise HTTPException(422,"Choose a configured AI provider.")
        if request.provider not in ("ollama",) and not request.allow_remote:
            raise HTTPException(422,"Confirm sending the source context to this remote provider.")
        key=request.request_id.hex
        payload=dict(request.model_dump(exclude={"request_id"}),book=book)
        serialized=json.dumps(payload)
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            require_node(db,book,request.node,request.at)
            graph=db.execute("SELECT result FROM analyses WHERE book=? AND scope=? AND node=? AND at IS ? AND version=1",(book,"progress",request.node,request.at)).fetchone()
            if not graph:
                graph=db.execute("SELECT result FROM analyses WHERE book=? AND scope='full' AND node=? AND version=1 ORDER BY created DESC LIMIT 1",(book,request.node)).fetchone()
            if not graph:
                raise HTTPException(409,"Analyze this book before generating an alternate story.")
            db.execute("INSERT OR IGNORE INTO jobs(id,kind,state,payload,book) VALUES(?,'alternation','queued',?,?)",(key,serialized,book))
            if db.execute("SELECT payload FROM jobs WHERE id=?",(key,)).fetchone()[0]!=serialized:
                raise HTTPException(409,"Request ID was already used.")
        worker.wake.set()
        return {"id":key}

    @app.post("/api/v1/books/{book}/outline-suggestions",status_code=202)
    def outline_suggestion(book:str,request:OutlineRequest):
        if request.provider not in providers(root):raise HTTPException(422,"Choose a configured AI provider.")
        if request.provider in ("openrouter","groq") and not request.allow_remote:
            raise HTTPException(422,"Confirm sending book text to the selected remote AI provider.")
        key=request.request_id.hex
        payload=dict(request.model_dump(exclude={"request_id"}),book=book)
        serialized=json.dumps(payload)
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            require_node(db,book,request.node,request.at)
            graph=db.execute("SELECT 1 FROM analyses WHERE book=? AND node=? AND version=1 AND (scope='full' OR (scope='progress' AND at>=?)) LIMIT 1",(book,request.node,request.at)).fetchone()
            if not graph:raise HTTPException(409,"Analyze this book before requesting an outline.")
            db.execute("INSERT OR IGNORE INTO jobs(id,kind,state,payload,book) VALUES(?,'outline','queued',?,?)",(key,serialized,book))
            if db.execute("SELECT payload FROM jobs WHERE id=?",(key,)).fetchone()[0]!=serialized:raise HTTPException(409,"Request ID was already used.")
        worker.wake.set()
        return {"id":key}

    @app.post("/api/v1/jobs/{job}/accept-alternation")
    def accept_alternation(job:str):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM jobs WHERE id=? AND kind='alternation' AND state IN ('ready','accepted')",(job,)).fetchone()
            if not row:raise HTTPException(409,"Completed story is unavailable.")
            result=json.loads(row["result"])
            if row["state"]=="accepted":return result
            parent=result["node"]; book=result["book"]
            node=uid()
            from library.books import paragraphs
            text=result["text"]
            db.execute("INSERT INTO nodes(id,book,parent,pivot,title,origin) VALUES(?,?,?,?,?,'AI Alternator')",(node,book,parent,result["at"],result["title"]))
            db.executemany("INSERT INTO passages VALUES(?,?,?,?)",((node,i,result["title"],value) for i,value in enumerate(paragraphs(text))))
            result["node"]=node
            db.execute("UPDATE jobs SET state='accepted',result=? WHERE id=?",(json.dumps(result),job))
            return result

    @app.post("/api/v1/books/{book}/nodes/{node}/drafts",status_code=202)
    def draft(book:str,node:str,p:Draft):
        if not p.choice.strip() or (p.provider=="manual" and not p.text.strip()):
            raise HTTPException(422,"Enter a choice and continuation.")
        if p.provider!="manual" and p.provider not in providers(root):
            raise HTTPException(422,"Select a configured provider.")
        if p.provider not in ("manual","ollama") and not p.allow_remote:
            raise HTTPException(422,"Confirm sending this path’s context to the selected provider.")
        key = p.request_id.hex
        payload = json.dumps(dict(**p.model_dump(exclude={"request_id"}),book=book,node=node))
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            require_node(db,book,node,p.at)
            db.execute("INSERT OR IGNORE INTO jobs(id,kind,state,payload,book) VALUES(?,'draft','queued',?,?)",(key,payload,book))
            if db.execute("SELECT payload FROM jobs WHERE id=?", (key,)).fetchone()[0]!=payload:
                raise HTTPException(409,"Request ID already used for another choice.")
        worker.wake.set()
        return {"id":key}

    @app.post("/api/v1/jobs/{job}/accept")
    def commit(job:str):
        with connect(root) as db:
            try:
                return accept(db,job)
            except ValueError as exc:
                raise HTTPException(409,str(exc)) from exc

    @app.put("/api/v1/books/{book}/nodes/{node}/archive")
    def archive(book:str,node:str,archived:bool):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            row = require_node(db,book,node,allow_archived=True)
            if not row["parent"]:
                raise HTTPException(409,"Keep the original available in your library.")
            require_node(db,book,row["parent"])
            db.execute("""WITH RECURSIVE subtree(id) AS (SELECT ? UNION ALL SELECT n.id FROM nodes n
              JOIN subtree s ON n.parent=s.id) UPDATE nodes SET archived=? WHERE id IN (SELECT id FROM subtree)""",(node,int(archived)))
            if archived:
                db.execute("""UPDATE books SET last_node=?,last_at=? WHERE id=? AND last_node IN
                    (SELECT id FROM nodes WHERE archived=1)""",(row["parent"],row["pivot"],book))
        return {"archived":archived}

    @app.get("/api/v1/books/{book}/nodes/{node}/export")
    def export(book:str,node:str):
        with connect(root) as db:
            r = require_node(db,book,node)
            title,author = db.execute("SELECT title,author FROM books WHERE id=?", (book,)).fetchone()
            last = db.execute("SELECT max(pos) FROM passages WHERE node=?", (node,)).fetchone()[0]
            data = export_epub(node, title if not r["parent"] else title+" — "+r["title"], author,path_rows(db,node,last))
        return Response(data,media_type="application/epub+zip",headers={"Content-Disposition":f'attachment; filename="story-{node[:8]}.epub"'})

    @app.delete("/api/v1/books/{book}")
    def remove_book(book:str):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            sources=[r[0] for r in db.execute("SELECT source FROM revisions r JOIN nodes n ON n.id=r.node WHERE n.book=?", (book,))]
            if not db.execute("DELETE FROM books WHERE id=?", (book,)).rowcount:
                raise HTTPException(404,"Book unavailable.")
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            for source in sources:
                if not db.execute("SELECT 1 FROM revisions WHERE source=? UNION ALL SELECT 1 FROM jobs WHERE kind='import' AND state IN ('queued','running') AND json_extract(payload,'$.source')=?", (source,source)).fetchone():
                    (root/"sources"/source).unlink(missing_ok=True)
        return {"deleted":book}

    @app.get("/{path:path}")
    def renderer(path:str):
        asset = (static/path).resolve()
        if static in asset.parents and asset.is_file():
            return FileResponse(asset)
        if path.startswith(("api/","assets/")):
            raise HTTPException(404)
        if not (static/"index.html").is_file():
            raise HTTPException(503,"Build frontend-react before starting the library.")
        return FileResponse(static/"index.html")
    return app

app = create_app()

if __name__ == "__main__":
    if os.getenv("STORY_DESKTOP_TOKEN"):
        import signal
        import sys
        from threading import Thread
        def monitor_parent():
            sys.stdin.buffer.read()
            os.kill(os.getpid(), signal.SIGTERM)
        Thread(target=monitor_parent, daemon=True).start()
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", int(os.getenv("STORY_PORT","8000"))))
        print(f"STORY_PORT={sock.getsockname()[1]}",flush=True)
        uvicorn.Server(uvicorn.Config(app,access_log=False)).run(sockets=[sock])
