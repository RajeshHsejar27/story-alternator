import {
  lazy,
  Suspense,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { FormEvent, ReactNode } from "react";
import {
  BookOpen,
  Library,
  GitBranch,
  Network,
  SlidersHorizontal,
  House,
  BookMarked,
  Compass,
  Plus,
  ChevronLeft,
  ChevronRight,
  Download,
  Feather,
  Moon,
  Sun,
  Monitor,
  FileUp,
  ArrowUpRight,
} from "lucide-react";
import {
  api,
  base,
  go,
  json,
  preference,
  reader,
  savePosition,
  useAddress,
  useLoad,
} from "./client";
import type {
  Book,
  Evidence,
  Job,
  Passage,
  Provider,
  StoryNode,
} from "./client";
import "./workspace.css";
import {
  Home,
  FreeLibrary,
  SavedAlterations,
  StorageSettings,
  Help,
  StoryGraph,
  Alternator,
} from "./ReadingDesk";
import { Link } from "./Link";

const PathGraph = lazy(() => import("./PathGraph"));

function Message({ error }: { error?: string }) {
  return error ? <p role="alert">{error}</p> : null;
}
function Loading({ error }: { error?: string }) {
  return error ? (
    <>
      <Message error={error} />
      <Link to="/library">Return to library</Link>
    </>
  ) : (
    <p role="status">Opening…</p>
  );
}
const mapUrl = (book: string, node: string) =>
  `/books/${book}/tree?node=${node}`;

function Shelf() {
  const books = useLoad<Book[]>("/books"),
    jobs = useLoad<Job[]>("/jobs");
  return (
    <>
      <header>
        <div>
          <small>Reading room</small>
          <h1>
            Your library{" "}
            <Help label="About your library">
              Your imported books and free-library stories appear here. Select a
              book to resume at your saved passage.
            </Help>
          </h1>
        </div>
        <Link className="primary" to="/import">
          <Plus size={17} /> Import book
        </Link>
      </header>
      {!books.value ? (
        <Loading error={books.error} />
      ) : books.value.length === 0 ? (
        <section className="empty">
          <div className="bookplate">
            <BookOpen size={50} />
          </div>
          <h2>A place for your first book</h2>
          <p>
            Bring a text or EPUB into your library to read it and explore
            another path.
          </p>
          <Link to="/import">
            Import your first book <ArrowUpRight size={16} />
          </Link>
          <Link to="/free-library">
            Browse free stories <ArrowUpRight size={16} />
          </Link>
        </section>
      ) : (
        <div className="shelf">
          {books.value.map((b, i) => (
            <Link
              className="volume"
              key={b.id}
              to={reader(b.id, b.last_node, b.last_at)}
            >
              <div className={"cover tone" + (i % 4)}>
                <small>{b.kind.replace(".", "").toUpperCase()}</small>
                <strong>{b.title}</strong>
                <Feather size={26} />
              </div>
              <h2>{b.title}</h2>
              <p>
                {b.author} · {b.branches}{" "}
                {b.branches === 1 ? "branch" : "branches"}
              </p>
            </Link>
          ))}
        </div>
      )}
      {!!jobs.value?.length && (
        <section>
          <h2>Work in progress</h2>
          {jobs.value.map((j) => (
            <Link className="row" to={"/jobs/" + j.id} key={j.id}>
              {j.choice || j.title || j.kind}
              <span>{j.state}</span>
            </Link>
          ))}
        </section>
      )}
      <Message error={jobs.error} />
    </>
  );
}

function ImportBook({ revision }: { revision: string | null }) {
  const [file, setFile] = useState<File | null>(null),
    [paste, setPaste] = useState(false),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  const health = useLoad<{ desktop: boolean }>("/health");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const source = paste
      ? new File([String(data.get("content") || "")], "Manuscript.txt")
      : file;
    if (!source || !source.size) {
      fail("Choose a book or paste some text.");
      return;
    }
    data.delete("content");
    data.set("file", source);
    if (revision) data.set("revision_of", revision);
    wait(true);
    fail("");
    try {
      const job = await api<Job>("/imports", { method: "POST", body: data });
      go("/jobs/" + job.id);
    } catch (e) {
      fail(String(e));
      wait(false);
    }
  }
  return (
    <>
      <small>Library</small>
      <h1>{revision ? "Attach a source revision" : "Import a book"}</h1>
      {revision && (
        <p>
          The new source opens as a separate reading path in this book. Existing
          pivots stay attached to their original text.
        </p>
      )}
      <form onSubmit={submit} className="panel form">
        <p>
          {health.value?.desktop
            ? "The original file stays in your desktop library."
            : "The original file will be copied to this library’s server."}
        </p>
        <div className="buttons">
          <button
            type="button"
            aria-pressed={!paste}
            onClick={() => setPaste(false)}
          >
            Choose a file
          </button>
          <button
            type="button"
            aria-pressed={paste}
            onClick={() => setPaste(true)}
          >
            Paste text
          </button>
        </div>
        {paste ? (
          <label>
            Book text
            <textarea name="content" rows={8} required />
          </label>
        ) : (
          <label
            className="drop"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              setFile(e.dataTransfer.files[0] || null);
            }}
          >
            <FileUp />
            {file?.name || "Drop a TXT or reflowable EPUB here"}
            <input
              type="file"
              accept=".txt,.epub"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
            <small>Up to 16 MiB</small>
          </label>
        )}
        <label>
          Title
          <input
            name="title"
            placeholder={file?.name.replace(/\.[^.]+$/, "") || "Manuscript"}
            maxLength={240}
          />
        </label>
        <label>
          Author
          <input name="author" placeholder="Unknown author" maxLength={240} />
        </label>
        <Message error={error} />
        <button className="primary" disabled={busy}>
          {busy ? "Uploading…" : "Import into library"}
        </button>
      </form>
    </>
  );
}

function JobView({ id }: { id: string }) {
  const [tick, refresh] = useState(0),
    { value: j, error } = useLoad<Job>("/jobs/" + id, tick),
    [actionError, fail] = useState("");
  useEffect(() => {
    if (!j || ["running", "queued"].includes(j.state)) {
      const t = setTimeout(() => refresh((x) => x + 1), 450);
      return () => clearTimeout(t);
    }
  }, [j, tick]);
  useEffect(() => {
    if (j?.kind === "import" && j.state === "ready" && j.result) {
      let active = true;
      api<Book[]>("/books")
        .then((bs) => {
          const b = bs.find((b) => b.id === j.result?.book);
          if (active && b) go(reader(b.id, b.last_node, b.last_at), true);
        })
        .catch((e) => fail(e.message));
      return () => {
        active = false;
      };
    }
  }, [j]);
  if (!j) return <Loading error={error} />;
  async function act(action: string) {
    try {
      if (action === "retry") {
        const remote =
          j?.provider && !["manual", "ollama"].includes(j.provider);
        if (
          remote &&
          !confirm(
            "Send this choice and context to " +
              j?.provider +
              " again? The previous request may have been billed.",
          )
        )
          return;
        await api("/jobs/" + id + "/retry?allow_remote=" + Boolean(remote), {
          method: "POST",
        });
        refresh((t) => t + 1);
      } else if (action === "accept") {
        const r = await api<{ node: string; book: string }>(
          "/jobs/" + id + "/accept",
          { method: "POST" },
        );
        go(reader(r.book, r.node));
      } else {
        await api("/jobs/" + id, { method: "DELETE" });
        go("/library");
      }
    } catch (e) {
      fail(String(e));
    }
  }
  return (
    <>
      <small>{j.kind === "draft" ? "Writing desk" : "Library"}</small>
      <h1>{j.kind === "draft" ? "Branch draft" : "Book import"}</h1>
      <section className="panel">
        <p role="status">{j.state}</p>
        <h2>{j.choice}</h2>
        <Message error={error || j.error || actionError} />
        {j.result?.text && <p className="prose">{j.result.text}</p>}
        <div className="buttons">
          {j.kind === "draft" && j.state === "failed" && (
            <button onClick={() => act("retry")}>Retry draft</button>
          )}
          {j.kind === "draft" && j.state === "ready" && (
            <button className="primary" onClick={() => act("accept")}>
              Accept branch
            </button>
          )}
          {j.state === "accepted" && j.result?.node && (
            <Link to={reader(j.result.book, j.result.node)}>Read branch</Link>
          )}
          {["queued", "running", "failed", "ready"].includes(j.state) && (
            <button onClick={() => act("discard")}>
              {j.state === "ready" ? "Discard" : "Dismiss or cancel"}
            </button>
          )}
          {j.book && j.node && (
            <Link to={reader(j.book, j.node, j.at)}>Return to pivot</Link>
          )}
          <Link to="/library">Library</Link>
        </div>
      </section>
    </>
  );
}

function Composer({
  book,
  node,
  at,
}: {
  book: string;
  node: string;
  at: number;
}) {
  const providers = useLoad<Provider[]>("/providers");
  const ideas = useLoad<string[]>(
    `/books/${book}/nodes/${node}/choices?at=${at}`,
  );
  const [provider, select] = useState(preference("provider") || "manual"),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const remote = provider !== "manual" && provider !== "ollama";
  const key = book + "." + node + "." + at;
  const [choice, setChoice] = useState(preference(key + ".choice") || ""),
    [text, setText] = useState(preference(key + ".text") || "");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    wait(true);
    const form = new FormData(e.currentTarget);
    try {
      const j = await api<Job>(
        `/books/${book}/nodes/${node}/drafts`,
        json("POST", {
          request_id: crypto.randomUUID(),
          choice,
          at,
          text,
          provider,
          allow_remote: !!form.get("consent"),
        }),
      );
      preference(key + ".choice", "");
      preference(key + ".text", "");
      go("/jobs/" + j.id);
    } catch (e) {
      fail(String(e));
      wait(false);
    }
  }
  return (
    <form className="panel form" onSubmit={submit}>
      <h2>A different choice</h2>
      <label>
        What happens at this pivot?
        <input
          required
          maxLength={240}
          value={choice}
          onChange={(e) => {
            setChoice(e.target.value);
            preference(key + ".choice", e.target.value);
          }}
        />
      </label>
      {!!ideas.value?.length && (
        <details>
          <summary>Explore suggested choices</summary>
          <div className="suggestions">
            {ideas.value.map((idea) => (
              <button
                type="button"
                key={idea}
                onClick={() => {
                  setChoice(idea);
                  preference(key + ".choice", idea);
                }}
              >
                {idea}
              </button>
            ))}
          </div>
        </details>
      )}
      <label>
        Continuation
        <select value={provider} onChange={(e) => select(e.target.value)}>
          <option value="manual">Write my own</option>
          {providers.value?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} · {p.model}
            </option>
          ))}
        </select>
      </label>
      {provider === "manual" && (
        <label>
          Your continuation
          <textarea
            required
            rows={5}
            maxLength={32000}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              preference(key + ".text", e.target.value);
            }}
          />
        </label>
      )}
      {remote && (
        <label>
          <input type="checkbox" required name="consent" /> Send this choice and
          selected path context to {provider}.
        </label>
      )}
      <Message error={error || providers.error} />
      <button className="primary" disabled={busy}>
        Preview branch
      </button>
    </form>
  );
}

function Recap({ book, node, at }: { book: string; node: string; at: number }) {
  const evidence = useLoad<Evidence[]>(
    `/books/${book}/nodes/${node}/recap?at=${at}`,
  );
  return (
    <section className="panel">
      <small>Extractive recap</small>
      <h2>The story so far</h2>
      {evidence.value ? (
        evidence.value.map((e, i) => (
          <p key={e.node + "." + e.at + "." + i}>
            {e.text}{" "}
            <Link to={reader(book, e.node, e.at)}>Passage {e.at + 1}</Link>
          </p>
        ))
      ) : (
        <Loading error={evidence.error} />
      )}
    </section>
  );
}

function Reader({
  book,
  node,
  at,
}: {
  book: string;
  node: string;
  at: number;
}) {
  const path = `/books/${book}/nodes/${node}`,
    passage = useLoad<Passage>(path + "?at=" + at),
    chapters = useLoad<{ chapter: string; pos: number }[]>(path + "/chapters");
  const nodes = useLoad<StoryNode[]>("/books/" + book + "/nodes"),
    books = useLoad<Book[]>("/books");
  const [tool, setTool] = useState(""),
    [error, fail] = useState("");
  useLayoutEffect(() => {
    if (passage.value) savePosition(path, at).catch((e) => fail(e.message));
  }, [passage.value, path, at]);
  const p = passage.value,
    n = nodes.value?.find((n) => n.id === node),
    b = books.value?.find((b) => b.id === book);
  if (!p)
    return (
      <>
        <Loading error={passage.error} />
        {passage.error && <Link to={mapUrl(book, node)}>Open path map</Link>}
      </>
    );
  return (
    <>
      <header>
        <div>
          <small>{b?.author}</small>
          <h1>{b?.title}</h1>
        </div>
        <div className="buttons">
          <Link
            className="button"
            to={"/books/" + book + "/graph/" + node + "?at=" + at}
          >
            <Network size={16} />
            Story graph
          </Link>
          <Link className="button" to={mapUrl(book, node)}>
            <GitBranch size={16} />
            Path map
          </Link>
        </div>
      </header>
      <div className="reading">
        <div className="readerbar">
          <span>{n?.title}</span>
          <a href={base + path + "/export"} download>
            <Download size={16} /> EPUB
          </a>
        </div>
        <article>
          <small>{p.chapter}</small>
          <p className="prose">{p.text}</p>
        </article>
        <div className="paging">
          <button
            aria-label="Previous passage"
            disabled={!at}
            onClick={() => go(reader(book, node, at - 1))}
          >
            <ChevronLeft />
          </button>
          <span>
            Passage {at + 1} of {p.count}
          </span>
          <button
            aria-label="Next passage"
            disabled={at + 1 >= p.count}
            onClick={() => go(reader(book, node, at + 1))}
          >
            <ChevronRight />
          </button>
        </div>
      </div>
      <div className="buttons">
        <Link
          className="primary"
          to={"/books/" + book + "/alternate/" + node + "?at=" + at}
        >
          <Feather size={16} />
          Story Alternator
        </Link>
        <button
          aria-expanded={tool === "recap"}
          onClick={() => setTool(tool === "recap" ? "" : "recap")}
        >
          Story so far
        </button>
        <button
          className="primary"
          aria-expanded={tool === "fork"}
          onClick={() => setTool(tool === "fork" ? "" : "fork")}
        >
          <GitBranch size={16} />
          Fork here
        </button>
        <Help label="About reading and forking">
          Story so far summarizes this path up to the current passage. Fork here
          starts a new continuation from this point. Accept the preview to add
          it to Saved alterations.
        </Help>
        {!!chapters.value?.length && (
          <select
            aria-label="Jump to chapter"
            value={chapters.value.filter((c) => c.pos <= at).at(-1)?.pos}
            onChange={(e) => go(reader(book, node, +e.target.value))}
          >
            {chapters.value.map((c) => (
              <option key={c.pos} value={c.pos}>
                {c.chapter}
              </option>
            ))}
          </select>
        )}
      </div>
      {n?.parent && (
        <Link to={reader(book, n.parent, n.pivot)}>
          Return to parent at passage {n.pivot + 1}
        </Link>
      )}
      <Message error={error || nodes.error || books.error || chapters.error} />
      {tool === "recap" && <Recap book={book} node={node} at={at} />}
      {tool === "fork" && (
        <Composer key={path + at} book={book} node={node} at={at} />
      )}
    </>
  );
}

function Tree({ book, selected }: { book: string; selected: string }) {
  const [tick, refresh] = useState(0),
    [error, fail] = useState("");
  const { value: nodes, error: loadError } = useLoad<StoryNode[]>(
    "/books/" + book + "/nodes",
    tick,
  );
  if (!nodes) return <Loading error={loadError} />;
  async function remove() {
    if (
      !confirm(
        "Delete this book, all its source revisions, branches, recaps and drafts?",
      )
    )
      return;
    try {
      await api("/books/" + book, { method: "DELETE" });
      go("/library");
    } catch (e) {
      fail(String(e));
    }
  }
  const children = new Map<string | null, StoryNode[]>();
  for (const n of nodes) {
    const group = children.get(n.parent) || [];
    group.push(n);
    children.set(n.parent, group);
  }
  async function archive(n: StoryNode) {
    if (
      !confirm(
        (n.archived ? "Restore" : "Archive") +
          " this path and its descendants?",
      )
    )
      return;
    try {
      await api(
        `/books/${book}/nodes/${n.id}/archive?archived=${!n.archived}`,
        { method: "PUT" },
      );
      refresh((x) => x + 1);
    } catch (e) {
      fail(String(e));
    }
  }
  function outline(parent: string | null): ReactNode {
    return (
      <ul>
        {children.get(parent)?.map((n) => (
          <li key={n.id}>
            <div
              className={"pathcard " + (selected === n.id ? "selected" : "")}
            >
              <small>
                {n.archived
                  ? "Archived"
                  : n.parent
                    ? "Fork at passage " + (n.pivot + 1)
                    : n.origin === "Legacy excerpt"
                      ? n.origin
                      : "Source"}
              </small>
              <h3>{n.title}</h3>
              <div className="buttons">
                {!n.archived && (
                  <Link to={reader(book, n.id, n.saved)}>Read path</Link>
                )}
                {n.parent && (
                  <button onClick={() => archive(n)}>
                    {n.archived ? "Restore" : "Archive"}
                  </button>
                )}
              </div>
            </div>
            {children.has(n.id) && outline(n.id)}
          </li>
        ))}
      </ul>
    );
  }
  return (
    <>
      <small>Story structure</small>
      <h1>Path map</h1>
      <Message error={error} />
      {nodes.length ? (
        <nav className="tree" aria-label="Story paths">
          <Suspense fallback={<p>Opening map…</p>}>
            <PathGraph book={book} paths={nodes} selected={selected} />
          </Suspense>
          {outline(null)}
        </nav>
      ) : (
        <p>This book is unavailable.</p>
      )}
      {!!nodes.length && (
        <div className="buttons">
          <Link to={"/import?book=" + book}>Attach source revision</Link>
          <button onClick={remove}>Delete book</button>
        </div>
      )}
    </>
  );
}

function Settings({
  theme,
  change,
}: {
  theme: string;
  change: (v: string) => void;
}) {
  const p = useLoad<Provider[]>("/providers"),
    [status, set] = useState(""),
    [engine, select] = useState(preference("provider") || "ollama"),
    [key, setKey] = useState(""),
    [model, setModel] = useState(""),
    [models, setModels] = useState<string[]>([]),
    [modelSearch, setModelSearch] = useState(""),
    [discovering, setDiscovering] = useState(false),
    [savedKey, setSavedKey] = useState(false);
  useEffect(() => {
    const selected = p.value?.find((item) => item.id === engine);
    if (selected) { setModel(selected.model); setSavedKey(!!selected.saved_key); }
  }, [p.value, engine]);
  const remote = engine === "openrouter" || engine === "groq";
  const modelChoices = models.length ? models : [model].filter(Boolean);
  const matches = modelChoices.filter((name) => name.toLowerCase().includes(modelSearch.trim().toLowerCase()));
  async function discover() {
    setDiscovering(true);
    set("Discovering models from " + engine + "…");
    try {
      const result = await api<{ models: string[] }>("/providers/" + engine + "/models");
      setModels(result.models);
      set(`${result.models.length} models discovered from ${engine}. Search and select one, then save it.`);
    } catch (error) { set(String(error)); }
    finally { setDiscovering(false); }
  }
  async function validate() {
    set("Validating connection…");
    const result = await api<{ valid: boolean; models: string[]; error?: string }>("/providers/" + engine + "/test", { method: "POST" });
    setModels(result.models || []);
    set(result.valid ? `Connected · ${model || p.value?.find((item) => item.id === engine)?.model}` : result.error || "Connection failed. Check the key and model.");
  }
  return (
    <>
      <small>Preferences</small>
      <h1>Settings</h1>
      <StorageSettings />
      <section className="panel form">
        <h2>Appearance</h2>
        <div className="buttons">
          {["system", "day", "night"].map((v, i) => {
            const Icon = [Monitor, Sun, Moon][i];
            return (
              <button
                key={v}
                aria-pressed={theme === v}
                onClick={() => change(v)}
              >
                <Icon size={16} />
                {v}
              </button>
            );
          })}
        </div>
        <label>
          Text size
          <select
            defaultValue={preference("size") || "21"}
            onChange={(e) => stylePref("size", e.target.value)}
          >
            {[18, 21, 24, 28].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        <label>
          Line spacing
          <select
            defaultValue={preference("spacing") || "1.8"}
            onChange={(e) => stylePref("spacing", e.target.value)}
          >
            {[1.5, 1.8, 2.1].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        <label>
          Reading width
          <select
            defaultValue={preference("measure") || "60"}
            onChange={(e) => stylePref("measure", e.target.value)}
          >
            {[45, 60, 75].map((n) => (
              <option key={n} value={n}>
                {n} characters
              </option>
            ))}
          </select>
        </label>
      </section>
      <section className="panel form">
        <h2>Story generation</h2>
        <p>Story graph analysis and alternate-story writing both use this provider. Test the connection before starting a long generation.</p>
        <label>
          Preferred provider
          <select
            value={engine}
            onChange={(e) => {
              select(e.target.value);
              preference("provider", e.target.value);
              set("");
              setKey("");
              setModels([]);
              setModelSearch("");
            }}
          >
            <option value="manual">Write my own</option>
            {p.value?.map((x) => (
              <option value={x.id} key={x.id}>
                {x.name}
              </option>
            ))}
          </select>
        </label>
        {remote && <>
          <label>API key
            <input type="password" autoComplete="new-password" value={key} onChange={(e) => setKey(e.target.value)} placeholder={savedKey ? "Key saved locally · paste a replacement" : "Paste your API key"} />
          </label>
          <small>{savedKey ? "Key saved in this library on your device." : "No key saved in this library."}</small>
          <button type="button" disabled={!savedKey || discovering} onClick={discover}>
            {discovering ? "Discovering models…" : "Discover models"}
          </button>
          <label>Search models
            <input type="search" disabled={!models.length} value={modelSearch} onChange={(e) => setModelSearch(e.target.value)} placeholder={models.length ? `Search ${models.length} discovered models` : "Discover models to search"} />
          </label>
          <label>Model
            <select value={matches.includes(model) ? model : ""} disabled={!models.length} onChange={(e) => setModel(e.target.value)}>
              {!matches.includes(model) && <option value="" disabled>Choose a discovered model</option>}
              {matches.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
          <small>{models.length ? `${matches.length} matching models · ${models.length} discovered from ${engine}` : "Use Discover models to fetch the current list from your provider."}</small>
          <div className="buttons">
            <button type="button" disabled={models.length > 0 && !models.includes(model)} onClick={async () => {
              set("Saving provider…");
              try {
                const saved = await api<{ configured: boolean; saved_key: boolean }>("/providers/" + engine + "/settings", {
                  method: "PUT", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ api_key: key.trim() || undefined, model }),
                });
                setKey(""); setSavedKey(saved.saved_key);
                await validate();
              } catch (error) { set(String(error)); }
            }}>Save selected model and validate</button>
            {savedKey && <button type="button" onClick={async () => {
              try {
                await api("/providers/" + engine + "/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ remove_key: true }) });
                setSavedKey(false); set("Saved key removed.");
              } catch (error) { set(String(error)); }
            }}>Remove saved key</button>}
          </div>
        </>}
        {engine === "ollama" && (
          <button
            onClick={async () => {
              try { await validate(); } catch (e) { set(String(e)); }
            }}
          >
            Test connection
          </button>
        )}
        <p role="status">{status}</p>
        <div className="provider-help">
          <strong>Connect a model</strong>
          <p><b>Local:</b> Install Ollama, start its service, then run <code>ollama pull mistral</code> in a terminal. The app sends your book to the local model only.</p>
          <p><b>Remote:</b> Save your key, use Discover models to refresh the provider list, search and choose a model, then save the selection. These providers send selected book context only after you confirm each AI request.</p>
          <p>The saved key stays in this library on your device and is never displayed again.</p>
        </div>
        <Message error={p.error} />
      </section>
    </>
  );
}
function stylePref(key: string, v: string) {
  preference(key, v);
  document.documentElement.style.setProperty(
    "--" + key,
    v + (key === "size" ? "px" : key === "measure" ? "ch" : ""),
  );
}
export default function Workspace() {
  const url = useAddress(),
    parsed = new URL(url, location.origin),
    parts = parsed.pathname.split("/").filter(Boolean);
  const [theme, setTheme] = useState(preference("theme") || "system");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    preference("theme", theme);
  }, [theme]);
  useEffect(() => {
    for (const k of ["size", "measure", "spacing"]) {
      const v = preference(k);
      if (v) stylePref(k, v);
    }
  }, []);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    main.current?.focus({ preventScroll: true });
  }, [url]);
  let page;
  if (!parts.length || parts[0] === "home") page = <Home />;
  else if (parts[0] === "library") page = <Shelf />;
  else if (parts[0] === "free-library") page = <FreeLibrary />;
  else if (parts[0] === "alterations") page = <SavedAlterations />;
  else if (parts[0] === "books" && parts[2] === "graph" && parts[3])
    page = (
      <StoryGraph
        book={parts[1]}
        node={parts[3]}
        at={Number(parsed.searchParams.get("at") || 0)}
      />
    );
  else if (parts[0] === "books" && parts[2] === "alternate" && parts[3])
    page = (
      <Alternator
        book={parts[1]}
        node={parts[3]}
        at={Number(parsed.searchParams.get("at") || 0)}
      />
    );
  else if (parts[0] === "import")
    page = <ImportBook revision={parsed.searchParams.get("book")} />;
  else if (parts[0] === "settings")
    page = <Settings theme={theme} change={setTheme} />;
  else if (parts[0] === "jobs" && parts[1])
    page = <JobView key={parts[1]} id={parts[1]} />;
  else if (parts[0] === "books" && parts[2] === "read" && parts[3])
    page = (
      <Reader
        book={parts[1]}
        node={parts[3]}
        at={Number(parsed.searchParams.get("at") || 0)}
      />
    );
  else if (parts[0] === "books" && parts[2] === "tree")
    page = (
      <Tree book={parts[1]} selected={parsed.searchParams.get("node") || ""} />
    );
  else
    page = (
      <>
        <h1>Page unavailable</h1>
        <Link to="/library">Return to library</Link>
      </>
    );
  const navigation = [
    { to: "/home", label: "Home", icon: House, active: !parts[0] || parts[0] === "home" },
    { to: "/library", label: "My library", icon: Library, active: ["library", "books", "import", "jobs"].includes(parts[0]) && !["graph", "alternate"].includes(parts[2]) },
    { to: "/free-library", label: "Free library", icon: Compass, active: parts[0] === "free-library" },
    { to: "/alterations", label: "Saved alterations", icon: BookMarked, active: parts[0] === "alterations" },
    { to: "/settings/providers", label: "Settings", icon: SlidersHorizontal, active: parts[0] === "settings" },
  ];
  if (parts[0] === "books" && parts[1] && parts[3]) {
    navigation.splice(2, 0,
      { to: `/books/${parts[1]}/graph/${parts[3]}?at=${parsed.searchParams.get("at") || 0}`, label: "Story graph", icon: Network, active: parts[2] === "graph" },
      { to: `/books/${parts[1]}/alternate/${parts[3]}?at=${parsed.searchParams.get("at") || 0}`, label: "Story Alternator", icon: Feather, active: parts[2] === "alternate" },
    );
  }
  return (
    <div className="workspace">
      <a className="skip" href="#content">
        Skip to content
      </a>
      <aside>
        <Link className="brand" to="/home">
          <span className="brand-mark">
            <Feather />
          </span>
          Story Alternator
        </Link>
        <nav aria-label="Main navigation">
          {navigation.map(({ to, label, icon: Icon, active }) => (
            <Link key={to} to={to} className={active ? "active" : ""}>
              <Icon />
              {label}
            </Link>
          ))}
        </nav>
      </aside>
      <main id="content" tabIndex={-1} ref={main}>
        {page}
      </main>
    </div>
  );
}
