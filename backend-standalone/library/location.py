"""Select an entire library for the next launch, without moving the current library."""
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path


class LibraryLocation:
    def __init__(self, explicit=None):
        self.default = Path(os.getenv("STORY_LIBRARY_DEFAULT") or Path.home()/".local/share/story-alternator")
        self.config = Path(os.getenv("STORY_LOCATION_CONFIG") or Path.home()/".config/story-alternator-web/location.json")
        self.fixed = explicit or os.getenv("STORY_LIBRARY")
        selected = None if self.fixed else self.selected()
        self.active = self.validate(selected) if selected else Path(self.fixed or self.default).expanduser().resolve()

    def selected(self):
        try:
            return Path(json.loads(self.config.read_text())["directory"])
        except FileNotFoundError:
            return None

    @staticmethod
    def validate(folder):
        target = Path(folder).resolve(strict=True)
        if not target.is_dir() or not os.access(target, os.W_OK | os.X_OK):
            raise ValueError("Choose a writable folder.")
        if any(target.iterdir()):
            try:
                with sqlite3.connect((target/"library.sqlite").as_uri()+"?mode=ro", uri=True) as db:
                    db.execute("SELECT id,last_node FROM books LIMIT 0")
                    db.execute("SELECT node,pos FROM passages LIMIT 0")
                if not (target/"sources").is_dir():
                    raise ValueError("The selected library is missing its sources folder.")
            except sqlite3.Error as exc:
                raise ValueError("Choose an empty folder or an existing Story Alternator library.") from exc
        return target

    def choose(self, folder):
        if self.fixed:
            raise ValueError("The launch configuration sets this library folder.")
        target = self.validate(folder)
        self.config.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with tempfile.NamedTemporaryFile(mode="w",dir=self.config.parent,delete=False) as out:
            json.dump({"directory":str(target)},out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(out.name,self.config)

    def picker(self):
        if self.fixed or os.getenv("STORY_HOSTED") or os.getenv("STORY_WEB_HOST") or os.getenv("STORY_WEB_PASSWORD"):
            return None
        if not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
            return None
        return shutil.which("zenity") or shutil.which("kdialog")

    def pick_local(self):
        executable = self.picker()
        if not executable:
            raise ValueError("Set STORY_LIBRARY when starting this service to select its folder.")
        args = ["--file-selection","--directory","--title=Select a Story Alternator library"] if executable.endswith("zenity") else ["--getexistingdirectory",str(self.active)]
        try:
            result = subprocess.run([executable,*args],capture_output=True,text=True,timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Folder chooser timed out. Open it again to select a folder.") from exc
        if result.returncode == 0 and result.stdout.strip():
            self.choose(result.stdout.strip())
        elif result.returncode not in (0,1):
            raise ValueError("The system folder chooser could not open.")
