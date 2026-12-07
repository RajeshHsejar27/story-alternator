# Story Alternator

A private reading library for the web and Linux desktop. Browse a passage-anchored story graph and concise scene map for an imported TXT or reflowable EPUB. Choose a turning point in **Story Alternator**, edit its premise and ending outline, then preview a complete AI-generated story before saving. Accepted story paths appear in **Saved Alterations** and can be exported as EPUB.

## Launch the web app

The single launch command is `./run.sh` from the repository root. With Python 3.12, Node 26 and npm available, it installs missing local dependencies, builds the reader and starts the app. It checks the API version and replaces an older copy from this checkout so the updated interface and routes load. Open the URL printed by the launcher (normally [the reading desk](http://127.0.0.1:8000/home)). For manual setup:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend-standalone/reader-requirements.lock
(cd frontend-react && npm ci && npm run build)
.venv/bin/python backend-standalone/reader_service.py
```

Open [the local reading library](http://127.0.0.1:8000/home). For frontend development run `npm run dev` in `frontend-react` alongside the Python service. The Vite proxy forwards API requests. Set `STORY_LIBRARY` before launching to select a different library directory. The default web library lives under `~/.local/share/story-alternator`.

## Reading desk and free library

Home resumes the most recently read book and lists recent alterations. My library contains imported editions. Saved alterations opens accepted branches at their own saved passages. Use the information buttons for help with reading, story analysis, alternation and storage.

Free library includes three Project Gutenberg books in TXT and EPUB, along with illustrations from those editions. The originals are bundled under `frontend-react/public/free-library/`. **Read story** imports the EPUB and opens the first story passage. Both formats can also be downloaded from each card. [The Tale of Peter Rabbit](https://www.gutenberg.org/ebooks/14838) · [The Tale of Benjamin Bunny](https://www.gutenberg.org/ebooks/14407) · [The Velveteen Rabbit](https://www.gutenberg.org/ebooks/11757)

Under **Settings → Library storage**, choose an empty folder or an existing library and restart to switch. Each folder has its own books and alterations. The original library stays available in its original folder. Electron uses the native folder chooser. A locally launched Linux web service can use Zenity or KDialog on its owner's display. Headless, hosted and explicitly configured services use `STORY_LIBRARY`.

## Launch the desktop app

Extract `release/story-alternator-linux-x64.tar.gz` and run `story-alternator/story-alternator` inside the extracted directory. The Linux x64 bundle includes Electron, Python, the reader service and the compiled web assets. Its private library lives under Electron’s user-data directory, normally `~/.config/Story Alternator/library` on Linux. Desktop and web each own their library. Only one service can open a given directory at once.

To rebuild, use a relocatable uv-managed CPython 3.12 environment in `.venv`, install the locked reader dependencies, and run `npm ci` in `frontend-react`. Set `ELECTRON_ZIP` to the official Electron 45.6.0 Linux x64 ZIP and run `scripts/package-linux.sh`. The packaging script checks the archive digest. The local release archive is unsigned.

## How storage and generation work

- The service copies originals to a private directory, addresses them by SHA-256 and parses them into immutable, ordered passages. Imports accept UTF-8 or BOM-marked UTF-16 text and DRM-free reflowable EPUB with XHTML spine documents. Limits are 16 MiB input, 48 MiB expanded EPUB and 50,000 passages. An import job survives closing either client.
- SQLite stores source revisions, parent links, pivot passage indices, reading positions, cached context, drafts and job outcomes. Story analysis and alternate-story jobs are saved and resumable. The map supports nested forks, subtree archive/restore and attaching a new source revision alongside existing paths.
- Local extractive recaps and reader-authored branches work offline. To generate prose locally, run Ollama on port 11434 with the model named by `OLLAMA_MODEL` (default `mistral`). For OpenRouter or Groq, choose the provider in **Settings** and save its API key. Click **Discover models** to fetch the current provider list, search it, choose a model, then save the selection. The key is stored in the local library folder with owner-only file permissions. Each remote request asks for consent to send that path’s context. A provider failure leaves the draft job available for inspection.
- Both clients use `/api/v1`. Electron main owns a private loopback service and a fresh credential on every launch. The renderer uses a stable application origin and the same routes as the web app. Reading settings and unsent choice text use the current client profile. Accepted work and generated previews live in the library database.

## Private web deployment

Build the reader image from the repository root. Configure the owner password using a host secret, and set the public hostname used by your HTTPS reverse proxy.

```bash
docker build -f backend-standalone/reader.Dockerfile -t story-alternator .
docker run --name story-alternator -p 127.0.0.1:8000:8000 \
  -v story-library:/data -e STORY_WEB_PASSWORD -e STORY_WEB_HOST story-alternator
```

The owner signs in as `reader`. Preserve the original Host header in the proxy and cap upload bodies at 17 MiB. The image requires a password at startup. Configure container secrets in the host’s secret store and protect the persistent volume. This deployment is designed for one owner. Anyone authenticated as that owner shares the same library and permissions. Containerized local inference requires an Ollama endpoint reachable in the service's loopback network namespace.

## Migrate, back up and restore

Close the app or stop the service before maintenance. Work from the repository root. Substitute actual paths below. A packaged Linux build also includes the maintenance script and its Python interpreter under `resources/service`.

```bash
.venv/bin/python backend-standalone/library_admin.py migrate /path/to/library backend-standalone/story_database.sqlite
.venv/bin/python backend-standalone/library_admin.py backup /path/to/library /path/to/backup.zip
.venv/bin/python backend-standalone/library_admin.py restore /path/to/new-library /path/to/backup.zip
```

Migration opens the legacy database read-only and preserves each excerpt with its original title. Legacy branches appear as independent entries in their book’s path map because the earlier database recorded no ancestry. Migration is repeatable. To recover a complete book from an old truncated upload, use **Attach source revision** in the map and supply the original file. The legacy cloud proxy, agent and Firestore tools remain in `frontend/` and `app/`. They have a separate data store and deployment lifecycle.

Backups include book text, drafts and sources. Keep them in access-controlled storage and apply your own retention schedule. Deleting a book affects the live library. Existing backup copies follow that retention schedule. Restore verifies checksums and database integrity and requires a fresh destination. For an upgrade, back up first, replace the executable or image, then open a known book, fork and recap. For rollback, preserve newer work and restore the matching pre-upgrade snapshot into a separate directory.

## Verification and release status

```bash
(cd frontend-react && npm run build)
.venv/bin/python tests/integration/test_reading_library.py
node tests/integration/reader_smoke.mjs
```

The renderer smoke test uses an installed Google Chrome and a disposable profile. Pass the path to an extracted Linux executable as its argument to run the same journey in Electron. The API tests use disposable libraries. They cover long TXT, EPUB, citations, nested forks, sibling isolation, duplicate commands, path export, archive/restore, backup recovery and invalid inputs. The phase gates and platform scope are in [the revamp plan](PRODUCTION_REVAMP_PLAN.md). Clean-machine qualification, release signing and reader pilot feedback are required before public distribution.
