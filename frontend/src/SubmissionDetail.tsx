import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, downloadFile } from "./api";
import { Assessment } from "./Workflow";

const DECISIONS = ["Supported", "Partially supported", "Insufficient evidence", "Unavailable", "Conflicting"];
const TABS = ["Findings", "Questions", "Assessment", "Submission details"];
const REPO = ["features", "tests", "claims", "architecture", "declarations", "call_graph"];

const decided = (e: any) => DECISIONS.includes(e.evaluator_status);
const why = (e: unknown) => (e instanceof Error && e.message) || "Request failed.";
const label = (k: string) => (k.charAt(0).toUpperCase() + k.slice(1)).replace(/_/g, " ");
const show = (v: unknown) =>
  Array.isArray(v) ? v.join(", ") || "None" : v && typeof v === "object" ? JSON.stringify(v) : String(v ?? "—");

export default function SubmissionDetail() {
  const { id = "" } = useParams();
  return <Review key={id} id={id} />;
}

function Review({ id }: { id: string }) {
  const [data, setData] = useState<any>(null);
  const [tab, setTab] = useState(TABS[0]);
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const path = `/submissions/${encodeURIComponent(id)}`;

  const load = useCallback(async () => {
    try { setData(await api<any>(path)); }
    catch (e) { setError(why(e)); }
  }, [path]);

  useEffect(() => { void load(); }, [load]);

  async function run(name: string, task: () => Promise<unknown>) {
    setBusy(name);
    setError("");
    try { await task(); }
    catch (e) { setError(why(e)); }
    finally { setBusy(""); }
  }

  function analyse() {
    if (data.analysis && !window.confirm("Re-running analysis clears reviews, answers and viva results. Continue?")) return;
    void run("analyse", async () => {
      await api(`${path}/analyse`, { method: "POST" });
      setSelected("");
      await load();
    });
  }

  if (!data) {
    return error
      ? <div className="error" role="alert">{error} <Link to="/submissions">Back to submissions</Link></div>
      : <div className="loading">Loading submission…</div>;
  }

  const analysis = data.analysis;
  const evidence: any[] = analysis?.evidence || [];
  const questions: any[] = analysis?.questions || [];
  const summary = analysis?.summary || {};
  const ai = analysis?.ai_assessment;
  const done = evidence.filter(decided).length;
  const left = evidence.length - done;
  const current = selected || (evidence.find((e) => !decided(e)) || evidence[0])?.criterion_id;

  async function saved(criterion: string) {
    await load();
    const next = evidence.find((e) => e.criterion_id !== criterion && !decided(e));
    setSelected(next?.criterion_id || criterion);
  }

  return (
    <>
      <Link className="text-link" to="/submissions">Back to submissions</Link>

      <header className="rv-head">
        <div>
          <h1>{data.title}</h1>
          <p>{data.intern_name}, {data.email}</p>
          <a href={data.github_url} target="_blank" rel="noreferrer">{data.github_url}</a>
        </div>
        <div className="actions">
          <button type="button" className="secondary" onClick={analyse} disabled={!!busy}>
            {busy === "analyse" ? "Analysing…" : analysis ? "Re-run analysis" : "Run analysis"}
          </button>
          {analysis && (
            <button type="button" className="primary" disabled={!!busy}
              onClick={() => void run("report", () => downloadFile(`${path}/report`, `internproof-${id}.pdf`))}>
              {busy === "report" ? "Preparing…" : "Download report"}
            </button>
          )}
        </div>
      </header>

      {error && <div className="error" role="alert">{error}</div>}

      {analysis && (
        <div className="rv-progress">
          <b>{done} of {evidence.length} reviewed</b>
          <progress value={done} max={evidence.length || 1} />
          <span>{left > 0 ? `${left} still unreviewed for the report` : "Static inspection only"}</span>
        </div>
      )}

      {(summary.limitations || summary.inspection_warnings?.length > 0) && (
        <details className="notice">
          <summary>Inspection limitations and warnings</summary>
          <p>{summary.limitations}</p>
          <ul>{summary.inspection_warnings?.map((w: string, i: number) => <li key={i}>{w}</li>)}</ul>
        </details>
      )}

      <nav className="rv-tabs" aria-label="Review sections">
        {TABS.map((t) => (
          <button type="button" key={t} aria-current={tab === t} onClick={() => setTab(t)}>{t}</button>
        ))}
      </nav>

      {/* Sections stay mounted so unsaved notes survive tab changes. */}
      <section hidden={tab !== "Findings"}>
        {!evidence.length ? (
          <div className="empty">{analysis ? "No findings were returned." : "Run analysis to see findings."}</div>
        ) : (
          <div className="rv-split">
            <ul className="rv-list">
              {evidence.map((e) => (
                <li key={e.criterion_id}>
                  <button type="button" aria-current={current === e.criterion_id} onClick={() => setSelected(e.criterion_id)}>
                    <b>{e.criterion}</b>
                    <span>System: {e.status}</span>
                    <small className={decided(e) ? "done" : "todo"}>
                      {decided(e) ? `✓ ${e.evaluator_status}` : "Needs review"}
                    </small>
                  </button>
                </li>
              ))}
            </ul>
            {evidence.map((e) => (
              <div key={e.criterion_id} hidden={current !== e.criterion_id}>
                <Finding item={e} path={path} onSaved={saved} />
              </div>
            ))}
          </div>
        )}
        {ai && (
          <details className="panel rv-ai">
            <summary>AI interpretation ({ai.status}), not an evaluator decision</summary>
            <p>{ai.message || ai.result?.overview || "Not available."}</p>
            {["strengths", "gaps"].map((k) => ai.result?.[k]?.length > 0 && (
              <div key={k}>
                <h4>Potential {k}</h4>
                <ul>{ai.result[k].map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
              </div>
            ))}
          </details>
        )}
      </section>

      <section className="panel" hidden={tab !== "Questions"}>
        {!questions.length && <div className="empty">No questions suggested yet.</div>}
        {questions.map((q) => <Question key={q.id} q={q} path={path} onSaved={load} />)}
      </section>

      <section className="panel" hidden={tab !== "Assessment"}>
        {analysis ? <Assessment data={data} reload={load} /> : <div className="empty">Run analysis first.</div>}
      </section>

      <section className="panel" hidden={tab !== "Submission details"}>
        <h3>Claimed responsibilities</h3>
        <p>{data.responsibilities || "Not provided"}</p>
        <h3>Project description</h3>
        <p>{data.description || "Not provided"}</p>
        <h3>Technologies</h3>
        <p>{data.technologies?.join(", ") || "Not specified"}</p>
        <h3>Documentation</h3>
        <div className="doc-text">{data.documentation_text?.trim() || "Not provided"}</div>
        {data.document_name && <p>Attached document: {data.document_name}</p>}

        {analysis && (
          <>
            <details className="rv-repo">
              <summary>Repository summary</summary>
              <div className="technical-detail-list">
                {Object.entries(summary)
                  .filter(([k]) => k !== "limitations" && k !== "inspection_warnings")
                  .map(([k, v]) => <div key={k}><small>{label(k)}</small><b>{show(v)}</b></div>)}
              </div>
            </details>
            {REPO.filter((k) => analysis[k]).map((k) => (
              <details className="rv-repo" key={k}>
                <summary>{label(k)}</summary>
                <pre className="source-excerpt">{JSON.stringify(analysis[k], null, 2).slice(0, 20000)}</pre>
              </details>
            ))}
          </>
        )}
      </section>
    </>
  );
}

function Finding({ item, path, onSaved }: { item: any; path: string; onSaved: (id: string) => Promise<void> }) {
  const [status, setStatus] = useState<string>(item.evaluator_status || "");
  const [note, setNote] = useState<string>(item.evaluator_note || "");
  const [state, setState] = useState("");

  async function save() {
    setState("Saving…");
    try {
      await api(`${path}/review`, {
        method: "PATCH",
        body: JSON.stringify({ criterion_id: item.criterion_id, status, evaluator_note: note }),
      });
      setState("Decision saved.");
      await onSaved(item.criterion_id);
    } catch (e) {
      setState(why(e));
    }
  }

  return (
    <article className="rv-finding">
      <h2>{item.criterion}</h2>
      <h4>What the system found ({item.status})</h4>
      <p>{item.explanation}</p>

      <h4>Code evidence</h4>
      {!item.sources?.length && <p className="muted">No direct file reference recorded.</p>}
      <div className="source-list">
        {item.sources?.map((s: any, i: number) => (
          <div className="source-item" key={i}>
            <b>
              {typeof s === "string" ? s : s.path || "Unknown source"}
              {s.line_start ? `:${s.line_start}` : ""}
              {s.line_end && s.line_end !== s.line_start ? `–${s.line_end}` : ""}
            </b>
            {s.excerpt && <pre className="source-excerpt">{s.excerpt}</pre>}
          </div>
        ))}
      </div>
      <p className="hint">Method: {item.method || "Not specified"}</p>

      <div className="review-actions">
        <label>
          Your decision
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="" disabled>Choose a decision</option>
            {DECISIONS.map((d) => <option key={d}>{d}</option>)}
          </select>
        </label>
        <label>
          Note
          <textarea maxLength={3000} value={note} onChange={(e) => setNote(e.target.value)}
            placeholder="What did you verify?" />
        </label>
        <button type="button" className="primary" onClick={() => void save()}
          disabled={!DECISIONS.includes(status) || state === "Saving…"}>Save and next</button>
        <span role="status">{state}</span>
      </div>
    </article>
  );
}

function Question({ q, path, onSaved }: { q: any; path: string; onSaved: () => Promise<void> }) {
  const [text, setText] = useState<string>(q.question || "");
  const [approved, setApproved] = useState(Boolean(q.approved));
  const [state, setState] = useState("");

  async function save() {
    setState("Saving…");
    try {
      await api(`${path}/questions`, {
        method: "PATCH",
        body: JSON.stringify({ question_id: q.id, approved, edited_question: text.trim() }),
      });
      await onSaved();
      setState("Question saved.");
    } catch (e) {
      setState(why(e));
    }
  }

  return (
    <div className="question">
      <div className="question-main">
        <h4>{q.type || "Technical question"}</h4>
        <textarea aria-label="Question" maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} />
        <small>{q.basis} {q.evidence_paths?.join(", ")}</small>
      </div>
      <div className="question-controls">
        <label>
          <input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
          Approved for evaluator use
        </label>
        <button type="button" className="secondary" onClick={() => void save()}
          disabled={!text.trim() || state === "Saving…"}>Save question</button>
        <span role="status">{state}</span>
      </div>
    </div>
  );
}