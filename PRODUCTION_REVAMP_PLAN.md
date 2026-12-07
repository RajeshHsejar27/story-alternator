# Story Alternator production revamp

**Status** — Approved for implementation, 5 December 2026. See the product README for the implemented entry points and release status.

A reader imports a novel, closes the app, and comes back to the same passage. At the end of a paragraph they can ask “What has happened so far?”, inspect the passages behind the answer, then choose a different action for a character. They can continue that new story, try a sibling choice, and return to the exact sentence where the paths diverged. This journey is the acceptance test for both the web and Electron releases.

## Starting point

| Observed in the current working tree | Consequence for the revamp |
| --- | --- |
| `frontend-react/src/App.tsx` initializes sample books and tab state. The upload dialog submits pasted text to React state. Chat posts a message to `/chat` and can display canned prose after failure. | Load the library from storage, give each view an address and surface the actual result of each operation. Offer sample books through an explicit import. |
| `frontend/main.py` proxies chat to the cloud agent and passes a 3,000-character upload excerpt. `backend-standalone/main.py` exposes a different `/api/chat` contract and saves the first 5,000 characters of an upload. | Adopt one product API. Preserve original bytes and record how much text was successfully parsed. Previously discarded source text needs re-import from the reader. |
| `backend-standalone/database.py` stores books and flat branch rows in a database beside the source. The flowchart builds edges from array order. | Give each fork an explicit parent and anchor. Historical rows with unknown ancestry need a visible legacy designation. |
| Standalone settings build a database-backed provider manager. Generation in `ai_engine.py` obtains a separate environment-backed manager and sends the title and prompt. Provider rows returned by settings can include the key. | Share one configuration and context assembly path. Move credentials into secret storage and expose only configuration metadata. |
| `ReaderTab.tsx` announces an EPUB download with an alert. The standalone exporter returns HTML for one branch. The repository has a React build and Python entry points but no Electron shell. | Deliver a verifiable path export and test an installed desktop package on a clean machine. |

## Architecture to approve

Use the existing React/Vite reader, React Flow view and standalone FastAPI service as the product foundation. Both clients use one versioned API and the same domain rules. Keep the existing cloud agent behind an optional provider adapter if its features are needed. Inventory existing cloud users and data before retiring any entry point. The earlier visual roadmap remains a design reference. Narration, comics, cross-device sync and collaborative editing can follow the first stable release.

| Boundary | Responsibility and deployment |
| --- | --- |
| React renderer | Resolve the URL, request library metadata and visible passages, edit drafts and show durable job status. A typed client owns serialization, error mapping and cache invalidation. |
| Web host | Serve the renderer and API on one origin. Initial proposal is a private, single-owner deployment with authenticated access, persistent volumes and backups. Browser file selection explicitly copies bytes to that host. “Stored on this server” appears before import. |
| Electron main and preload | Launch a bundled Python service bound to an ephemeral loopback port. Main owns the per-launch credential, file dialogs and application data directory. A sandboxed renderer uses a narrow validated bridge with context isolation. Verify the requesting window, origin and operation. Package renderer assets locally. |
| Application service | Own import, passage lookup, progress, recap, draft generation, branch commit, export and deletion. Scope every lookup to the authorized library, book and revision. A local SQLite database records metadata and job state. A private filesystem stores originals and generated files under service-assigned names. |
| Worker and providers | A bounded worker claims durable jobs and records checkpoints. Parsing and model calls run outside request handlers and database write transactions. One provider registry serves settings, tests and generation. Remote inference requires an explicit choice of destination before sending book text. |

**Core records.** Library → book → source revision → ordered chapters → passages. Preserve original bytes, checksum, parser version, chapter order and paragraph offsets. An anchor names a revision, passage and position in normalized text. A story node names its book, parent node, fork anchor in its parent, choice and immutable text revision. A reading path inherits its parent only up to that anchor, then continues with the child text. Enforce a single parent per child, same-book references, valid anchor ranges and acyclic ancestry. Book imports and published nodes have stable IDs across restarts. Index parent, chapter order and job state. Fetch chapters and graph neighborhoods on demand.

**Routes and commands.** Use `/library`, `/imports/{job}`, `/books/{book}/read/{node}?at={anchor}`, `/books/{book}/tree?node={node}` and `/settings/providers`. Web serves the app shell on direct reader URLs. Desktop maps the same logical addresses within its packaged origin. Under `/api/v1`, import and generation commands return a job ID, status and result link. A generation request includes book, parent revision, pivot, choice and an idempotency key. Accepting a draft returns its persistent node ID. Distinguish invalid input, missing resources, stale revisions, full storage and unavailable providers in the client contract.

## Component lifecycles

| Component and owner | Normal lifecycle | Interruption, recovery and disposal |
| --- | --- | --- |
| Web service / Electron main | Acquire workspace lock → verify storage and schema → start worker → report ready → serve → drain on exit. Desktop waits for a readiness handshake before opening the library. | On startup failure show diagnostics and retry. On desktop quit stop intake, checkpoint work and reap the child process. Recover expired leases on next launch. Preserve the library across updates and uninstall unless the owner explicitly requests erasure. |
| Source files / storage service | Select or drop file → validate size/type → stream to staging while hashing → atomically rename → commit manifest → acknowledge. Duplicate imports offer to open the existing revision. | Reconcile staged files and orphan blobs after a crash. Surface permission and disk-space errors. Delete through a durable cleanup job that checks shared references before removing bytes. |
| Book parser / worker | Queue → decode TXT or extract EPUB spine → normalize into chapters and anchored passages → validate counts → publish revision atomically. Record encoding and extraction warnings. | Bound archive expansion and resource use. Reject unsupported/encrypted books with a reason. Retry from the retained original. Re-parsing creates a new revision while existing branches retain their anchors. |
| Context / recap service | Resolve path to pivot → gather eligible passages → build chapter and path summaries → save summary with evidence spans, input hashes, model and prompt version → serve recap with passage links. | Scope caches to revision, ancestry and pivot. Rebuild affected summaries when inputs change. Clip partial chapters at the pivot. Reserve a token budget for recent exact passages and the question. Reading remains available while recap is pending or unavailable. |
| Provider / credential store | Configure → store secret in OS keychain or host secret store → test → enable → select for job → record provider and model → rotate or remove. | Apply timeouts, bounded retries and cancellation. Respect local-only mode across fallback. Report provider failure and retain the choice text. Redact secrets and source prose from logs, responses and diagnostic exports. |
| Job / worker | Persist request and idempotency key → lease → checkpoint → succeed, fail or cancel. UI can reattach using job ID. | Expire abandoned leases. Commit results once with a unique operation key. Discard late replies after cancellation. Record an interrupted remote request with unknown billing outcome before offering retry. |
| Branch / story service | Select anchor → suggest grounded choices or enter one → generate preview → accept as immutable child or discard → continue from child. Keep the canonical source available at every fork. | Concurrent choices can form siblings. Repeated acceptance produces one node. Preserve drafts across route changes. Archive subtrees with confirmation and restore them with their ancestry intact. |
| Reader, map and theme / renderer | Resolve address → load passage → restore focus and position → navigate → save per-book and per-path progress. Map, breadcrumb and keyboard outline select the same node. Persist typography and theme preferences. | Back/forward restores location and scroll. Ignore late responses for a previous path. An invalid or archived link explains the problem and offers the nearest available ancestor or library. Release subscriptions, animation loops and listeners on unmount. |
| Export / file service | Choose path and format → snapshot revisions → assemble inherited prefix and selected continuations → escape text → validate EPUB → present browser download or native save dialog. | Handle cancelled saves and file errors explicitly. Release temporary files after transfer or expiry. Export manifests identify the book and path so a saved file can be checked against the reader. |
| Library maintenance / operator | Create consistent database and blob backup → verify manifest and checksums → restore into a separate directory → verify before switching. Book deletion lists affected sources, branches, summaries, drafts and exports. | Stop dependent jobs before deletion, purge derived records and clear reader pointers. Document backup retention and when deleted content expires from backups. Keep a pre-migration backup and a tested recovery path. |

## Delivery phases and exit gates

Each phase builds on the preceding gate. The named evidence is what the reviewer should be able to run or inspect.

| Phase | Deliverable | Exit gate |
| --- | --- | --- |
| 0 · Establish the baseline | Inventory both Python entry points, frontend builds, provider changes, shipped databases and any real cloud data. Record approved deployment targets, ownership, format limits and migration mapping. Capture current journeys on disposable copies. | Review a route/contract inventory, sample-data inventory, migration fixture and agreed release matrix. Identify unowned or ambiguous legacy branches before transforming data. |
| 1 · Connect both shells | Define the versioned API, typed client, real empty library and error states. Introduce migrations, data-directory handling, health checks and a minimal Electron main/preload pair. Make one persisted book readable in both runtimes. | Open a direct reader link in a browser and relaunch a packaged desktop build against its own library. Each shows its saved book. A stopped service produces a recoverable error. |
| 2 · Deliver durable import and reading | Implement source retention, job recovery, TXT/EPUB parsing, chapter navigation and resume. Migrate flat legacy entries as preserved excerpts. Offer original-file reattachment with preview before linking revisions. | Import a fixture longer than 5,000 characters, verify its final paragraph and EPUB spine order, then restart during import and after completion. Verify one complete revision, correct progress and a usable explanation for malformed input and disk-full conditions. |
| 3 · Ground summaries in the text | Build pivot-aware context selection, cited recaps, provider configuration and local/remote controls. Store evidence and versioned summaries for reuse. | In a fixture novel, place contradictory facts before and after a pivot. Inspect the actual model input, follow each citation to its passage and review factual support. Offline local-only tests record zero remote requests. |
| 4 · Make choices into traversable stories | Deliver draft/accept/discard, nested forks, path-aware generation and path export. Use persisted graph edges in the map. Wire deep links, history, bookmarks/progress and archive recovery to shared route resolution. | From one paragraph create two siblings and a grandchild. Give each sibling a unique fact. Recap and export the grandchild, verify the inherited prefix and absence of the other sibling’s fact. Refresh, use Back, revisit the pivot and restore an archived path on both clients. |
| 5 · Finish the reading experience | Apply parchment/day and midnight/night themes with a quiet reading surface, restrained gold focus accents, locally available fonts, adjustable measure and line spacing. Keep ornaments outside text, respect reduced motion and system theme, and persist overrides. Show generation progress beside the choice that launched it. | Complete import → read → recap → fork → resume with keyboard only, screen reader, narrow viewport, 200% zoom and reduced motion. Confirm visible focus, legible contrast, responsive outline navigation and offline appearance in the installed app. |
| 6 · Qualify and release | Pin build inputs, package and sign installers for approved platforms, run web deployment and desktop update rehearsals. Exercise backups, provider outages, interrupted writes, migrations and rollback. Publish recovery instructions, diagnostic controls and release ownership. | Install on clean machines, upgrade a populated previous release, restore a backup and compare text checksums, graph links and reading positions. Run a pilot on both targets. Release only after the gates below pass. |

## Release evidence and operation

- **Automated checks.** Run parser fixtures and path invariant tests at each change, API contract and SQLite/filesystem integration tests on a temporary library, and the reader journey against the web build and packaged Electron. Use a deterministic provider for regression tests and a separately selected real provider for editorial evaluation.
- **Proposed performance gates.** On an agreed 4-core, 8 GB SSD reference machine, measure warm passage navigation at p95 under 300 ms and library opening under two seconds for 1,000 books. Include a 10 MB text fixture and a 1,000-node tree. Record peak import memory and cancellation latency in phase 2, then agree limits before beta. Track model wait time separately from UI responsiveness.
- **Quality and privacy gates.** Every stored citation must resolve to an eligible passage. Review recaps and choices on a fixed corpus for unsupported facts, future events and sibling leakage. Block release for cross-library reads, secret disclosure, lost accepted work, broken ancestry or unrecoverable migrations. Test desktop without network access and web with two isolated sessions.
- **Operational lifecycle.** Track job age, failure type, storage use, database version and provider latency with content-free diagnostics. Assign a release owner to triage pilot failures, halt rollout and verify recovery. Rehearse restoring the previous binary with its matching data snapshot. Preserve a copy of newer work before any restore. Repeat restore and upgrade drills for every schema-changing release.

## Approval decisions

| Decision | Proposed first-release scope | Effect of a broader scope |
| --- | --- | --- |
| Where libraries live | Electron keeps the complete library on-device. Web uses a private single-owner host. Both support local inference when a configured model is available. | A browser-only offline library needs browser storage and eviction recovery. A public multi-user service needs tenancy, quotas and account lifecycle work before launch. |
| Books and outputs | TXT and reflowable, DRM-free EPUB import, pasted text as TXT, selected-path EPUB export. Retain original files. | PDF layout recovery, OCR and fixed-layout books need their own parser fixtures and fidelity gates. |
| Desktop support | Qualify Linux first, then qualify Windows and macOS individually before advertising support. | Simultaneous releases require signing credentials, build runners and clean-machine testing for every target from phase 1. |
| Existing installations | Preserve local excerpts and unknown-origin branches. Inventory cloud deployments in phase 0 and agree their migration or continued support with their owners. | A live cloud cutover requires an export, reconciliation and rollback rehearsal against that deployment. |

Approval covers the architecture, first-release scope and phase gates above. Phase 0 supplies the baseline for effort estimates and the final platform test matrix.

## Story understanding, graph and full-story alternator

This approved product direction extends the reader with a source-grounded understanding layer. A reader can review a progress-bounded recap, explicitly reveal whole-book analysis, explore a visual graph of scenes and characters, select a source-linked turning point, edit a changed premise and ending outline, and preview a complete alternate story before saving it. The original remains independently readable.

| Added lifecycle | Responsibilities |
| --- | --- |
| Analysis and graph | Queue analysis per source revision and scope → extract chapters, scenes, and character mentions → link every scene to original passages → validate node counts and anchor ranges → publish a versioned graph and synopsis together. Cache whole-book and progress-scoped results separately. Re-analysis after attaching a source revision never relocates old graph links. |
| Alternation draft | Select a validated original-scene anchor → assemble approved analysis and opening context → suggest alternatives with provider provenance → let the reader edit premise and outline → generate an ending → checkpoint preview → accept into an immutable saved story or discard. Reopening a ready job reattaches to the same result. |
| Graph renderer | Load the current book revision → reveal only graph entries within the selected scope → focus scenes or character routes → open source passage or alternation with the selected anchor → restore the same selected node on return. Keep layout deterministic, pan and zoom bounded, filters keyboard operable, and provide an ordered scene list for narrow screens and assistive technology. |

### New delivery phases

| Phase | Deliverable | Exit gate |
| --- | --- | --- |
| A · Reader pages | Chapter-range API and browser-style pagination or scroll layout. Page position is a stable text anchor. Existing paragraph links and resume points migrate to the nearest containing page. | The line shown in the shared screenshot appears among its surrounding text. Changing font, viewport or mode preserves the same text anchor. |
| B · Story analysis | Durable per-source analysis jobs, progress summary, explicit whole-book scope, synopsis, scene timeline, character mentions and validated source evidence. Reuse results for the same source revision. | Every scene opens the original passage that supports it. Progress mode excludes later passages. Whole-book mode requests explicit confirmation before revealing the ending and sending context to a remote provider. |
| C · Interactive story graph | React Flow canvas with story nodes, character routes, selected-scene detail, reading-order timeline and a source jump. Graph is generated from analysis data and saved per edition. | Selecting a character filters linked scenes. Selecting a scene opens its evidence. Refreshing restores scope and current selection. Keyboard users can traverse the equivalent ordered scene list. |
| D · Guided alternatives | Alternator workspace shows analysis, pivot suggestions, evidence, editable premise and an outline through the new ending. Generation runs as a durable job with preview, recovery, cancellation and retry. Acceptance saves a complete alternate edition and its own graph. | On a short story, the accepted result includes the unchanged opening, altered scene and resolved ending. A retry or restart does not duplicate the edition. |
| E · Continuity and comparison | Resume alternate paths from Home, list them in Saved Alterations, compare original and alternate at the selected turning point, export complete story paths and repair source links after re-import. | A reviewer can follow the original to the chosen event, switch between both outcomes and export the correct full path with its evidence. |

**Data and model constraints.** Story graphs are analysis of a specific immutable source revision. Persist chapter, scene and character records alongside evidence anchors, model, prompt version, scope and completion state. Validate all returned anchors and character-to-scene edges before publication. A provider response that fails schema or anchor checks remains a failed job with a usable source reader. Progress analysis cannot cite future passages. Whole-book analysis and cloud transmission are separate explicit choices.

**Design direction.** Use the reference for a readable central storyline, secondary character routes, scene selection and a helpful detail panel. Build an original Story Alternator treatment with quiet illustrated-atlas imagery, responsive parchment/day and ink/night themes, restrained color roles for event and character routes, stable node placement and a text timeline that works when the canvas is hidden. Avoid reproducing the supplied screen pixel for pixel.

### First implementation slice in progress

- Add versioned story-analysis records and durable analysis and alternation jobs.
- Expose a structured scene graph with source passage anchors and a book-level summary.
- Replace generic pivot suggestions with scene selection and an editable premise and outline.
- Add Story Graph and Story Alternator routes to the reader and a ready-to-run root launcher.

The first graph generator provides a deterministic passage-based analysis without a model credential. A selected analysis provider can refine it in a later slice; scene cards and graph edges must always retain verifiable source evidence. Complete novel-scale chapter-by-chapter generation and comparison remain subsequent slices.

## Implementation follow-up · 7 December 2026

- The Alternator and graph routes now appear in the active sidebar while a book is open. Both views link back to reading and to the related graph or alternator route.
- The Alternator tests the selected provider, shows its model availability, and distinguishes local Ollama from remote providers. Remote analysis, outline suggestions and story generation require explicit consent before book context is sent.
- Story analysis can use the selected LLM to summarize the allowed reading scope and label scenes and characters. The model may refer only to validated candidate passage anchors; invalid IDs or positions are rejected. The local extractive analysis remains a fallback for the graph and its source links.
- Outline suggestions and alternate continuations are durable, pollable jobs. Provider calls have task-specific output budgets. The alternate result contains the continuation from the pivot through its ending, so accepting it appends to the inherited original opening rather than duplicating that opening.
- The launcher checks the API version and replaces an older service from this checkout before serving the updated UI. The old worker is stopped cleanly so the same library lock can be reacquired.
- Remaining release work: install/configure a model on the target machine, evaluate story quality on long books, persist multiple provider/model versions per analysis cache, add restart-resume and cancellation controls for LLM jobs, generate graph data for alternation branches, and qualify long-output limits across providers.

## Implementation evidence · 5 December 2026

| Gate | Evidence from this checkout |
| --- | --- |
| Storage and migration | Repeated the read-only migration against the existing standalone database, then backed up and restored the result into a temporary directory. The restored library held 3 books, 10 independently identified legacy nodes and 26 passages. |
| Reader and branch integrity | Six integration tests cover complete text, EPUB spine order, source revisions, evidence links, future and sibling exclusion, nested exports, idempotent acceptance, archive recovery, interrupted work, retry and cancellation. |
| Web and desktop journeys | Automated Chrome and packaged Electron journeys imported a book, moved backward and forward in history, opened the recap, accepted a new path, opened the map at narrow width, changed theme and reloaded the library. |
| Private web deployment | Built the pinned multi-stage Docker image. An isolated container rejected anonymous access and completed an authenticated import. |
| Capacity | A local 10 MiB synthetic import took 0.21 seconds. In a library of 1,000 books with a 1,000-node test tree, warm API p95 was 24 ms for the library, 23 ms for tree metadata and 18 ms for a passage. These measurements cover API responses on the development machine. Reference-hardware rendering and memory measurements are separate release gates. |
| Distribution | Built and launched the Linux x64 archive with its bundled interpreter and assets. The checksum accompanies the archive in the release directory. Signing, independent clean-machine qualification, assistive-technology review and a reader pilot remain open. |

The initial implementation uses paragraph-end pivots and versioned extractive recaps with passage citations. Optional prose generation uses the selected local or remote model. Provider secrets come from the service environment. The desktop shell uses a restricted application protocol in Electron main to forward requests, which keeps Node APIs and the per-launch service credential out of the renderer. The private web deployment and desktop library are independent. Existing cloud deployments require owner coordination before a cutover.

## Implementation evidence · 7 December 2026

- The root launch script is `./run.sh`. It creates the Python environment and installs locked dependencies when missing, installs the frontend modules when missing, builds the renderer, and starts the web service. If the service is already listening on the configured local port, it reports the address without opening a second process against the library.
- The API and SQLite schema now accept durable full/progress analysis jobs, store versioned graph results, return job status, accept structured story alternatives, and save an accepted result as an immutable child path. Schema version 3 adds its analysis table using the existing additive startup migration.
- The reader exposes the new **Story graph** and **Story Alternator** routes. The first graph view renders linked scene cards, character filtering, a summary, source passage links, and a timeline. The Alternator offers passage selection, a premise, an editable ending outline, provider choice, progress polling, a complete-story preview and save action.
- The first graph data comes from deterministic source passage sampling and character-name heuristics. It is anchored to original source passages, but has not yet reached the planned AI-quality scene extraction, robust character resolution, or chapter-by-chapter novel-length generation. Those are still open milestones, not release claims.
