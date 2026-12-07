"""Run with .venv/bin/python tests/integration/test_reading_library.py."""
import io
import sys
import tempfile
import time
import json
import hashlib
import sqlite3
from unittest.mock import patch
from zipfile import ZipFile
import unittest
from pathlib import Path
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"backend-standalone"))
from fastapi.testclient import TestClient
from library.books import export_epub, parse
from library.location import LibraryLocation
from library_admin import backup, restore, migrate
from library.store import connect
from providers.base import GenerationResult
from reader_service import create_app

class ReadingJourney(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"data"
        self.open()
        self.addCleanup(lambda:self.client.__exit__(None,None,None))

    def open(self):
        self.client=TestClient(create_app(self.root),base_url="http://localhost")
        self.client.__enter__()

    def request(self,method,path,**kw):
        res=self.client.request(method,"/api/v1"+path,**kw)
        self.assertLess(res.status_code,400,res.text[:500])
        return res

    def wait(self,j):
        for _ in range(250):
            row=self.request("GET","/jobs/"+j).json()
            if row["state"] not in ("queued","running"):
                return row
            time.sleep(.01)
        self.fail("Worker timed out")

    def load(self,name,content):
        j=self.request("POST","/imports",files={"file":(name,content)}).json()["id"]
        return self.wait(j)

    def fork(self,path,at,text):
        payload=dict(at=at,text=text,choice="Follow "+text,request_id=str(uuid4()))
        j=self.request("POST",path+"/drafts",json=payload).json()["id"]
        self.assertEqual(self.request("POST",path+"/drafts",json=payload).json()["id"],j)
        self.assertEqual(self.wait(j)["state"],"ready")
        new=self.request("POST","/jobs/"+j+"/accept").json()
        self.assertEqual(self.request("POST","/jobs/"+j+"/accept").json(),new)
        return new["node"]

    def test_complete_journey(self):
        text="Chapter I\n\n"+"A long opening sentence. "*300+"\n\nThe gate was shut.\n\nFuture secret."
        book=self.load("book.txt",text)["result"]["book"]
        self.assertEqual(self.load("again.txt",text)["result"]["book"],book)
        root=self.request("GET","/books").json()[0]["last_node"]
        prefix=f"/books/{book}/nodes/"
        src=prefix+root
        self.assertEqual(self.request("GET",src+"?at=4").json()["text"],"Future secret.")
        child=self.fork(src,3,"Alice enters.")
        self.fork(src,3,"Sibling secret.")
        grand=self.fork(prefix+child,0,"A lamp glows.")
        path=prefix+grand
        ev=self.request("GET",path+"/recap?at=0").json()
        self.assertEqual(ev[-1]["text"],"A lamp glows.")
        for e in ev:
            self.assertIn(e["text"].rstrip("…"),self.request("GET",prefix+e["node"]+"?at="+str(e["at"])).json()["text"])
        data=self.request("GET",path+"/export").content
        restored=[t for _,t in parse(io.BytesIO(data),".epub")]
        self.assertEqual(restored[-3:],["The gate was shut.","Alice enters.","A lamp glows."])
        self.assertNotIn("Future secret.",restored)
        self.assertNotIn("Sibling secret.",restored)
        self.request("PUT",path+"/position",json={"at":0})
        self.client.__exit__(None,None,None)
        archive=Path(self.temp.name)/"backup.zip"
        backup(self.root,archive)
        self.root=Path(self.temp.name)/"restore"
        restore(archive,self.root)
        self.open()
        self.assertEqual(self.request("GET","/books").json()[0]["last_node"],grand)
        self.request("PUT",prefix+child+"/archive?archived=true")
        self.assertEqual(self.client.get("/api/v1"+path).status_code,410)
        self.request("PUT",prefix+child+"/archive?archived=false")
        self.assertEqual(self.request("GET",path).json()["text"],"A lamp glows.")
        self.request("DELETE","/books/"+book)
        self.assertEqual(self.request("GET","/books").json(),[])

    def test_source_revision_and_generation_context(self):
        b=self.load("first.txt","A copper key.\n\nSecret ending.")["result"]["book"]
        prefix=f"/books/{b}/nodes/"
        n=self.request("GET","/books").json()[0]["last_node"]
        captured=[]
        class Engine:
            async def generate(self,prompt,title,max_tokens=None):
                captured.append(prompt)
                return GenerationResult("The key turned.","Fixture","fixture")
        payload=dict(at=0,choice="Turn the key",request_id=str(uuid4()),provider="openrouter")
        with patch("reader_service.providers",return_value={"openrouter":Engine()}), patch("library.work.providers",return_value={"openrouter":Engine()}):
            self.assertEqual(self.client.post("/api/v1"+prefix+n+"/drafts",json=payload).status_code,422)
            payload["allow_remote"]=True
            job=self.request("POST",prefix+n+"/drafts",json=payload).json()["id"]
            self.assertEqual(self.wait(job)["result"]["text"],"The key turned.")
            self.assertIn("A copper key.",captured[0])
            self.assertNotIn("Secret ending.",captured[0])
        job=self.request("POST","/imports",files={"file":("new.txt","Revised opening.")},data={"revision_of":b}).json()["id"]
        self.assertEqual(self.wait(job)["result"]["book"],b)
        self.assertEqual(self.request("GET",prefix+n+"?at=1").json()["text"],"Secret ending.")
        self.assertEqual(len(self.request("GET",prefix.rstrip("/")).json()),2)

    def test_interrupted_jobs_and_legacy_migration(self):
        self.client.__exit__(None,None,None)
        source=b"Recovered text."
        sha=hashlib.sha256(source).hexdigest()
        (self.root/"sources"/sha).write_bytes(source)
        with connect(self.root) as db:
            payload=dict(title="Recovered",author="Author",source=sha,kind=".txt")
            db.execute("INSERT INTO jobs(id,kind,state,payload) VALUES('i','import','running',?)",(json.dumps(payload),))
            db.execute("INSERT INTO jobs(id,kind,state,payload) VALUES('g','draft','running','{}')")
        old=Path(self.temp.name)/"legacy.sqlite"
        with sqlite3.connect(old) as db:
            db.executescript("CREATE TABLE books(id,title,author); CREATE TABLE branches(id,book_id,title,chapter,text); INSERT INTO books VALUES('1','Old book','A'); INSERT INTO branches VALUES('2','1','Legacy path','Ch. 1','An excerpt.');")
        migrate(self.root,old)
        migrate(self.root,old)
        self.open()
        self.assertEqual(self.wait("i")["state"],"ready")
        self.assertEqual(self.wait("g")["state"],"failed")
        old_book=next(b for b in self.request("GET","/books").json() if b["kind"]=="legacy")
        nodes=self.request("GET","/books/"+old_book["id"]+"/nodes").json()
        self.assertEqual(len(nodes),1)
        self.assertIsNone(nodes[0]["parent"])
        self.assertEqual(nodes[0]["origin"],"Legacy excerpt")

    def test_epub_spine_order(self):
        original=io.BytesIO(export_epub("id","Novel","Alice",[{"text":"Second scene."}]))
        result=io.BytesIO()
        with ZipFile(original) as src, ZipFile(result,"w") as dst:
            for name in src.namelist():
                data=src.read(name)
                if name=="book.opf":
                    data=data.replace(b"</manifest>",b'<item id="first" href="first.xhtml" media-type="application/xhtml+xml"/></manifest>').replace(b"<spine>",b'<spine><itemref idref="first"/>')
                dst.writestr(name,data)
            dst.writestr("first.xhtml",src.read("story.xhtml").replace(b"Second scene.",b"First scene."))
        self.assertEqual([text for _,text in parse(result,".epub")],["First scene.","Second scene."])

    def test_failed_generation_can_retry_and_cancel(self):
        b=self.load("test.txt","An ivory gate.")["result"]["book"]
        n=self.request("GET","/books").json()[0]["last_node"]
        calls=[]
        class Engine:
            async def generate(self,prompt,title,max_tokens=None):
                calls.append(title)
                if len(calls)==1:
                    return GenerationResult("","Fixture","fixture","Disconnected")
                return GenerationResult("The gate opened.","Fixture","fixture")
        payload=dict(at=0,choice="Open it",request_id=str(uuid4()),provider="ollama")
        with patch("library.work.providers",return_value={"ollama":Engine()}):
            job=self.request("POST",f"/books/{b}/nodes/{n}/drafts",json=payload).json()["id"]
            self.assertEqual(self.wait(job)["state"],"failed")
            self.request("POST","/jobs/"+job+"/retry")
            self.assertEqual(self.wait(job)["state"],"ready")
            self.request("DELETE","/jobs/"+job)
            self.assertEqual(self.client.post("/api/v1/jobs/"+job+"/accept").status_code,409)
            self.assertEqual(len(self.request("GET",f"/books/{b}/nodes").json()),1)

    def test_custom_library_folder(self):
        base=Path(self.temp.name)
        chosen=base/"chosen"
        chosen.mkdir()
        with patch.dict("os.environ", {"STORY_LOCATION_CONFIG":str(base/"settings/location.json"),"STORY_LIBRARY_DEFAULT":str(base/"original"),"STORY_LIBRARY":""}):
            location=LibraryLocation()
            location.choose(chosen)
            self.assertEqual(location.active,base/"original")
            self.assertEqual(LibraryLocation().active,chosen)
            (chosen/"personal.txt").write_text("Unrelated document")
            with self.assertRaises(ValueError):
                LibraryLocation()
            self.assertTrue((chosen/"personal.txt").is_file())
            location.choose(self.root)
            self.assertEqual(LibraryLocation().active,self.root)

    def test_story_analysis_and_alternation_routes(self):
        b=self.load("graph.txt","Chapter One\n\nMira found a brass key in the garden.\n\nShe opened the locked door.\n\nThe rooms were empty.\n\nChapter Two\n\nMira returned at dawn.\n\nShe heard singing.\n\nThe house remembered her name.")["result"]["book"]
        root=self.request("GET","/books").json()[0]["last_node"]
        path=f"/books/{b}/nodes/{root}"
        response=self.request("GET",f"/books/{b}/analysis?scope=full&node={root}&at=0").json()
        self.assertEqual(response["state"],"queued")
        job=self.wait(response["job"])
        self.assertEqual(job["state"],"ready")
        analysis=job["result"]
        self.assertIn("summary",analysis)
        self.assertGreaterEqual(len(analysis["scenes"]),3)
        self.assertTrue(analysis["links"])
        self.assertTrue(all(self.client.get("/api/v1"+path+"?at="+str(scene["at"])).status_code==200 for scene in analysis["scenes"]))
        class AnalysisEngine:
            async def generate(self,prompt,title,max_tokens=None):
                return GenerationResult(json.dumps({"summary":"Mira discovers a forgotten house and chooses to return.","characters":["Mira"],"scenes":[{"id":"scene-1","at":1,"title":"The door opens","summary":"Mira opens the locked door.","characters":["Mira"]}]}),"Fixture","fixture")
        with patch("reader_service.providers",return_value={"ollama":AnalysisEngine()}), patch("library.work.providers",return_value={"ollama":AnalysisEngine()}):
            ai=self.request("GET",f"/books/{b}/analysis?scope=full&node={root}&at=0&provider=ollama").json()
            ai_result=self.wait(ai["job"])["result"]
            self.assertEqual(ai_result["provider_id"],"ollama")
            self.assertEqual(ai_result["generated_by"],"Fixture · fixture")
        class OutlineEngine:
            async def generate(self,prompt,title,max_tokens=None):
                return GenerationResult("1. Mira leaves the key.\n2. She learns the house's history.\n3. She returns and resolves the mystery.","Fixture","fixture")
        with patch("reader_service.providers",return_value={"ollama":OutlineEngine()}), patch("library.work.providers",return_value={"ollama":OutlineEngine()}):
            outline=self.request("POST",f"/books/{b}/outline-suggestions",json={"request_id":str(uuid4()),"node":root,"at":1,"premise":"Mira leaves the key behind.","provider":"ollama"}).json()
            self.assertIn("resolves the mystery",self.wait(outline["id"])["result"]["text"])
        progress=self.request("GET",f"/books/{b}/analysis?scope=progress&node={root}&at=2").json()
        cropped=self.wait(progress["job"])["result"]
        self.assertTrue(all(s["at"]<=2 for s in cropped["scenes"]))
        self.assertTrue(all(self.request("GET",path+"?at="+str(s["at"])).status_code==200 for s in analysis["scenes"]))
        remote={"request_id":str(uuid4()),"node":root,"at":1,"premise":"Mira leaves the key beside the garden wall.","outline":"She meets her neighbor and learns the history of the house before choosing to return." ,"provider":"groq","allow_remote":False}
        class Engine:
            async def generate(self,prompt,title,max_tokens=None):
                self.asserted_title=title
                return GenerationResult("Mira returned home, and the house fell quiet.","Fixture","fixture")
        engine=Engine()
        with patch("reader_service.providers",return_value={"ollama":engine}), patch("library.work.providers",return_value={"ollama":engine}):
            self.assertEqual(self.client.post(f"/api/v1/books/{b}/alternations",json=remote).status_code,422)
            manual={"request_id":str(uuid4()),"node":root,"at":1,"premise":"Mira leaves the key beside the garden wall.","outline":"She meets her neighbor and learns the history of the house before choosing to return.","provider":"ollama"}
            response=self.request("POST",f"/books/{b}/alternations",json=manual).json()
            status=self.wait(response["id"])
            self.assertEqual(status["state"],"ready")
            self.assertIn("graph",engine.asserted_title.lower())
            saved=self.request("POST","/jobs/"+response["id"]+"/accept-alternation").json()
            self.assertEqual(self.request("POST","/jobs/"+response["id"]+"/accept-alternation").json(),saved)
            self.assertEqual(self.request("GET",f"/books/{b}/nodes/{saved['node']}?at=0").status_code,200)

    def test_files_and_boundaries(self):
        self.assertEqual(self.load("bad.epub",b"invalid")["state"],"failed")
        self.assertEqual(self.load("empty.txt",b" ")["state"],"failed")
        epub=export_epub("123","Book","Author",[{"text":"One & two."},{"text":"End."}])
        self.assertEqual(self.load("novel.epub",epub)["state"],"ready")
        self.assertEqual(self.client.get("/api/v1/books",headers={"Host":"untrusted.example"}).status_code,403)
        self.assertEqual(self.client.post("/api/v1/imports",headers={"Origin":"https://other.example"}).status_code,403)
        self.assertEqual(self.client.get("/api/v1/missing").status_code,404)

if __name__=="__main__":
    unittest.main()
