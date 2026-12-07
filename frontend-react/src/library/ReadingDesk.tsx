import { useEffect, useId, useState } from "react";
import type { FormEvent } from "react";
import {
  ArrowRight,
  BookOpen,
  Download,
  FolderOpen,
  GitBranch,
  Info,
} from "lucide-react";
import { api, go, json, preference, reader, useLoad } from "./client";
import { Background, Controls, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { Book, Job, Provider } from "./client";

import { Link } from "./Link";

const samples = [
  {
    slug: "peter-rabbit",
    title: "The Tale of Peter Rabbit",
    author: "Beatrix Potter",
    source: 14838,
    opening: 19,
    description: "A forbidden garden, a lost jacket and a very narrow escape.",
  },
  {
    slug: "benjamin-bunny",
    title: "The Tale of Benjamin Bunny",
    author: "Beatrix Potter",
    source: 14407,
    opening: 25,
    description:
      "Two cousins return to Mr. McGregor’s garden on a rescue mission.",
  },
  {
    slug: "velveteen-rabbit",
    title: "The Velveteen Rabbit",
    author: "Margery Williams",
    source: 11757,
    opening: 30,
    description: "A nursery toy sets out to discover what makes a rabbit real.",
  },
];
type Sample = (typeof samples)[number];
type Alteration = {
  id: string;
  book: string;
  title: string;
  book_title: string;
  saved: number;
  pivot: number;
  origin: string;
};

export function Help({ label, children }: { label: string; children: string }) {
  const [open, set] = useState(false),
    id = useId();
  return (
    <span className="help">
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => set(!open)}
        onKeyDown={(e) => {
          if (e.key === "Escape") set(false);
        }}
      >
        <Info size={17} />
      </button>
      {open && (
        <span id={id} role="note">
          {children}
        </span>
      )}
    </span>
  );
}
function SampleAction({
  s,
  label = "Read story",
}: {
  s: Sample;
  label?: string;
}) {
  const [busy, set] = useState(false),
    [error, fail] = useState("");
  async function open() {
    if (busy) return;
    set(true);
    fail("");
    try {
      const r = await fetch("/free-library/" + s.slug + ".epub");
      if (!r.ok) throw Error("The bundled edition could not be opened.");
      const data = new FormData();
      data.set("file", await r.blob(), s.slug + ".epub");
      data.set("title", s.title);
      data.set("author", s.author);
      data.set("opening", String(s.opening));
      const job = await api<{ id: string }>("/imports", {
        method: "POST",
        body: data,
      });
      go("/jobs/" + job.id);
    } catch (e) {
      fail(String(e));
      set(false);
    }
  }
  return (
    <>
      <button className="primary" disabled={busy} onClick={open}>
        {busy ? "Opening…" : label}
        <ArrowRight size={16} />
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
function SampleCards() {
  return (
    <div className="sample-grid">
      {samples.map((s) => (
        <article key={s.slug} className="sample-card">
          <div className={"illustration " + s.slug}>
            <img src={"/free-library/" + s.slug + ".jpg"} alt="" />
          </div>
          <div className="sample-body">
            <p className="author">{s.author}</p>
            <h2>{s.title}</h2>
            <p>{s.description}</p>
            <SampleAction s={s} />
            <div className="formats">
              <Download size={15} />
              {["txt", "epub"].map((f) => (
                <a
                  key={f}
                  href={"/free-library/" + s.slug + "." + f}
                  download
                  aria-label={"Download " + s.title + " as " + f.toUpperCase()}
                >
                  {f.toUpperCase()}
                </a>
              ))}
              <a
                className="credit"
                href={"https://www.gutenberg.org/ebooks/" + s.source}
                target="_blank"
                rel="noreferrer"
              >
                Source
              </a>
            </div>
          </div>
        </article>
      ))}
    </div>
  );
}
export function FreeLibrary() {
  return (
    <>
      <header>
        <div>
          <small>Project Gutenberg collection</small>
          <h1>
            Free library{" "}
            <Help label="About the free library">
              These editions are bundled with the app. Read story adds the EPUB
              to your library. TXT and EPUB links save the original files.
            </Help>
          </h1>
        </div>
      </header>
      <SampleCards />
    </>
  );
}
function AlterationList({ items }: { items: Alteration[] }) {
  return (
    <div className="alterations">
      {items.map((n) => (
        <a
          className="alteration"
          key={n.id}
          href={reader(n.book, n.id, n.saved)}
        >
          <span className="branch-icon">
            <GitBranch size={20} />
          </span>
          <span>
            <strong>{n.title}</strong>
            <span>
              {n.book_title} · Fork at passage {n.pivot + 1}
            </span>
          </span>
          <ArrowRight size={18} />
        </a>
      ))}
    </div>
  );
}
export function SavedAlterations() {
  const { value, error } = useLoad<Alteration[]>("/alterations");
  return (
    <>
      <header>
        <div>
          <small>Writing desk</small>
          <h1>
            Saved alterations{" "}
            <Help label="About saved alterations">
              Accept a branch draft to save it here. Open an alteration to
              continue reading or fork it again. Archived branches can be
              restored in the book’s path map.
            </Help>
          </h1>
        </div>
      </header>
      {error ? (
        <p role="alert">{error}</p>
      ) : !value ? (
        <p>Loading alterations…</p>
      ) : value.length ? (
        <AlterationList items={value} />
      ) : (
        <section className="blank">
          <GitBranch />
          <h2>Your first alteration starts in the reader</h2>
          <p>Choose a passage, select Fork here, then accept your draft.</p>
          <a href="/free-library">
            Find a story <ArrowRight size={15} />
          </a>
        </section>
      )}
    </>
  );
}
export function Home() {
  const books = useLoad<Book[]>("/books"),
    alterations = useLoad<Alteration[]>("/alterations");
  const latest = books.value?.[0],
    s = samples[0];
  return (
    <>
      <header>
        <div>
          <small>Story Alternator</small>
          <h1>Reading desk</h1>
        </div>
        <a className="button" href="/import">
          Import book <BookOpen size={16} />
        </a>
      </header>
      {books.error ? (
        <p role="alert">{books.error}</p>
      ) : books.value ? (
        <section className="desk-feature">
          <div>
            <small>
              {latest ? "Continue reading" : "From the free library"}
            </small>
            <h2>{latest?.title || s.title}</h2>
            <p>
              {latest
                ? latest.author + " · Passage " + (latest.last_at + 1)
                : s.description}
            </p>
            {latest ? (
              <a
                className="primary"
                href={reader(latest.id, latest.last_node, latest.last_at)}
              >
                Resume reading <ArrowRight size={16} />
              </a>
            ) : (
              <SampleAction s={s} label="Start reading" />
            )}
          </div>
          {!latest || samples.some((s) => s.title === latest.title) ? (
            <img
              src={
                "/free-library/" +
                (samples.find((s) => s.title === latest?.title) || s).slug +
                ".jpg"
              }
              alt=""
            />
          ) : (
            <div className="feature-book">
              <BookOpen size={64} />
            </div>
          )}
        </section>
      ) : (
        <p>Opening your library…</p>
      )}
      <section className="desk-section">
        <div className="section-heading">
          <h2>Continue an alteration</h2>
          <a href="/alterations">
            View all <ArrowRight size={15} />
          </a>
        </div>
        {alterations.error ? (
          <p role="alert">{alterations.error}</p>
        ) : alterations.value?.length ? (
          <AlterationList items={alterations.value.slice(0, 3)} />
        ) : (
          <p className="quiet">
            {alterations.value
              ? "Accept a branch in the reader to continue it here."
              : "Opening saved paths…"}
          </p>
        )}
      </section>
      <section className="desk-section">
        <div className="section-heading">
          <h2>Free library</h2>
          <a href="/free-library">
            Browse collection <ArrowRight size={15} />
          </a>
        </div>
        <SampleCards />
      </section>
    </>
  );
}
type Storage = {
  active: string;
  next: string | null;
  picker: "desktop" | "local" | null;
};
export function StorageSettings() {
  const [version, refresh] = useState(0),
    [busy, set] = useState(false),
    [error, fail] = useState("");
  const storage = useLoad<Storage>("/storage", version);
  async function choose() {
    set(true);
    fail("");
    try {
      await api("/storage/choose", { method: "POST" });
      refresh((x) => x + 1);
    } catch (e) {
      fail(String(e));
    } finally {
      set(false);
    }
  }
  return (
    <section className="panel form">
      <h2>
        Library storage{" "}
        <Help label="About library storage">
          Each folder holds a separate library, including its books, saved paths
          and reading positions. Select an empty folder to start fresh or select
          an existing library to reopen it.
        </Help>
      </h2>
      {storage.value && (
        <>
          <label>
            Current folder
            <code className="directory">{storage.value.active}</code>
          </label>
          {storage.value.next && (
            <p role="status">
              Next launch will use <code>{storage.value.next}</code>. Restart{" "}
              {storage.value.picker === "desktop"
                ? "the desktop app"
                : "the local web service"}{" "}
              to switch.
            </p>
          )}
          {storage.value.picker ? (
            <button onClick={choose} disabled={busy}>
              <FolderOpen size={17} />
              {busy ? "Choosing…" : "Choose library folder"}
            </button>
          ) : (
            <p>
              The service owner can choose a folder by setting{" "}
              <code>STORY_LIBRARY</code> before starting the web service.
            </p>
          )}
        </>
      )}
      <p role="alert" hidden={!error && !storage.error}>
        {error || storage.error}
      </p>
    </section>
  );
}

type Analysis = {
  scope: string;
  summary: string;
  characters: string[];
  scenes: {
    id: string;
    title: string;
    chapter: string;
    at: number;
    summary: string;
    characters: string[];
    order: number;
  }[];
  links: { source: string; target: string; kind: string }[];
  generated_by: string;
};
function GraphJob({
  book,
  scope,
  node,
  at,
  provider,
  allow,
  retry,
}: {
  book: string;
  scope: string;
  node: string;
  at: number;
  provider: string;
  allow: boolean;
  retry: number;
}) {
  const [request, setRequest] = useState<{
      state: string;
      job?: string;
      result?: Analysis;
    } | null>(null),
    [error, fail] = useState(""),
    [attempt,setAttempt]=useState(0);
  useEffect(() => {
    let active = true;
    api<{ state: string; job?: string; result?: Analysis }>(
      `/books/${book}/analysis?scope=${scope}&node=${node}&at=${at}&provider=${provider}&allow_remote=${allow}`,
    )
      .then((x) => {
        if (active) setRequest(x);
      })
      .catch((e) => fail(String(e)));
    return () => {
      active = false;
    };
  }, [book, scope, node, at, provider, allow, retry, attempt]);
  useEffect(() => {
    if (request?.state !== "queued" && request?.state !== "running") return;
    const timer = setTimeout(async () => {
      try {
        const job = await api<Job>("/jobs/" + request.job);
        if (job.state === "ready")
          setRequest({
            state: "ready",
            result: job.result as unknown as Analysis,
          });
        else if (job.state === "failed") fail(job.error || "Analysis failed.");
        else setRequest({ ...request, state: job.state });
      } catch (e) {
        fail(String(e));
      }
    }, 500);
    return () => clearTimeout(timer);
  }, [request]);
  if (error) return <section className="blank" role="alert"><h2>Story map could not be prepared</h2><p>{error.replace(/^Error: /, "")}</p><p>Check your selected AI provider in Settings, then retry.</p><div className="buttons"><Link to="/settings/providers">AI settings</Link><button type="button" onClick={() => {fail("");setRequest(null);setAttempt(x=>x+1);}}>Retry</button></div></section>;
  if (!request || request.state !== "ready" || !request.result)
    return <p role="status">Preparing the story map…</p>;
  return (
    <StoryGraphCanvas
      book={book}
      node={node}
      at={at}
      analysis={request.result}
    />
  );
}

function StoryGraphCanvas({
  book,
  node,
  at,
  analysis,
}: {
  book: string;
  node: string;
  at: number;
  analysis: Analysis;
}) {
  const [focus, setFocus] = useState<string | null>(null),
    whole = analysis.scope === "full",
    [mode, setMode] = useState<"story" | "characters">("story");
  const shown = whole
    ? analysis.scenes
    : analysis.scenes.filter((s) => s.at <= at);
  const [selected, setSelected] = useState(
    shown.find((s) => s.id === "scene-" + at)?.id || shown.at(-1)?.id || "",
  );
  useEffect(() => {
    if (shown.length && !shown.some((s) => s.id === selected)) setSelected(shown.at(-1)!.id);
  }, [whole, at, focus]);
  const active = shown.find((s) => s.id === selected) || shown[0],
    id = useId();
  const filtered = focus
    ? shown.filter((s) => s.characters.includes(focus))
    : shown;
  const positions = new Map(
    filtered.map((s, i) => [
      s.id,
      { x: 100 + i * 310, y: 160 + Math.sin((i * Math.PI) / 2) * 48 },
    ]),
  );
  const graphNodes = filtered.map((s) => ({
    id: s.id,
    position: positions.get(s.id)!,
    data: {
      label: (
        <span
          className={
            "scene-node " + (s.id === active?.id ? "selected-scene" : "")
          }
        >
          <small>{s.chapter}</small>
          <strong>{s.title}</strong>
          <span>{s.characters.slice(0, 2).join(" · ")}</span>
        </span>
      ),
    },
    style: { width: 255, padding: 0, border: 0, background: "transparent" },
  }));
  const edges = analysis.links
    .filter((e) => positions.has(e.source) && positions.has(e.target))
    .map((e) => ({
      id: e.source + "-" + e.target,
      source: e.source,
      target: e.target,
      label: "then",
      animated: false,
      style: { stroke: "var(--gold)", strokeWidth: 2 },
      labelStyle: { fill: "var(--muted)" },
    }));
  const route = (s: { at: number; id: string }) => reader(book, node, s.at);
  return (
    <main className="graph-page">
      <header>
        <div>
          <small>Story map</small>
          <h1>
            Story graph{" "}
            <Help label="About the story graph">
              AI-organized events link back to the text. Choose Whole book to
              reveal scenes beyond your current reading position.
            </Help>
          </h1>
        </div>
        <Link to={route({ at, id: node })}>Return to reading</Link>
      </header>
      <section className="graph-summary">
        <small>
          Story summary ·{" "}
          {analysis.scope === "full" ? "Whole book" : "Your reading"}
        </small>
        <p>{analysis.summary}</p>
      </section>
      <div className="graph-toolbar">
        <div className="buttons">
          <button
            aria-pressed={mode === "story"}
            onClick={() => setMode("story")}
          >
            Storyline
          </button>
          <button
            aria-pressed={mode === "characters"}
            onClick={() => setMode("characters")}
          >
            Character paths
          </button>
        </div>
        <label>
          Follow a character{" "}
          <select
            value={focus || ""}
            onChange={(e) => setFocus(e.target.value || null)}
          >
            <option value="">Everyone</option>
            {analysis.characters.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <span>
          {shown.length} scenes · Analysis by {analysis.generated_by}
        </span>
      </div>
      <section
        id={id}
        className="graph-canvas"
        aria-label="Interactive story graph"
      >
        {graphNodes.length ? (
          <ReactFlow
            nodes={graphNodes}
            edges={
              mode === "story"
                ? edges
                : !focus ? edges : edges.filter((e) => {
                    const target = filtered.find((s) => s.id === e.target);
                    return !!target?.characters.includes(focus || "");
                  })
            }
            fitView
            nodesDraggable={false}
            nodesConnectable={false}
            onNodeClick={(_, n) => setSelected(n.id)}
          >
            <Background color="var(--line)" gap={30} />
            <Controls showInteractive={false} />
          </ReactFlow>
        ) : (
          <p>No events for this character in this reading range.</p>
        )}
      </section>
      {active && (
        <section className="graph-detail">
          <div>
            <small>
              {active.chapter} · Page reference {active.at + 1}
            </small>
            <h2>{active.title}</h2>
            <p>{active.summary}</p>
            <span>
              {active.characters.map((c) => (
                <button
                  className="character-chip"
                  key={c}
                  onClick={() => {
                    setFocus(focus === c ? null : c);
                    setMode("characters");
                  }}
                >
                  {c}
                </button>
              ))}
            </span>
          </div>
          <div className="buttons">
            <Link className="button" to={reader(book, node, active.at)}>
              Read this scene
            </Link>
            <Link
              className="primary"
              to={"/books/" + book + "/alternate/" + node + "?at=" + active.at}
            >
              Explore alternatives
            </Link>
          </div>
        </section>
      )}
      <section className="scene-sequence">
        <h2>Scenes in reading order</h2>
        {shown.map((s) => (
          <button
            className={s.id === active?.id ? "active-scene" : ""}
            key={s.id}
            onClick={() => setSelected(s.id)}
          >
            <small>
              {s.chapter} · Page {s.at + 1}
            </small>
            <strong>{s.title}</strong>
          </button>
        ))}
      </section>
    </main>
  );
}

export function StoryGraph({
  book,
  node,
  at,
}: {
  book: string;
  node: string;
  at: number;
}) {
  const [scope, setScope] = useState<"full" | "progress">("progress"),
    [provider, setProvider] = useState(() => { const saved=preference("provider");return saved&&saved!=="manual"?saved:"ollama"; }),
    [allow,setAllow]=useState(false);
  const ps=useLoad<Provider[]>("/providers"), selected=ps.value?.find(p=>p.id===provider),remote=selected?.remote||false;
  return (
    <>
      <header>
        <div><small>Story map</small><h1>Story graph</h1></div>
        <div className="buttons"><Link to={reader(book,node,at)}>Back to reading</Link><Link to={`/books/${book}/alternate/${node}?at=${at}`}>Create an alternate story</Link></div>
      </header>
      <div className="scope-switch">
        <button aria-pressed={scope==="progress"} onClick={() => setScope("progress")}>Story so far</button>
        <button aria-pressed={scope==="full"} onClick={() => setScope("full")}>Whole book</button>
        <label>AI model <select value={provider} onChange={(e)=>setProvider(e.target.value)}>{ps.value?.map(p=><option key={p.id} value={p.id}>{p.name} · {p.model}</option>)}</select></label>
        <span className={remote?"provider-offline":"provider-hint"}>{remote?"Remote AI sends selected book context":provider==="ollama"?"Local model must be running":"Local source analysis"}</span>
        {remote&&<label className="consent-row"><input type="checkbox" checked={allow} onChange={e=>setAllow(e.target.checked)}/>Allow sending book context to {selected?.name}</label>}
      </div>
      {ps.error&&<p role="alert">{ps.error}</p>}
      <GraphJob key={`${scope}-${provider}-${allow}`} book={book} scope={scope} node={node} at={at} provider={provider} allow={allow} retry={0} />
    </>
  );
}
export function Alternator({
  book,
  node,
  at,
}: {
  book: string;
  node: string;
  at: number;
}) {
  const [stage, setStage] = useState<"analysis" | "scenes" | "draft">(
      "analysis",
    ),
    [scope, setScope] = useState<"full" | "progress">("progress"),
    [scene, setScene] = useState(at),
    [premise, setPremise] = useState(""),
    [outline, setOutline] = useState(""),
    [provider, setProvider] = useState(() => {
      const saved = preference("provider");
      return saved && saved !== "manual" ? saved : "ollama";
    }),
    [allow, setAllow] = useState(false),
    [busy, setBusy] = useState(false),
    [outlineBusy,setOutlineBusy]=useState(false),
    [outlineStatus,setOutlineStatus]=useState(""),
    [analysisStatus,setAnalysisStatus]=useState("Preparing story analysis…"),
    [error, setError] = useState(""),
    [connection, setConnection] = useState("Checking selected model…"),
    [retry, setRetry] = useState(0),
    [analysisJob,setAnalysisJob]=useState<string|null>(null),
    [analysisSeconds,setAnalysisSeconds]=useState(0),
    [job, setJob] = useState<string | null>(null),
    [analysis, setAnalysis] = useState<Analysis | null>(null);
  const ps = useLoad<Provider[]>("/providers");
  const selectedProvider = ps.value?.find((p) => p.id === provider);
  const remote = selectedProvider?.remote || false;
  useEffect(() => {
    if (!selectedProvider) return;
    let active = true;
    setConnection("Checking " + selectedProvider.name + "…");
    api<{ valid: boolean; models: string[]; error?: string }>(
      "/providers/" + provider + "/test",
      { method: "POST" },
    ).then((r) => {
      if (active) setConnection(r.valid
        ? "Connected · " + (r.models.includes(selectedProvider.model) ? selectedProvider.model : r.models[0] || selectedProvider.model)
        : r.error || (provider === "ollama"
          ? "Ollama is not reachable or the selected model is not installed."
          : "Provider is not configured."));
    }).catch((e) => { if (active) setConnection(String(e)); });
    return () => { active = false; };
  }, [provider, selectedProvider?.model, retry]);
  useEffect(() => {
    let active = true;
    setAnalysis(null);
    setAnalysisJob(null);
    setAnalysisSeconds(0);
    setStage("analysis");
    setError("");
    setAnalysisStatus("Queueing analysis with the selected AI model…");
    api<{ state: string; job?: string; result?: Analysis }>(
      `/books/${book}/analysis?scope=${scope}&node=${node}&at=${at}&provider=${provider}&allow_remote=${allow}`,
    )
      .then(async (x) => {
        if (x.result) {
          if (active) {
            setAnalysis(x.result);
            setAnalysisJob(null);
            setStage("scenes");
          }
          return;
        }
        if (!x.job) return;
        setAnalysisJob(x.job);
        for (let i = 0; i < 600 && active; i++) {
          await new Promise((r) => setTimeout(r, 500));
          const j = await api<Job>("/jobs/" + x.job);
          if (j.state === "ready") {
            setAnalysis(j.result as unknown as Analysis);
            setAnalysisJob(null);
            setStage("scenes");
            return;
          }
          if (j.state === "failed") throw Error(j.error || "Analysis failed.");
          if (j.state === "cancelled") throw Error("Analysis was cancelled. Retry when you are ready.");
          if (j.state === "running") setAnalysisStatus(`AI is reading ${scope === "full" ? "the whole book" : "your story so far"} with ${selectedProvider?.name || provider} · ${selectedProvider?.model || "selected model"} and linking scenes to source pages…`);
        }
      })
      .catch((e) => {
        if (active) setError(String(e));
      });
    return () => {
      active = false;
    };
  }, [book, node, at, scope, provider, allow, retry]);
  useEffect(() => {
    if (analysis || error) return;
    const timer=window.setInterval(()=>setAnalysisSeconds(s=>s+1),1000);
    return ()=>window.clearInterval(timer);
  },[analysis,error]);
  useEffect(() => {
    if (provider !== "manual") preference("provider", provider);
  }, [provider]);
  async function generate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api<{ id: string }>(
        "/books/" + book + "/alternations",
        json("POST", {
          request_id: crypto.randomUUID(),
          node,
          at: scene,
          premise,
          outline,
          provider,
          allow_remote: allow,
        }),
      );
      setJob(result.id);
      setStage("draft");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function suggestOutline() {
    if (!analysis || !current || !premise.trim()) { setOutlineStatus("Choose a scene and describe what changes first."); return; }
    setOutlineBusy(true);setOutlineStatus("Asking the selected model for an outline…");setError("");
    try {
      const queued=await api<{id:string}>(`/books/${book}/outline-suggestions`,json("POST",{
        request_id:crypto.randomUUID(),node,at:scene,premise,provider,allow_remote:allow,
      }));
      for(let i=0;i<600;i++){
        await new Promise(r=>setTimeout(r,500));
        const j=await api<Job>("/jobs/"+queued.id);
        if(j.state==="ready"&&j.result?.text){setOutline(j.result.text);setOutlineStatus("AI outline ready. Edit it before generating the alternate story.");return;}
        if(j.state==="failed")throw Error(j.error||"AI outline generation failed.");
        if(j.state==="cancelled")throw Error("AI outline generation was cancelled.");
      }
      throw Error("The outline is taking longer than expected. Check the jobs list before retrying.");
    } catch(e) {setOutlineStatus("");setError(String(e));}
    finally {setOutlineBusy(false);}
  }
  async function cancelAnalysis(){
    if(!analysisJob)return;
    try{await api("/jobs/"+analysisJob,{method:"DELETE"});setError("Analysis cancelled. Retry when you are ready.");}
    catch(e){setError(String(e));}
  }
  const current = analysis?.scenes.find((s) => s.at === scene);
  useEffect(() => {
    if (analysis && !analysis.scenes.some((s) => s.at === scene)) setScene(analysis.scenes[0]?.at ?? at);
  }, [analysis]);
  const [draft, setDraft] = useState<Job | null>(null),
    [refresh, setRefresh] = useState(0);
  useEffect(() => {
    if (!job) return;
    let active = true;
    const poll = async () => {
      try {
        const j = await api<Job>("/jobs/" + job);
        if (active) {
          setDraft(j);
          if (j.state === "queued" || j.state === "running")
            setTimeout(poll, 900);
        }
      } catch (e) {
        if (active) setError(String(e));
      }
    };
    void poll();
    return () => {
      active = false;
    };
  }, [job, refresh]);
  async function accept() {
    setBusy(true);
    try {
      const r = await api<{ book: string; node: string }>(
        "/jobs/" + job + "/accept-alternation",
        { method: "POST" },
      );
      go(reader(r.book, r.node));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const backToRead = <Link to={reader(book, node, at)}>Back to reading</Link>;
  return (
    <>
      <header>
        <div>
          <small>Story workshop</small>
          <h1>Story Alternator</h1>
        </div>
        <div className="buttons">
          {backToRead}
          <Link to={"/books/" + book + "/graph/" + node + "?at=" + at}>Open story graph</Link>
          <Link to="/settings/providers">AI settings</Link>
        </div>
      </header>
      <section className="alternator-steps" aria-label="Alternator steps">
        <span className={stage === "analysis" ? "step-current" : ""}>
          1 Understand the story
        </span>
        <span className={stage === "scenes" ? "step-current" : ""}>
          2 Choose a turning point
        </span>
        <span className={stage === "draft" ? "step-current" : ""}>
          3 Preview the new story
        </span>
      </section>
      <div className="alternator-layout">
        <div>
          <div className="scope-switch">
            <label>
              <input
                type="radio"
                checked={scope === "progress"}
                onChange={() => setScope("progress")}
              />
              Story so far
            </label>
            <label>
              <input
                type="radio"
                checked={scope === "full"}
                onChange={() => setScope("full")}
              />
              Whole book
            </label>
            <Help label="About story scope">
              Whole book analysis may reveal the ending and sends the complete
              story context to the selected model.
            </Help>
          </div>
          <section className="provider-status" aria-live="polite">
            <strong>AI analysis and story writing</strong>
            <label>
              Model
              <select value={provider} onChange={(e) => { setProvider(e.target.value); setAnalysis(null); }}>
                {ps.value?.map((p) => <option value={p.id} key={p.id}>{p.name} · {p.model}{p.remote ? " · remote" : " · local"}</option>)}
              </select>
            </label>
            <span className={connection.startsWith("Connected") ? "provider-ready" : "provider-offline"}>{connection}</span>
            <button type="button" onClick={() => setRetry((x) => x + 1)}>Retry connection / analysis</button>
          </section>
          {remote && (
            <label className="consent-row">
              <input type="checkbox" checked={allow} onChange={(e) => setAllow(e.target.checked)} />
              Send the selected book context to {selectedProvider?.name} for AI analysis and story generation.
            </label>
          )}
          {error && <p role="alert">{error}</p>}
          {!analysis ? (
            error ? <section className="blank" role="alert">
              <h2>Story analysis did not complete</h2>
              <p>{error.replace(/^Error: /, "")}</p>
              <p>Local AI needs Ollama running with its model installed. Remote providers need an API key saved in AI settings.</p>
              <div className="buttons">{backToRead}<Link to="/settings/providers">Configure AI</Link><button type="button" onClick={() => setRetry((x) => x + 1)}>Retry</button></div>
            </section> : <div className="analysis-progress"><p role="status">{analysisStatus} · {analysisSeconds}s</p>{analysisJob&&<button type="button" onClick={cancelAnalysis}>Cancel analysis</button>}</div>
          ) : (
            <>
              <section className="graph-summary">
                <small>Story summary</small>
                <p>{analysis.summary}</p>
                <div>
                  {analysis.characters.map((c) => (
                    <span className="character-chip" key={c}>
                      {c}
                    </span>
                  ))}
                </div>
              </section>
              <h2>Choose a turning point</h2>
              {analysis.scenes.map((s) => (
                <div
                  key={s.id}
                  className={
                    "pivot-option " + (scene === s.at ? "pivot-selected" : "")
                  }
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setScene(s.at); setPremise(`What if ${s.characters[0] || "the protagonist"} ${s.title.toLowerCase()}?`); } }}
                  onClick={() => {
                    setScene(s.at);
                    setPremise(`What if ${s.characters[0] || "the protagonist"} ${s.title.toLowerCase()}?`);
                  }}
                >
                  <small>
                    {s.chapter} · Page {s.at + 1}
                  </small>
                  <strong>{s.title}</strong>
                  <p>{s.summary}</p>
                  <Link to={reader(book, node, s.at)}>Read this scene</Link>
                </div>
              ))}
              <form className="panel form" onSubmit={generate}>
                <label>
                  What changes at this moment?
                  <textarea
                    required
                    minLength={8}
                    maxLength={1600}
                    rows={3}
                    value={premise}
                    onChange={(e) => setPremise(e.target.value)}
                  />
                </label>
                <div className="form-field">
                  <strong>Outline through the new ending</strong>
                  <button type="button" disabled={outlineBusy||!analysis||!connection.startsWith("Connected")||(remote&&!allow)} onClick={suggestOutline}>
                    {outlineBusy?"Suggesting outline…":"Suggest outline with AI"}
                  </button>
                  <textarea
                    aria-label="Outline through the new ending"
                    required
                    minLength={20}
                    maxLength={12000}
                    rows={8}
                    value={outline}
                    onChange={(e) => setOutline(e.target.value)}
                    placeholder="Describe the consequences, turning points, and how the story might conclude."
                  />
                  <span className="quiet" role="status">{outlineStatus}</span>
                </div>
                <p className="quiet">The model receives the selected story analysis, the original opening through this scene, and your outline. It writes the new continuation through a resolved ending.</p>
                <p role="alert">{error}</p>
                <button className="primary" disabled={busy || !analysis || !connection.startsWith("Connected") || (remote && !allow)}>
                  {busy ? "Starting…" : "Generate alternate story with AI"}
                </button>
              </form>
            </>
          )}
        </div>
        <aside className="alternator-aside">
          <small>Selected scene</small>
          <h2>{current?.title || "Choose a scene"}</h2>
          <p>{current?.summary || "Choose a turning point in the story."}</p>
        </aside>
      </div>
      {job && (
        <section className="panel form">
          <h2>
            {draft?.state === "ready"
              ? "Your alternate story is ready"
              : "Writing the alternate story"}
          </h2>
          <p role="status">
            {draft?.state === "failed"
              ? draft.error || "Generation failed."
              : draft?.state === "ready"
                ? "Review it before saving."
                : "Generating a complete story from your approved outline…"}
          </p>
          {draft?.result?.text && (
            <>
              <small>Generated by {draft.result.provider || "AI provider"}{draft.result.model ? " · " + draft.result.model : ""} · Continuation through the new ending</small>
              <div className="prose generated-preview">{draft.result.text}</div>
            </>
          )}
          {draft?.state === "ready" && (
            <div className="buttons">
              <button className="primary" onClick={accept} disabled={busy}>
                {busy ? "Saving…" : "Save and read alternate story"}
              </button>
              <button
                onClick={() => {
                  setJob(null);
                  setDraft(null);
                  setStage("scenes");
                }}
              >
                Revise the outline
              </button>
            </div>
          )}
          {draft?.state === "failed" && (
            <button onClick={() => setRefresh((x) => x + 1)}>
              Check status
            </button>
          )}
        </section>
      )}
    </>
  );
}
