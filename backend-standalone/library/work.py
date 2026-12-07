import asyncio
import json
import logging
import os
from threading import Event, Thread
from itertools import islice
from .books import parse, paragraphs
from .analysis import local_analysis
from .store import connect, uid, recap, path_segments
from .provider_settings import read as read_provider_settings
from providers.base import ProviderConfig
from providers.ollama import OllamaProvider
from providers.openrouter import OpenRouterProvider
from providers.groq import GroqProvider

def providers(root):
    saved = read_provider_settings(root)
    specs = [
        (OllamaProvider, "ollama", "Local Ollama", "http://127.0.0.1:11434/api/generate", "mistral", None),
        (OpenRouterProvider, "openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini", "OPENROUTER_API_KEY"),
        (GroqProvider, "groq", "Groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "GROQ_API_KEY"),
    ]
    return {key: cls(ProviderConfig(key,name,key,url,
              saved.get(key, {}).get("api_key") or (os.getenv(secret) if secret else None),
              saved.get(key, {}).get("model") or os.getenv(key.upper()+"_MODEL",model)))
              for cls,key,name,url,model,secret in specs}

def generate(root, payload, job, shutdown):
    with connect(root) as db:
        node, at = payload["node"], payload["at"]
        evidence = recap(db,node,at)
        tail, budget = [], 10000
        for owner, stop in reversed(list(path_segments(db,node,at))):
            for row in db.execute("SELECT text FROM passages WHERE node=? AND pos<=? ORDER BY pos DESC", (owner,stop)):
                tail.append(row[0][-budget:])
                budget -= len(tail[-1])
                if budget == 0:
                    break
            if budget == 0:
                break
        title = db.execute("SELECT title FROM books WHERE id=?", (payload["book"],)).fetchone()[0]
    if payload["provider"] == "manual":
        return dict(text=payload["text"], provider="Reader", model="manual")
    engine = providers(root).get(payload["provider"])
    if not engine:
        raise ValueError("The selected provider is unavailable.")
    prompt = ("Story so far:\n" + "\n".join(e["text"] for e in evidence) +
              "\nLatest passages:\n" + "\n".join(reversed(tail)) +
              "\nContinue from this exact point using the reader’s choice:\n" + payload["choice"])
    async def request():
        task = asyncio.create_task(engine.generate(prompt,title))
        try:
            while not task.done():
                await asyncio.wait({task},timeout=0.5)
                if shutdown.is_set():
                    raise ValueError("Generation was interrupted. Review the choice before retrying.")
                with connect(root) as db:
                    state=db.execute("SELECT state FROM jobs WHERE id=?", (job,)).fetchone()
                    if not state or state[0]!="running":
                        raise ValueError("Draft cancelled.")
            return task.result()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    result = asyncio.run(request())
    if result.error or not result.text.strip():
        raise ValueError("The provider could not complete this draft. Check the model and connection.")
    return dict(text=result.text[:32000], provider=result.provider, model=result.model)

class Worker:
    def __init__(self, root):
        self.root = root
        self.stop = Event()
        self.wake = Event()
        self.thread = Thread(target=self.run, name="library-worker", daemon=True)

    def run(self):
        while not self.stop.is_set():
            with connect(self.root) as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
                if row:
                    db.execute("UPDATE jobs SET state='running' WHERE id=?", (row["id"],))
            if row is None:
                self.wake.wait(1)
                self.wake.clear()
                continue
            try:
                payload = json.loads(row["payload"])
                if row["kind"] == "import":
                    self.import_book(row["id"], payload)
                elif row["kind"]=="analysis":
                    result=local_analysis_for_job(self.root,payload,row["id"],self.stop)
                    with connect(self.root) as db:
                        db.execute("INSERT OR REPLACE INTO analyses(book,scope,node,at,version,result) VALUES(?,?,?,?,1,?)",
                                   (payload["book"],payload["scope"],payload["node"],payload.get("at"),json.dumps(result)))
                        db.execute("UPDATE jobs SET state='ready',result=? WHERE id=? AND state='running'",(json.dumps(result),row["id"]))
                elif row["kind"]=="alternation":
                    result=generate_alternation(self.root,payload,row["id"],self.stop)
                    with connect(self.root) as db:
                        db.execute("UPDATE jobs SET state='ready',result=? WHERE id=? AND state='running'",(json.dumps(result),row["id"]))
                elif row["kind"]=="outline":
                    result=suggest_outline(self.root,payload,row["id"],self.stop)
                    with connect(self.root) as db:
                        db.execute("UPDATE jobs SET state='ready',result=? WHERE id=? AND state='running'",(json.dumps(result),row["id"]))
                else:
                    result = generate(self.root, payload, row["id"], self.stop)
                    with connect(self.root) as db:
                        db.execute("UPDATE jobs SET state='ready',result=? WHERE id=? AND state='running'", (json.dumps(result),row["id"]))
            except Exception as exc:
                logging.getLogger(__name__).warning("Library job %s (%s) ended with %s", row["id"], row["kind"], type(exc).__name__)
                message = str(exc) if isinstance(exc, ValueError) else "Unable to finish. Check file integrity and available storage."
                with connect(self.root) as db:
                    db.execute("UPDATE jobs SET state='failed',error=? WHERE id=? AND state='running'", (message,row["id"]))

    def import_book(self, job, payload):
        path = self.root / "sources" / payload["source"]
        sections = list(islice(parse(path,payload["kind"]), 50001))
        if len(sections)>50000:
            raise ValueError("Book exceeds the limit of 50,000 passages.")
        if not sections:
            raise ValueError("No readable passages were found.")
        with connect(self.root) as db:
            db.execute("BEGIN IMMEDIATE")
            state = db.execute("SELECT state FROM jobs WHERE id=?", (job,)).fetchone()
            if not state or state[0] != "running":
                return
            existing = db.execute("SELECT n.book FROM revisions r JOIN nodes n ON n.id=r.node WHERE r.source=?", (payload["source"],)).fetchone()
            target = payload.get("revision_of")
            if existing:
                book = existing[0]
                if target and target != book:
                    raise ValueError("This source file belongs to another library entry.")
            else:
                book = target or uid()
                node = uid()
                if target:
                    if not db.execute("SELECT 1 FROM books WHERE id=?", (book,)).fetchone():
                        raise ValueError("The book to revise is unavailable.")
                else:
                    db.execute("INSERT INTO books(id,title,author,source,kind) VALUES(?,?,?,?,?)",
                               (book,payload["title"],payload["author"],payload["source"],payload["kind"]))
                db.execute("INSERT INTO nodes(id,book,title,origin) VALUES(?,?,?,?)",
                           (node,book,("Revised text · "+payload["title"]) if target else "Original text","source"))
                db.execute("INSERT INTO revisions VALUES(?,?,?,1)",(node,payload["source"],payload["kind"]))
                db.executemany("INSERT INTO passages VALUES(?,?,?,?)", ((node,i,c,t) for i,(c,t) in enumerate(sections)))
                db.execute("UPDATE books SET last_node=?,last_at=? WHERE id=?", (node,min(payload.get("opening",0),len(sections)-1),book))
            db.execute("UPDATE jobs SET state='ready',book=?,result=? WHERE id=?", (book,json.dumps(dict(book=book)),job))

def accept(db, job):
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT * FROM jobs WHERE id=? AND kind='draft'", (job,)).fetchone()
    if not row or row["state"] not in ("ready","accepted"):
        raise ValueError("The draft is unavailable.")
    result = json.loads(row["result"])
    if row["state"] == "accepted":
        return result
    p = json.loads(row["payload"])
    if db.execute("SELECT archived FROM nodes WHERE id=?", (p["node"],)).fetchone()[0]:
        raise ValueError("Restore the parent path before accepting.")
    node = uid()
    db.execute("INSERT INTO nodes(id,book,parent,pivot,title,origin) VALUES(?,?,?,?,?,?)",
               (node,p["book"],p["node"],p["at"],p["choice"],result["provider"]))
    db.executemany("INSERT INTO passages VALUES(?,?,?,?)", ((node,i,p["choice"],t) for i,t in enumerate(paragraphs(result["text"]))))
    result.update(node=node,book=p["book"])
    db.execute("UPDATE jobs SET state='accepted',result=? WHERE id=?", (json.dumps(result),job))
    return result


def local_analysis_for_job(root,payload,job,shutdown):
    with connect(root) as db:
        fallback=local_analysis(db,payload["book"],payload["scope"],payload.get("at"))
        title=db.execute("SELECT title FROM books WHERE id=?",(payload["book"],)).fetchone()[0]
        source=db.execute("SELECT chapter,text FROM passages WHERE node=(SELECT id FROM nodes WHERE book=? AND parent IS NULL AND origin='source' ORDER BY rowid DESC LIMIT 1) AND pos<=? ORDER BY pos",
                          (payload["book"],payload.get("at") if payload["scope"]=="progress" else 50000)).fetchall()
    provider=payload.get("provider","local")
    if provider=="local":return fallback
    engine=providers(root).get(provider)
    if not engine:raise ValueError("The selected AI provider is unavailable. Configure it in Settings and try again.")
    anchors=[dict(id=s["id"],at=s["at"],chapter=s["chapter"],text=s["summary"]) for s in fallback["scenes"]]
    # A small, evenly-spaced sample keeps local CPU models responsive while
    # still covering the full requested scope. Candidate anchors preserve
    # precise links back to the source passages.
    sample_step=max(1,len(source)//16)
    context=[dict(chapter=row["chapter"],text=row["text"][:520]) for index,row in enumerate(source) if index%sample_step==0][:16]
    prompt=("Analyze this book and return compact, valid JSON only (no markdown) with keys summary, characters, scenes. "
      "Use only the supplied candidate scene anchors; each scene must preserve its candidate id and at value exactly. "
      "Select the 5 to 6 most important scenes in reading order. Each scene needs a short title, one-sentence summary, and characters (string arrays). "
      "Identify recurring named characters, not ordinary capitalized words. Do not reveal passages outside the supplied reading scope.\n"
      +json.dumps(dict(scope=payload["scope"],story_context=context,candidates=anchors),ensure_ascii=False))
    async def request():
        task=asyncio.create_task(engine.generate(prompt,title,max_tokens=900))
        try:
            while not task.done():
                await asyncio.wait({task},timeout=.5)
                if shutdown.is_set():raise ValueError("Analysis was interrupted. Retry when ready.")
                with connect(root) as db:
                    state=db.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()
                    if not state or state[0]!="running":raise ValueError("Analysis was cancelled.")
            return task.result()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    result=asyncio.run(request())
    if result.error or not result.text.strip():raise ValueError("AI story analysis failed: "+(result.error or "The model returned an empty response."))
    try:
        raw=result.text.strip()
        if raw.startswith("```"):
            raw=raw.split("\n",1)[1].rsplit("```",1)[0]
        data=json.loads(raw)
        allowed={s["id"]:s for s in fallback["scenes"]}
        scenes=[]
        for item in data.get("scenes",[])[:8]:
            source=allowed.get(item.get("id"))
            if not source or item.get("at")!=source["at"]:continue
            scenes.append(dict(id=source["id"],at=source["at"],chapter=source["chapter"],
              title=str(item.get("title") or source["title"])[:100],
              summary=str(item.get("summary") or source["summary"])[:500],
              characters=[str(c)[:80] for c in item.get("characters",[])[:6]],order=len(scenes)))
        if not scenes or not data.get("summary"):raise ValueError("Missing summary or validated scene anchors.")
        characters=list(dict.fromkeys(str(c)[:80] for c in data.get("characters",[])[:24]))
        for s in scenes:
            for c in s["characters"]:
                if c not in characters:characters.append(c)
        return dict(version=1,scope=payload["scope"],summary=str(data["summary"])[:4000],characters=characters[:24],
          scenes=scenes,links=[dict(source=scenes[i]["id"],target=scenes[i+1]["id"],kind="follows") for i in range(len(scenes)-1)],
          generated_by=f"{result.provider} · {result.model}",provider_id=provider)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        raise ValueError("AI story analysis returned invalid scene data. Retry or choose another model.") from exc


def suggest_outline(root,payload,job,shutdown):
    with connect(root) as db:
        title=db.execute("SELECT title FROM books WHERE id=?",(payload["book"],)).fetchone()[0]
        analysis=db.execute("SELECT result FROM analyses WHERE book=? AND node=? AND version=1 AND (scope='full' OR (scope='progress' AND at>=?)) ORDER BY scope='full' DESC,created DESC LIMIT 1",(payload["book"],payload["node"],payload["at"])).fetchone()
        context=analysis[0] if analysis else ""
        source=list(db.execute("SELECT text FROM passages WHERE node=? AND pos<=? ORDER BY pos",(payload["node"],payload["at"])))
    if not context:raise ValueError("Analyze this book before requesting an outline.")
    engine=providers(root).get(payload["provider"])
    if not engine:raise ValueError("The selected AI provider is unavailable.")
    prompt=("Suggest a vivid, coherent alternate-story outline from this pivot through the ending. "
      "Return only 6 to 10 numbered plot beats, including consequences, character choices, a climax and a resolved ending. "
      "Keep established characters and facts consistent with the analysis.\nANALYSIS:\n"+context[:10000]
      +"\nOPENING THROUGH PIVOT:\n"+"\n".join(r[0] for r in source)[-7000:]
      +"\nPIVOT PREMISE:\n"+payload["premise"])
    async def request():
        task=asyncio.create_task(engine.generate(prompt,title,max_tokens=1600))
        try:
            while not task.done():
                await asyncio.wait({task},timeout=.5)
                if shutdown.is_set():raise ValueError("Outline generation was interrupted.")
                with connect(root) as db:
                    state=db.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()
                    if not state or state[0]!="running":raise ValueError("Outline generation cancelled.")
            return task.result()
        finally:
            if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
    result=asyncio.run(request())
    if result.error or not result.text.strip():raise ValueError("AI could not suggest an outline: "+(result.error or "empty response"))
    return dict(text=result.text[:12000],provider=result.provider,model=result.model,book=payload["book"])


def generate_alternation(root,payload,job,shutdown):
    with connect(root) as db:
        root_node=db.execute("SELECT id FROM nodes WHERE book=? AND parent IS NULL AND origin='source' ORDER BY rowid DESC LIMIT 1",(payload["book"],)).fetchone()
        root_node=root_node[0] if root_node else payload["node"]
        title_row=db.execute("SELECT title FROM books WHERE id=?",(payload["book"],)).fetchone()
        if not title_row: raise ValueError("The source book is unavailable.")
        title=title_row[0]
        analysis=db.execute("SELECT result FROM analyses WHERE book=? AND scope IN ('full','progress') AND (at IS NULL OR at<=?) ORDER BY created DESC LIMIT 1",(payload["book"],payload["at"])).fetchone()
        context=analysis[0] if analysis else json.dumps(local_analysis(db,payload["book"],"full"))
        source=list(db.execute("SELECT chapter,text FROM passages WHERE node=? AND pos<? ORDER BY pos",(root_node,payload["at"])))
        pivot=db.execute("SELECT chapter,text FROM passages WHERE node=? AND pos=?",(root_node,payload["at"])).fetchone()
    if pivot is None:raise ValueError("The selected scene no longer exists in this source edition.")
    engine=providers(root).get(payload.get("provider","ollama"))
    if not engine:raise ValueError("The selected provider is unavailable.")
    prompt=(
      "Write the complete alternate continuation from the turning point through a satisfying conclusion. "
      "Return only the new continuation; do not repeat the original opening or retell events before the pivot. "
      "Use the story analysis and opening below for continuity, then follow the approved outline. "
      "Write a substantial, coherent ending with developed scenes and a clear resolution. Do not describe your process.\nBOOK ANALYSIS:\n"
      +context[:12000]+"\nORIGINAL OPENING:\n"+"\n".join(r["text"] for r in source)[-10000:]
      +"\nTURNING POINT:\n"+pivot["text"][:1200]
      +"\nALTERNATION PREMISE:\n"+payload["premise"]
      +"\nAPPROVED OUTLINE:\n"+payload["outline"])
    async def request():
        task=asyncio.create_task(engine.generate(prompt,title,max_tokens=8192))
        try:
            while not task.done():
                await asyncio.wait({task},timeout=.5)
                if shutdown.is_set():raise ValueError("Story generation was interrupted.")
                with connect(root) as db:
                    state=db.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()
                    if not state or state[0]!="running":raise ValueError("Story generation cancelled.")
            return task.result()
        finally:
            if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
    result=asyncio.run(request())
    if result.error or not result.text.strip():raise ValueError("The provider could not complete this story.")
    return dict(text=result.text[:180000],provider=result.provider,model=result.model,book=payload["book"],
      title=title+" — "+payload["premise"][:80],node=payload["node"],at=payload["at"],premise=payload["premise"])
