
import {
  useCallback,
  useEffect,
  useState,
  type ChangeEvent,
  type FormEvent,
  type ReactNode,
} from "react";

import {
  Routes,
  Route,
  Navigate,
  Link,
  NavLink,
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";

import {
  api,
  clearSession,
  setSession,
  downloadFile,
  getStoredUser,
} from "./api";

import { Assessment, Team } from "./Workflow";

import {
  ShieldCheck,
  LayoutDashboard,
  Layers,
  FileText,
  LogOut,
  Plus,
  ExternalLink,
  CheckCircle2,
  Search,
  ArrowUpRight,
  RefreshCw,
  Download,
  Save,
  AlertCircle,
  Github,
  ClipboardCheck,
  Users,
  ChevronDown,
  ClipboardList,
  FolderGit2,
  FileSearch,
} from "lucide-react";

/* =========================================================
   TYPES
========================================================= */

type User = {
  id?: string;
  name: string;
  email: string;
  role: string;
  organisation?: string;
};

type EvidenceSource = {
  path?: string;
  kind?: string;
  line_start?: number;
  line_end?: number;
  excerpt?: string;
};

type Evidence = {
  criterion_id: string;
  criterion: string;
  status: string;
  explanation: string;
  sources?: EvidenceSource[] | string[];
  method?: string;
  evaluator_status?: string;
  evaluator_note?: string;
};

type Cohort = {
  id: string;
  name: string;
  description?: string;
  deadline?: string;
  status?: string;
  public_token: string;
};

type Submission = {
  id: string;
  title: string;
  intern_name: string;
  email: string;
  github_url: string;
  description?: string;
  technologies?: string[];
  responsibilities?: string;
  created_at?: string;
  status?: string;
  document_name?: string;
  documentation_text?: string;
  analysis?: any;
};

const REVIEW_STATUSES = [
  "Supported",
  "Partially supported",
  "Insufficient evidence",
  "Unavailable",
  "Conflicting",
] as const;

/* =========================================================
   SHARED UI
========================================================= */

function ErrorMessage({
  children,
}: {
  children?: ReactNode;
}) {
  if (!children) return null;

  return (
    <div className="error" role="alert">
      <AlertCircle size={16} />
      <span>{children}</span>
    </div>
  );
}

function SuccessMessage({
  children,
}: {
  children?: ReactNode;
}) {
  if (!children) return null;

  return (
    <div className="success" role="status">
      <CheckCircle2 size={16} />
      <span>{children}</span>
    </div>
  );
}

function Loading({
  text = "Loading…",
}: {
  text?: string;
}) {
  return (
    <div className="loading">
      <RefreshCw size={17} />
      {text}
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return (
    <div className="empty">
      <Search size={23} />
      <p>{text}</p>
    </div>
  );
}

function Heading({
  title,
  sub,
  action,
}: {
  title: string;
  sub: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        <p>{sub}</p>
      </div>
      {action}
    </div>
  );
}

function formatDate(value?: string) {
  if (!value) return "—";

  const date = new Date(
    /^\d{4}-\d{2}-\d{2}$/.test(value)
      ? `${value}T00:00:00`
      : value
  );

  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString();
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "—";
  }

  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }

  if (Array.isArray(value)) {
    return value.length
      ? value.map((item) => String(item)).join(", ")
      : "None";
  }

  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return "[Object]";
    }
  }

  return String(value);
}

function errorText(error: unknown, fallback: string) {
  return error instanceof Error && error.message
    ? error.message
    : fallback;
}

function plural(count: number, word: string) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

/* =========================================================
   USER SESSION
========================================================= */

function useUser() {
  const [user, setUser] = useState<User | null>(
    () => getStoredUser() as User | null
  );

  return { user, setUser };
}

/* =========================================================
   APPLICATION SHELL
========================================================= */

function Shell({
  user,
  onLogout,
  children,
}: {
  user: User;
  onLogout: () => void;
  children: ReactNode;
}) {
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-icon">
            <ShieldCheck size={20} />
          </span>

          <span>
            InternProof
            <small>Evaluation workspace</small>
          </span>
        </div>

        <nav aria-label="Main">
          <NavLink to="/" end>
            <LayoutDashboard size={17} />
            Overview
          </NavLink>

          <NavLink to="/cohorts">
            <Layers size={17} />
            Cohorts
          </NavLink>

          <NavLink to="/submissions">
            <FileText size={17} />
            Submissions
          </NavLink>

          <NavLink to="/team">
            <Users size={17} />
            Team
          </NavLink>
        </nav>

        <div className="side-bottom">
          <div className="profile">
            <div className="avatar">
              {user.name?.[0]?.toUpperCase() || "U"}
            </div>

            <div>
              <b>{user.name}</b>
              <small>{user.role}</small>
            </div>
          </div>

          <button
            type="button"
            className="nav-button"
            onClick={onLogout}
          >
            <LogOut size={16} />
            Sign out
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <span>
            {user.organisation || "Organisation workspace"}
          </span>

          <span className="online">
            <i />
            Workspace
          </span>
        </header>

        <div className="content">
          {children}
        </div>
      </main>
    </div>
  );
}

/* =========================================================
   AUTHENTICATION
========================================================= */

function Auth({
  onLogin,
}: {
  onLogin: (user: User) => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");

  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    organisation: "",
  });

  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const navigate = useNavigate();

  function change(event: ChangeEvent<HTMLInputElement>) {
    const { name, value } = event.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (busy) return;

    setBusy(true);
    setError("");

    try {
      const endpoint =
        mode === "login" ? "/auth/login" : "/auth/register";

      const payload =
        mode === "login"
          ? {
              email: form.email.trim(),
              password: form.password,
            }
          : {
              name: form.name.trim(),
              email: form.email.trim(),
              password: form.password,
              organisation: form.organisation.trim(),
            };

      const data = await api<any>(endpoint, {
        method: "POST",
        body: JSON.stringify(payload),
      });

      if (!data?.access_token || !data?.user) {
        throw new Error(
          "The server returned an invalid authentication response."
        );
      }

      setSession(data);
      onLogin(data.user);
      navigate("/", { replace: true });
    } catch (error: unknown) {
      setError(
        error instanceof Error
          ? error.message
          : "Authentication failed. Please try again."
      );
    } finally {
      setBusy(false);
    }
  }

  function switchMode() {
    setMode((previous) =>
      previous === "login" ? "register" : "login"
    );
    setError("");
  }

  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <div className="brand auth-brand">
          <span className="brand-icon">
            <ShieldCheck />
          </span>

          <span>
            InternProof
            <small>Evidence-led project evaluation</small>
          </span>
        </div>

        <h1>
          {mode === "login"
            ? "Welcome back"
            : "Create your workspace"}
        </h1>

        <p className="muted">
          {mode === "login"
            ? "Sign in to continue to your evaluation workspace."
            : "Register your organisation administrator account."}
        </p>

        <form onSubmit={submit}>
          {mode === "register" && (
            <>
              <label>
                Full name
                <input
                  name="name"
                  value={form.name}
                  onChange={change}
                  required
                  minLength={2}
                  maxLength={100}
                  autoComplete="name"
                />
              </label>

              <label>
                Organisation
                <input
                  name="organisation"
                  value={form.organisation}
                  onChange={change}
                  required
                  minLength={2}
                  maxLength={120}
                />
              </label>
            </>
          )}

          <label>
            Email address
            <input
              name="email"
              type="email"
              value={form.email}
              onChange={change}
              required
              autoComplete="email"
            />
          </label>

          <label>
            Password
            <input
              name="password"
              type="password"
              value={form.password}
              onChange={change}
              required
              minLength={mode === "register" ? 10 : undefined}
              maxLength={128}
              autoComplete={
                mode === "login"
                  ? "current-password"
                  : "new-password"
              }
            />
          </label>

          <ErrorMessage>{error}</ErrorMessage>

          <button
            type="submit"
            className="primary full"
            disabled={busy}
          >
            {busy
              ? "Please wait…"
              : mode === "login"
                ? "Sign in"
                : "Create account"}
          </button>
        </form>

        <p className="switch">
          {mode === "login"
            ? "New to InternProof?"
            : "Already have an account?"}

          <button type="button" onClick={switchMode}>
            {mode === "login" ? "Create account" : "Sign in"}
          </button>
        </p>

        {mode === "register" && (
          <p className="tiny">
            Use a strong password of at least 10 characters.
          </p>
        )}
      </div>
    </div>
  );
}

/* =========================================================
   DASHBOARD
========================================================= */

function Dashboard() {
  const [stats, setStats] = useState<any>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);

  const load = useCallback(async () => {
    setBusy(true);
    setError("");

    try {
      setStats(await api<any>("/dashboard"));
    } catch (error) {
      setError(errorText(error, "Could not load dashboard."));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const metrics = [
    { label: "Active cohorts", value: stats?.cohorts ?? "—", Icon: Layers },
    { label: "Submissions", value: stats?.submissions ?? "—", Icon: FileText },
    { label: "Analysed", value: stats?.analysed ?? "—", Icon: CheckCircle2 },
    { label: "Reviewed", value: stats?.reviewed ?? "—", Icon: ClipboardCheck },
  ];

  return (
    <>
      <Heading
        title="Overview"
        sub="A clear view of your internship evaluation activity."
        action={
          <button
            type="button"
            className="secondary"
            onClick={load}
            disabled={busy}
          >
            <RefreshCw size={15} />
            Refresh
          </button>
        }
      />

      <ErrorMessage>{error}</ErrorMessage>

      <div className="stats">
        {metrics.map(({ label, value, Icon }) => (
          <div className="stat" key={label}>
            <div className="stat-top">
              <span>{label}</span>
              <Icon size={18} />
            </div>

            <strong>{busy ? "…" : value}</strong>
            <small>Across your organisation</small>
          </div>
        ))}
      </div>

      <div className="panel welcome">
        <div>
          <span className="eyebrow">
            YOUR EVALUATION WORKFLOW
          </span>

          <h2>Evidence first. Human judgement always.</h2>

          <p>
            Collect project submissions, inspect explainable evidence,
            and let evaluators make the final decision.
          </p>

          <Link className="text-link" to="/cohorts">
            Manage cohorts
            <ArrowUpRight size={15} />
          </Link>
        </div>

        <div className="workflow">
          {[
            "Create a cohort",
            "Collect submissions",
            "Analyse repository",
            "Review evidence",
            "Generate report",
          ].map((item, index) => (
            <div className="workflow-row" key={item}>
              <span>{String(index + 1).padStart(2, "0")}</span>
              {item}
            </div>
          ))}
        </div>
      </div>
    </>
  );
}

/* =========================================================
   COHORT MANAGEMENT
========================================================= */

function Cohorts() {
  const [items, setItems] = useState<Cohort[]>([]);
  const [show, setShow] = useState(false);

  const [criteriaText, setCriteriaText] = useState("");

  const [form, setForm] = useState({
    name: "",
    description: "",
    deadline: "",
  });

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setError("");
    setLoading(true);

    try {
      const data = await api<Cohort[]>("/cohorts");
      setItems(Array.isArray(data) ? data : []);
    } catch (error) {
      setError(errorText(error, "Could not load cohorts."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (busy) return;

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await api("/cohorts", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          deadline: form.deadline || null,
          criteria: criteriaText
            .split("\n")
            .filter((line) => line.trim())
            .map((line) => {
              const [name, weight, description] = line
                .split("|")
                .map((item) => item.trim());

              return {
                name,
                weight: Number(weight) || 1,
                description: description || "",
              };
            }),
        }),
      });

      setShow(false);
      setForm({ name: "", description: "", deadline: "" });
      setCriteriaText("");

      setSuccess("Cohort created successfully.");
      await load();
    } catch (error) {
      setError(errorText(error, "Could not create cohort."));
    } finally {
      setBusy(false);
    }
  }

  async function copyLink(publicToken: string) {
    try {
      await navigator.clipboard.writeText(
        `${window.location.origin}/submit/${publicToken}`
      );

      setSuccess("Submission link copied.");
      setError("");
    } catch {
      setError(
        "Could not copy the link. Check browser clipboard permissions."
      );
    }
  }

  return (
    <>
      <Heading
        title="Cohorts"
        sub="Create internship groups and share secure submission links."
        action={
          <button
            type="button"
            className="primary"
            onClick={() => setShow((previous) => !previous)}
          >
            <Plus size={16} />
            New cohort
          </button>
        }
      />

      <ErrorMessage>{error}</ErrorMessage>
      <SuccessMessage>{success}</SuccessMessage>

      {show && (
        <form className="panel form-grid" onSubmit={create}>
          <label>
            Cohort name
            <input
              required
              minLength={2}
              maxLength={120}
              value={form.name}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  name: event.target.value,
                }))
              }
              placeholder="e.g. Full Stack AI – January 2027"
            />
          </label>

          <label>
            Submission deadline
            <input
              type="date"
              value={form.deadline}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  deadline: event.target.value,
                }))
              }
            />
          </label>

          <label className="wide">
            Description
            <textarea
              maxLength={3000}
              value={form.description}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  description: event.target.value,
                }))
              }
              placeholder="Internship scope and submission expectations"
            />
          </label>

          <label className="wide">
            Evaluation criteria
            <textarea
              value={criteriaText}
              onChange={(event) => setCriteriaText(event.target.value)}
              placeholder={
                "Code quality | 2 | Readable, consistent structure\nTesting | 1 | Meaningful automated tests"
              }
            />
            <span className="hint">
              One per line: name | weight | description. Weight defaults to 1.
            </span>
          </label>

          <div className="wide actions">
            <button type="submit" className="primary" disabled={busy}>
              {busy ? "Creating…" : "Create cohort"}
            </button>

            <button
              type="button"
              className="secondary"
              onClick={() => setShow(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="panel">
        <div className="panel-title">
          <h3>All cohorts</h3>
          <span className="count">{items.length} total</span>
        </div>

        {loading ? (
          <Loading text="Loading cohorts…" />
        ) : !items.length ? (
          <Empty text="No cohorts yet. Create your first cohort to start collecting submissions." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Cohort</th>
                  <th>Deadline</th>
                  <th>Status</th>
                  <th>Submission link</th>
                </tr>
              </thead>

              <tbody>
                {items.map((cohort) => (
                  <tr key={cohort.id}>
                    <td>
                      <b>{cohort.name}</b>
                      <small>{cohort.description}</small>
                    </td>

                    <td>{formatDate(cohort.deadline)}</td>

                    <td>
                      <span className="pill">
                        {cohort.status || "Active"}
                      </span>
                    </td>

                    <td>
                      <button
                        type="button"
                        className="copy"
                        onClick={() => void copyLink(cohort.public_token)}
                      >
                        Copy link
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

/* =========================================================
   SUBMISSION LIST
========================================================= */

function Submissions() {
  const [items, setItems] = useState<Submission[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [query, setQuery] = useState("");

  const needle = query.trim().toLowerCase();

  const visible = items.filter((item) =>
    [item.title, item.intern_name, item.email].some((field) =>
      (field || "").toLowerCase().includes(needle)
    )
  );

  const load = useCallback(async () => {
    setBusy(true);
    setError("");

    try {
      const data = await api<Submission[]>("/submissions");
      setItems(Array.isArray(data) ? data : []);
    } catch (error) {
      setError(errorText(error, "Could not load submissions."));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <Heading
        title="Submissions"
        sub="Review intern projects and their evidence-based analysis."
        action={
          <button
            type="button"
            className="secondary"
            onClick={load}
            disabled={busy}
          >
            <RefreshCw size={15} />
            Refresh
          </button>
        }
      />

      <div className="panel">
        <div className="panel-title">
          <h3>Received projects</h3>
          <span className="count">
            {plural(visible.length, "submission")}
          </span>
        </div>

        <ErrorMessage>{error}</ErrorMessage>

        {items.length > 0 && (
          <input
            type="search"
            className="search"
            aria-label="Search submissions"
            placeholder="Search by project, intern or email"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        )}

        {busy ? (
          <Loading text="Loading submissions…" />
        ) : !items.length ? (
          <Empty text="Submissions will appear here when interns use a cohort link." />
        ) : !visible.length ? (
          <Empty text="No submissions match your search." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Intern</th>
                  <th>Submitted</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>

              <tbody>
                {visible.map((submission) => (
                  <tr key={submission.id}>
                    <td>
                      <b>{submission.title}</b>
                      <small>{submission.github_url}</small>
                    </td>

                    <td>
                      {submission.intern_name}
                      <small>{submission.email}</small>
                    </td>

                    <td>{formatDate(submission.created_at)}</td>

                    <td>
                      <span className="pill">
                        {submission.status || "Submitted"}
                      </span>
                    </td>

                    <td>
                      <Link
                        className="text-link"
                        to={`/submissions/${submission.id}`}
                      >
                        Review
                        <ArrowUpRight size={14} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

/* =========================================================
   EVIDENCE SOURCE DISPLAY
========================================================= */

function SourceList({
  sources,
}: {
  sources?: EvidenceSource[] | string[];
}) {
  if (!sources?.length) {
    return <small>No direct file reference recorded.</small>;
  }

  return (
    <div className="source-list">
      {sources.map((source, index) => {
        if (typeof source === "string") {
          return (
            <div
              className="source-item"
              key={`${source}-${index}`}
            >
              <b>{source}</b>
            </div>
          );
        }

        const location = source.path
          ? `${source.path}${
              source.line_start ? `:${source.line_start}` : ""
            }${
              source.line_end &&
              source.line_end !== source.line_start
                ? `–${source.line_end}`
                : ""
            }`
          : "Unknown source";

        return (
          <div
            className="source-item"
            key={`${location}-${index}`}
          >
            <b>{location}</b>

            {source.kind && <small> · {source.kind}</small>}

            {source.excerpt && (
              <pre className="source-excerpt">
                {source.excerpt}
              </pre>
            )}
          </div>
        );
      })}
    </div>
  );
}

/* =========================================================
   EVIDENCE REVIEW CARD
========================================================= */

function EvidenceCard({
  evidence,
  submissionId,
  onSaved,
}: {
  evidence: Evidence;
  submissionId: string;
  onSaved: () => Promise<void>;
}) {
  const [status, setStatus] = useState(
    evidence.evaluator_status || "Pending"
  );

  const [note, setNote] = useState(
    evidence.evaluator_note || ""
  );

  const [busy, setBusy] = useState(false);
  const [success, setSuccess] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setStatus(evidence.evaluator_status || "Pending");
    setNote(evidence.evaluator_note || "");
  }, [evidence.evaluator_status, evidence.evaluator_note]);

  const reviewed = REVIEW_STATUSES.includes(
    evidence.evaluator_status as (typeof REVIEW_STATUSES)[number]
  );

  async function save() {
    if (busy) return;

    if (
      !REVIEW_STATUSES.includes(
        status as (typeof REVIEW_STATUSES)[number]
      )
    ) {
      setError("Choose a valid evaluator decision.");
      return;
    }

    setBusy(true);
    setSuccess("");
    setError("");

    try {
      await api(
        `/submissions/${encodeURIComponent(submissionId)}/review`,
        {
          method: "PATCH",
          body: JSON.stringify({
            criterion_id: evidence.criterion_id,
            status,
            evaluator_note: note,
          }),
        }
      );

      await onSaved();
      setSuccess("Evaluator decision saved.");
    } catch (error) {
      setError(errorText(error, "Could not save evaluator decision."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="evidence">
      <summary className="evidence-summary">
        <div className="finding-title">
          <div>
            <b>{evidence.criterion}</b>
            <small>{evidence.criterion_id}</small>
          </div>

          <div className="finding-status">
            <span className="pill">
              System: {evidence.status}
            </span>

            <span className={`pill ${reviewed ? "reviewed" : ""}`}>
              {reviewed
                ? evidence.evaluator_status
                : "Awaiting review"}
            </span>
          </div>
        </div>

        <span className="finding-toggle">
          <ChevronDown size={15} />
          View evidence and review
        </span>
      </summary>

      <div className="evidence-content">
        <section>
          <h4>What was detected?</h4>
          <p>{evidence.explanation}</p>
        </section>

        <section className="evidence-sources">
          <h4>Supporting repository evidence</h4>
          <SourceList sources={evidence.sources} />
        </section>

        <div className="evidence-method">
          <small>
            Detection method: {evidence.method || "Not specified"}
          </small>
        </div>

        <div className="review-actions">
          <h4>Evaluator verification</h4>

          <label>
            Evaluator decision
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="Pending">Pending</option>

              {REVIEW_STATUSES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>

          <label>
            Evaluation rationale
            <textarea
              value={note}
              maxLength={3000}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Explain what you verified and why this decision is appropriate."
            />
          </label>

          <button
            type="button"
            className="primary"
            onClick={() => void save()}
            disabled={busy || status === "Pending"}
          >
            <Save size={15} />
            {busy ? "Saving…" : "Save decision"}
          </button>

          <ErrorMessage>{error}</ErrorMessage>
          <SuccessMessage>{success}</SuccessMessage>
        </div>
      </div>
    </details>
  );
}

/* =========================================================
   TECHNICAL QUESTION REVIEW
========================================================= */

function QuestionCard({
  question,
  submissionId,
  onSaved,
}: {
  question: any;
  submissionId: string;
  onSaved: () => Promise<void>;
}) {
  const [text, setText] = useState(question.question || "");
  const [approved, setApproved] = useState(Boolean(question.approved));

  const [busy, setBusy] = useState(false);
  const [success, setSuccess] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setText(question.question || "");
    setApproved(Boolean(question.approved));
  }, [question.question, question.approved]);

  async function save() {
    if (busy) return;

    if (!text.trim()) {
      setError("Question cannot be empty.");
      return;
    }

    setBusy(true);
    setSuccess("");
    setError("");

    try {
      await api(
        `/submissions/${encodeURIComponent(submissionId)}/questions`,
        {
          method: "PATCH",
          body: JSON.stringify({
            question_id: question.id,
            approved,
            edited_question: text.trim(),
          }),
        }
      );

      await onSaved();
      setSuccess("Question review saved.");
    } catch (error) {
      setError(errorText(error, "Could not save question review."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="question">
      <div className="question-main">
        <span className="eyebrow">
          {question.type || "Technical question"}
        </span>

        <textarea
          value={text}
          maxLength={2000}
          onChange={(event) => setText(event.target.value)}
        />

        {question.basis && <small>{question.basis}</small>}

        {Array.isArray(question.evidence_paths) &&
          question.evidence_paths.length > 0 && (
            <small>
              Evidence paths: {question.evidence_paths.join(", ")}
            </small>
          )}
      </div>

      <div className="question-controls">
        <label>
          <input
            type="checkbox"
            checked={approved}
            onChange={(event) => setApproved(event.target.checked)}
          />
          Approved for evaluator use
        </label>

        <button
          type="button"
          className="primary"
          onClick={() => void save()}
          disabled={busy}
        >
          {busy ? "Saving…" : "Save question"}
        </button>

        <ErrorMessage>{error}</ErrorMessage>
        <SuccessMessage>{success}</SuccessMessage>
      </div>
    </div>
  );
}

/* =========================================================
   ANALYSIS SUMMARY COMPONENTS
========================================================= */

function AnalysisMetric({
  label,
  value,
}: {
  label: string;
  value: unknown;
}) {
  return (
    <div className="analysis-metric">
      <small>{label}</small>
      <strong>{formatValue(value)}</strong>
    </div>
  );
}

function AnalysisOverview({
  summary,
}: {
  summary: any;
}) {
  const metrics = [
    ["Files inspected", summary?.files_inspected],
    ["Python functions", summary?.python_functions],
    ["Python classes", summary?.python_classes],
    ["JavaScript declarations", summary?.javascript_declarations],
    ["Syntax errors", summary?.python_syntax_errors],
    ["Feature indicators", summary?.feature_indicators],
    ["Claims identified", summary?.claims_identified],
    ["Test paths", summary?.test_paths_detected],
    ["Test functions", summary?.test_functions_detected],
  ].filter(([, value]) => value !== undefined);

  return (
    <section className="panel analysis-overview">
      <div className="panel-title">
        <div>
          <span className="eyebrow">01 · INSPECTION OVERVIEW</span>
          <h3>Repository snapshot</h3>
        </div>

        <span className="pill">
          {summary?.inspection_complete
            ? "Inspection complete"
            : "Inspection incomplete"}
        </span>
      </div>

      <div className="analysis-metrics">
        {metrics.map(([label, value]) => (
          <AnalysisMetric
            key={String(label)}
            label={String(label)}
            value={value}
          />
        ))}
      </div>

      <details className="analysis-technical-details">
        <summary>Technical inspection details</summary>

        <div className="technical-detail-list">
          <div>
            <small>Commit SHA</small>
            <code>{summary?.commit_sha || "Unavailable"}</code>
          </div>

          <div>
            <small>Languages detected</small>
            <b>{formatValue(summary?.languages_detected)}</b>
          </div>

          <div>
            <small>Documentation characters</small>
            <b>{formatValue(summary?.documentation_characters)}</b>
          </div>

          <div>
            <small>Responsibility declaration</small>
            <b>{formatValue(summary?.responsibility_declaration_present)}</b>
          </div>

          <div>
            <small>Evidence method</small>
            <b>{summary?.evidence_method || "Not specified"}</b>
          </div>
        </div>
      </details>
    </section>
  );
}

/* =========================================================
   STRUCTURED REPOSITORY INTELLIGENCE
========================================================= */

type StructuredSectionProps = {
  title: string;
  description: string;
  data: unknown;
  icon?: ReactNode;
  defaultOpen?: boolean;
  maxItems?: number;
};

function StructuredSection({
  title,
  description,
  data,
  icon,
  defaultOpen = false,
  maxItems = 40,
}: StructuredSectionProps) {
  const hasArray = Array.isArray(data);
  const entries = hasArray
    ? data
    : data && typeof data === "object"
      ? Object.entries(data as Record<string, unknown>).map(([key, value]) => ({ key, value }))
      : [];

  const available = hasArray || (data !== null && typeof data === "object");
  const visibleEntries = entries.slice(0, maxItems);

  return (
    <details className="panel repository-data-panel" open={defaultOpen}>
      <summary className="section-summary">
        <div>
          <span className="eyebrow">REPOSITORY INTELLIGENCE</span>
          <h3>{icon && <span className="repository-data-icon">{icon}</span>}{title}</h3>
          <p>{description}</p>
        </div>
        <span className="count">
          {available ? `${entries.length} ${hasArray ? "records" : "fields"}` : "Not returned"}
        </span>
      </summary>

      {!available ? (
        <p className="muted">This analysis response does not contain this section.</p>
      ) : entries.length === 0 ? (
        <p className="muted">No records were returned for this section.</p>
      ) : (
        <div className="repository-data-list">
          {visibleEntries.map((entry: unknown, index: number) => {
            const isRecord = entry !== null && typeof entry === "object" && !Array.isArray(entry);
            const record = isRecord ? entry as Record<string, unknown> : null;
            const label = record
              ? String(record.feature ?? record.claim ?? record.name ?? record.path ?? record.key ?? `Record ${index + 1}`)
              : `Record ${index + 1}`;
            let rendered = "";
            try {
              rendered = JSON.stringify(entry, null, 2);
            } catch {
              rendered = String(entry);
            }

            return (
              <details className="repository-data-item" key={`${label}-${index}`}>
                <summary>
                  <b>{label}</b>
                  {record?.status !== undefined && (
                    <span className="pill">{formatValue(record.status)}</span>
                  )}
                  {record?.verification_status !== undefined && (
                    <span className="pill">{formatValue(record.verification_status)}</span>
                  )}
                </summary>
                <pre className="source-excerpt">{rendered.slice(0, 12000)}{rendered.length > 12000 ? "\n… record truncated for display" : ""}</pre>
              </details>
            );
          })}
          {entries.length > maxItems && (
            <p className="muted">
              Showing the first {maxItems} of {entries.length} records to keep this page responsive.
            </p>
          )}
        </div>
      )}
    </details>
  );
}

function TestAnalysisSection({ data }: { data: unknown }) {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    return (
      <StructuredSection
        title="Test inspection"
        description="Static test-file and test-function observations. Tests are not executed by repository inspection."
        data={data}
      />
    );
  }

  const tests = data as Record<string, unknown>;
  const paths = Array.isArray(tests.test_paths) ? tests.test_paths : [];
  const functions = Array.isArray(tests.test_functions) ? tests.test_functions : [];
  const frameworks = Array.isArray(tests.frameworks_detected) ? tests.frameworks_detected : [];

  return (
    <details className="panel repository-data-panel">
      <summary className="section-summary">
        <div>
          <span className="eyebrow">REPOSITORY INTELLIGENCE</span>
          <h3><ClipboardList size={17} /> Test inspection</h3>
          <p>Static discovery only. No submitted test suite was executed and no coverage was measured.</p>
        </div>
        <span className="count">{functions.length || formatValue(tests.test_function_count)} test functions</span>
      </summary>

      <div className="analysis-metrics">
        <AnalysisMetric label="Test paths" value={paths.length || tests.test_path_count} />
        <AnalysisMetric label="Test functions" value={tests.test_function_count ?? functions.length} />
        <AnalysisMetric label="Assertion indicators" value={tests.assertion_indicators} />
        <AnalysisMetric label="Execution performed" value={tests.execution_performed} />
        <AnalysisMetric label="Coverage measured" value={tests.coverage_measured} />
      </div>

      <div className="technical-detail-list">
        <div><small>Framework indicators</small><b>{formatValue(frameworks)}</b></div>
      </div>

      {paths.length > 0 && (
        <section>
          <h4>Detected test paths</h4>
          <ul>{paths.map((path, index) => <li key={`${String(path)}-${index}`}><code>{String(path)}</code></li>)}</ul>
        </section>
      )}

      {functions.length > 0 && (
        <StructuredSection
          title="Detected test functions"
          description="Function names and source locations detected statically."
          data={functions}
          maxItems={60}
        />
      )}

      {tests.limitations !== undefined && (
        <p className="muted">{formatValue(tests.limitations)}</p>
      )}
    </details>
  );
}

function CallGraphSection({ analysis }: { analysis: any }) {
  const graph = analysis?.call_graph;
  const summary = analysis?.summary || {};
  const nodes = summary.function_call_graph_nodes ?? graph?.node_count ?? graph?.nodes?.length;
  const edges = summary.function_call_graph_edges ?? graph?.edge_count ?? graph?.edges?.length;

  return (
    <details className="panel repository-data-panel">
      <summary className="section-summary">
        <div>
          <span className="eyebrow">RELATIONSHIP ANALYSIS</span>
          <h3><FolderGit2 size={17} /> Python call graph</h3>
          <p>Conservative static relationships; an edge does not prove that a call ran at runtime.</p>
        </div>
        <span className="count">{nodes ?? "—"} nodes · {edges ?? "—"} edges</span>
      </summary>

      <div className="analysis-metrics">
        <AnalysisMetric label="Graph nodes" value={nodes} />
        <AnalysisMetric label="Graph edges" value={edges} />
      </div>

      {graph ? (
        <pre className="source-excerpt">{JSON.stringify(graph, null, 2).slice(0, 20000)}</pre>
      ) : (
        <p className="muted">
          The stored analysis contains graph summary counts when available, but does not include a separate call_graph object. Detailed node and edge records cannot be displayed from this response.
        </p>
      )}
    </details>
  );
}

/* =========================================================
   SUBMISSION DETAIL
========================================================= */

function SubmissionDetail() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [submission, setSubmission] = useState<Submission | null>(null);

  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const load = useCallback(async () => {
    if (!id) {
      setError("Submission ID is missing.");
      setLoading(false);
      return;
    }

    setLoading(true);
    setError("");

    try {
      const data = await api<Submission>(
        `/submissions/${encodeURIComponent(id)}`
      );

      setSubmission(data);
    } catch (error) {
      setError(errorText(error, "Could not load submission."));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function analyse() {
    if (busy || !id) return;

    if (
      submission?.analysis &&
      !window.confirm(
        "Re-running analysis clears reviews, answers and viva results. Continue?"
      )
    ) {
      return;
    }

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await api(
        `/submissions/${encodeURIComponent(id)}/analyse`,
        { method: "POST" }
      );

      await load();
      setSuccess("Repository analysis completed.");
    } catch (error) {
      setError(errorText(error, "Repository analysis failed."));
    } finally {
      setBusy(false);
    }
  }

  async function generateReport() {
    if (!id || downloading) return;

    setDownloading(true);
    setError("");
    setSuccess("");

    try {
      await downloadFile(
        `/submissions/${encodeURIComponent(id)}/report`,
        `internproof-${id}.pdf`
      );

      setSuccess("PDF report downloaded successfully.");
    } catch (error) {
      setError(errorText(error, "Could not generate PDF report."));
    } finally {
      setDownloading(false);
    }
  }

  if (loading && !submission) {
    return <Loading text="Loading submission…" />;
  }

  if (!submission) {
    return (
      <>
        <ErrorMessage>
          {error || "Submission not found."}
        </ErrorMessage>

        <button
          type="button"
          className="secondary"
          onClick={() => navigate("/submissions")}
        >
          Back to submissions
        </button>
      </>
    );
  }

  const analysis = submission.analysis;

  const evidence: Evidence[] = Array.isArray(analysis?.evidence)
    ? analysis.evidence
    : [];

  const questions = Array.isArray(analysis?.questions)
    ? analysis.questions
    : [];

  const reviewedCount = evidence.filter((item) =>
    REVIEW_STATUSES.includes(
      item.evaluator_status as (typeof REVIEW_STATUSES)[number]
    )
  ).length;

  const allReviewed =
    evidence.length > 0 &&
    reviewedCount === evidence.length;

  return (
    <>
      <Heading
        title={submission.title}
        sub={`${submission.intern_name} · ${submission.email}`}
        action={
          <button
            type="button"
            className="secondary"
            onClick={() => navigate("/submissions")}
          >
            Back
          </button>
        }
      />

      <ErrorMessage>{error}</ErrorMessage>
      <SuccessMessage>{success}</SuccessMessage>

      {/* PROJECT INFORMATION */}

      <div className="panel project-meta">
        <div>
          <small>Repository</small>

          <a
            href={submission.github_url}
            target="_blank"
            rel="noreferrer"
          >
            <Github size={14} />
            {submission.github_url}
            <ExternalLink size={13} />
          </a>
        </div>

        <div>
          <small>Technologies</small>
          <b>
            {(submission.technologies || []).join(", ") ||
              "Not specified"}
          </b>
        </div>

        <div>
          <small>Submission date</small>
          <b>{formatDate(submission.created_at)}</b>
        </div>
      </div>

      {/* COLLAPSIBLE STUDENT DETAILS */}

      <details className="panel submission-details">
        <summary className="section-summary">
          <div>
            <h3>Student submission details</h3>
            <p>
              Review the intern's claims and original documentation.
            </p>
          </div>

          <span className="count">View details</span>
        </summary>

        <div className="submission-detail-content">
          <div>
            <h4>Project description</h4>
            <p>{submission.description || "Not provided."}</p>
          </div>

          <div>
            <h4>Claimed responsibilities</h4>
            <p>{submission.responsibilities || "Not provided."}</p>
          </div>

          <div>
            <h4>Student-submitted documentation</h4>

            {submission.documentation_text?.trim() ? (
              <div className="doc-text">
                {submission.documentation_text}
              </div>
            ) : (
              <p className="muted">
                No documentation text was provided.
              </p>
            )}

            {submission.document_name && (
              <small>
                Attached document: {submission.document_name}
              </small>
            )}
          </div>
        </div>
      </details>

      {/* ANALYSIS WORKSPACE */}

      <section className="analysis-workspace">
        <div className="analysis-header">
          <div>
            <span className="eyebrow">
              REPOSITORY INTELLIGENCE
            </span>

            <h2>Repository analysis</h2>

            <p>
              Inspect repository observations, review supporting
              evidence and record evaluator decisions.
            </p>
          </div>

          <button
            type="button"
            className="primary"
            onClick={() => void analyse()}
            disabled={busy}
          >
            <RefreshCw size={15} />
            {busy ? "Analysing…" : analysis ? "Re-run analysis" : "Run analysis"}
          </button>
        </div>

        {!analysis ? (
          <div className="panel">
            <div className="empty-analysis">
              <FileSearch size={34} />
              <h3>Analysis not yet available</h3>
              <p>
                Run repository analysis to generate structured
                observations and traceable evidence findings.
              </p>
            </div>
          </div>
        ) : (
          <>
            {/* SECTION 1: OVERVIEW */}

            <AnalysisOverview summary={analysis.summary || {}} />

            {/* SECTION 2: LIMITATIONS */}

            {(analysis.summary?.limitations ||
              analysis.summary?.inspection_warnings?.length > 0) && (
              <div className="notice analysis-notice">
                <div className="notice-heading">
                  <AlertCircle size={18} />
                  <h3>Inspection limitations</h3>
                </div>

                {analysis.summary?.limitations && (
                  <p>{analysis.summary.limitations}</p>
                )}

                {Array.isArray(
                  analysis.summary?.inspection_warnings
                ) &&
                  analysis.summary.inspection_warnings.length > 0 && (
                    <ul>
                      {analysis.summary.inspection_warnings.map(
                        (warning: string, index: number) => (
                          <li key={`${warning}-${index}`}>
                            {warning}
                          </li>
                        )
                      )}
                    </ul>
                  )}
              </div>
            )}

            {/* REPOSITORY INTELLIGENCE DETAILS */}

            <CallGraphSection analysis={analysis} />

            <StructuredSection
              title="Feature indicators"
              description="Source-pattern matches are candidate implementation evidence, not proof that a feature works correctly."
              data={analysis.features}
              icon={<CheckCircle2 size={17} />}
            />

            <TestAnalysisSection data={analysis.tests} />

            <StructuredSection
              title="Student claims"
              description="Claim-to-source comparisons remain pending evaluator verification; repository patterns do not establish authorship."
              data={analysis.claims}
              icon={<ClipboardCheck size={17} />}
            />

            <StructuredSection
              title="Architecture observations"
              description="Candidate architecture observations and their source references."
              data={analysis.architecture}
              icon={<Layers size={17} />}
            />

            <StructuredSection
              title="Repository declarations"
              description="Statically detected functions, classes and other declarations. Large lists are limited in the initial view."
              data={analysis.declarations}
              icon={<FileSearch size={17} />}
              maxItems={50}
            />

            {/* SECTION 3: EVIDENCE FINDINGS */}

            <div className="panel findings-panel">
              <div className="panel-title">
                <div>
                  <span className="eyebrow">
                    02 · REPOSITORY FINDINGS
                  </span>

                  <h3>Evidence assessment</h3>

                  <p>
                    Open each criterion to inspect its explanation,
                    repository references and evaluator controls.
                  </p>
                </div>

                <span className="count">
                  {evidence.length} criteria
                </span>
              </div>

              <div className="review-progress">
                <div className="progress-heading">
                  <b>Evaluator decisions recorded</b>
                  <span>
                    {reviewedCount} / {evidence.length}
                  </span>
                </div>

                <progress
                  value={reviewedCount}
                  max={Math.max(evidence.length, 1)}
                />

                <small>
                  System findings and evaluator decisions are separate.
                  A detected indicator does not establish correctness,
                  authorship or individual contribution.
                </small>
              </div>

              {!evidence.length ? (
                <Empty text="No evidence findings were returned." />
              ) : (
                <div className="evidence-list">
                  {evidence.map((item) => (
                    <EvidenceCard
                      key={item.criterion_id}
                      evidence={item}
                      submissionId={id || ""}
                      onSaved={load}
                    />
                  ))}
                </div>
              )}
            </div>

            {/* SECTION 4: AI INTERPRETATION */}

            {analysis.ai_assessment && (
              <details className="panel ai-panel">
                <summary className="section-summary">
                  <div>
                    <span className="eyebrow">
                      03 · OPTIONAL AI REVIEW
                    </span>

                    <h3>AI interpretation</h3>

                    <p>
                      Supplementary interpretation, not an evaluator decision.
                    </p>
                  </div>

                  <span className="count">
                    {analysis.ai_assessment.status}
                  </span>
                </summary>

                <div className="ai-content">
                  <p>
                    {analysis.ai_assessment.message ||
                      analysis.ai_assessment.result?.overview ||
                      "AI interpretation is not available."}
                  </p>

                  {Array.isArray(
                    analysis.ai_assessment.result?.strengths
                  ) &&
                    analysis.ai_assessment.result.strengths.length > 0 && (
                      <>
                        <h4>Potential strengths</h4>

                        <ul>
                          {analysis.ai_assessment.result.strengths.map(
                            (item: string, index: number) => (
                              <li key={`${item}-${index}`}>{item}</li>
                            )
                          )}
                        </ul>
                      </>
                    )}

                  {Array.isArray(
                    analysis.ai_assessment.result?.gaps
                  ) &&
                    analysis.ai_assessment.result.gaps.length > 0 && (
                      <>
                        <h4>Potential gaps</h4>

                        <ul>
                          {analysis.ai_assessment.result.gaps.map(
                            (item: string, index: number) => (
                              <li key={`${item}-${index}`}>{item}</li>
                            )
                          )}
                        </ul>
                      </>
                    )}
                </div>
              </details>
            )}

            {/* SECTION 5: TECHNICAL QUESTIONS */}

            <div className="panel questions-panel">
              <div className="panel-title">
                <div>
                  <span className="eyebrow">
                    04 · STUDENT VERIFICATION
                  </span>

                  <h3>Technical questions</h3>

                  <p>
                    Review questions generated from repository observations.
                    Approve relevant questions for evaluator use.
                  </p>
                </div>

                <span className="count">
                  {questions.length} questions
                </span>
              </div>

              {!questions.length ? (
                <Empty text="No technical questions have been suggested." />
              ) : (
                questions.map((question: any) => (
                  <QuestionCard
                    key={question.id}
                    question={question}
                    submissionId={id || ""}
                    onSaved={load}
                  />
                ))
              )}
            </div>

            {/* SECTION 6: HUMAN ASSESSMENT */}

            <div className="panel assessment-panel">
              <span className="eyebrow">
                05 · HUMAN EVALUATION
              </span>

              <h3>Evaluator assessment</h3>

              <p>
                Use repository evidence, student explanations and
                independent verification when assigning competency ratings.
              </p>

              <Assessment key={id} data={submission} reload={load} />
            </div>

            {/* SECTION 7: REPORT */}

            <div className="panel report-panel">
              <span className="eyebrow">
                06 · FINAL REPORT
              </span>

              <h3>Evaluation report</h3>

              <p>
                {allReviewed
                  ? "All evidence criteria have evaluator decisions recorded."
                  : `${reviewedCount} of ${evidence.length} evidence criteria have evaluator decisions recorded.`}
              </p>

              <small>
                Recorded decisions do not independently certify
                authorship, runtime correctness or individual competence.
              </small>

              <div className="actions">
                <button
                  type="button"
                  className="primary"
                  onClick={() => void generateReport()}
                  disabled={downloading}
                >
                  <Download size={15} />
                  {downloading
                    ? "Preparing report…"
                    : "Generate PDF report"}
                </button>
              </div>
            </div>
          </>
        )}
      </section>
    </>
  );
}

/* =========================================================
   PUBLIC SUBMISSION PORTAL
========================================================= */

function PublicSubmit() {
  const { token } = useParams();

  const [cohort, setCohort] = useState<any>(null);

  const [form, setForm] = useState({
    intern_name: "",
    email: "",
    title: "",
    description: "",
    github_url: "",
    technologies: "",
    responsibilities: "",
    github_username: "",
    documentation_text: "",
  });

  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    async function load() {
      if (!token) {
        setError("Invalid submission link.");
        setLoading(false);
        return;
      }

      try {
        const data = await api<any>(
          `/public/cohorts/${encodeURIComponent(token)}`
        );

        if (active) setCohort(data);
      } catch (error: unknown) {
        if (active) {
          setError(errorText(error, "Could not load this cohort."));
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [token]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (busy || message || !token) return;

    setBusy(true);
    setError("");

    try {
      const data = await api<any>("/submissions", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          cohort_token: token,
          technologies: form.technologies
            .split(",")
            .map((item) => item.trim())
            .filter(Boolean),
        }),
      });

      setMessage(
        data?.message ||
          "Your project has been submitted successfully."
      );
    } catch (error) {
      setError(errorText(error, "Could not submit your project."));
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="public-page">
        <div className="public-card">
          <Loading text="Loading submission form…" />
        </div>
      </div>
    );
  }

  return (
    <div className="public-page">
      <div className="public-card">
        <div className="brand">
          <span className="brand-icon">
            <ShieldCheck />
          </span>

          <span>
            InternProof
            <small>Project submission portal</small>
          </span>
        </div>

        {cohort ? (
          <>
            <h1>{cohort.name}</h1>

            <p className="muted">{cohort.description}</p>

            {cohort.deadline && (
              <p className="tiny">
                Submission deadline: {formatDate(cohort.deadline)}
              </p>
            )}

            {message ? (
              <div className="success">
                <CheckCircle2 size={17} />
                {message}
              </div>
            ) : (
              <form onSubmit={submit} className="public-form">
                <label>
                  Your name
                  <input
                    required
                    minLength={2}
                    maxLength={100}
                    value={form.intern_name}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        intern_name: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  Email
                  <input
                    type="email"
                    required
                    value={form.email}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        email: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  Project title
                  <input
                    required
                    minLength={3}
                    maxLength={160}
                    value={form.title}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        title: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  Project description
                  <textarea
                    required
                    minLength={20}
                    maxLength={5000}
                    value={form.description}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        description: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  Your GitHub username
                  <input
                    value={form.github_username}
                    maxLength={39}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        github_username: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  Public GitHub repository URL
                  <input
                    type="url"
                    required
                    placeholder="https://github.com/owner/repository"
                    value={form.github_url}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        github_url: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  Technologies (comma separated)
                  <input
                    value={form.technologies}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        technologies: event.target.value,
                      }))
                    }
                    placeholder="React, Python, FastAPI"
                  />
                </label>

                <label>
                  My responsibilities / contribution
                  <textarea
                    required
                    minLength={10}
                    maxLength={3000}
                    value={form.responsibilities}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        responsibilities: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  Documentation text (optional)
                  <textarea
                    maxLength={100000}
                    value={form.documentation_text}
                    onChange={(event) =>
                      setForm((previous) => ({
                        ...previous,
                        documentation_text: event.target.value,
                      }))
                    }
                  />
                </label>

                <ErrorMessage>{error}</ErrorMessage>

                <button
                  type="submit"
                  className="primary full"
                  disabled={busy}
                >
                  {busy ? "Submitting…" : "Submit project"}
                </button>
              </form>
            )}
          </>
        ) : (
          <ErrorMessage>
            {error || "This submission link is unavailable."}
          </ErrorMessage>
        )}

        <p className="tiny">
          Submit only work you are authorised to share.
          Repository contents are inspected statically and
          are not executed.
        </p>
      </div>
    </div>
  );
}

/* =========================================================
   ROOT APPLICATION
========================================================= */

function hasStoredToken(): boolean {
  try {
    return Boolean(window.localStorage.getItem("ip_token"));
  } catch {
    return false;
  }
}

export default function App() {
  const { user, setUser } = useUser();

  const [checking, setChecking] = useState(hasStoredToken);

  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    let active = true;

    function handleUnauthorized() {
      clearSession();

      if (active) {
        setUser(null);
        navigate("/login", { replace: true });
      }
    }

    window.addEventListener(
      "internproof:unauthorized",
      handleUnauthorized
    );

    async function validateSession() {
      if (!hasStoredToken()) {
        if (active) setChecking(false);
        return;
      }

      try {
        const currentUser = await api<User>("/auth/me");

        if (active) setUser(currentUser);
      } catch {
        clearSession();

        if (active) setUser(null);
      } finally {
        if (active) setChecking(false);
      }
    }

    void validateSession();

    return () => {
      active = false;

      window.removeEventListener(
        "internproof:unauthorized",
        handleUnauthorized
      );
    };
  }, [navigate, setUser]);

  function logout() {
    clearSession();
    setUser(null);
    navigate("/login", { replace: true });
  }

  if (location.pathname.startsWith("/submit/")) {
    return (
      <Routes>
        <Route
          path="/submit/:token"
          element={<PublicSubmit />}
        />

        <Route
          path="*"
          element={<Navigate to="/login" replace />}
        />
      </Routes>
    );
  }

  if (checking) {
    return <Loading text="Loading InternProof…" />;
  }

  if (!user) {
    return (
      <Routes>
        <Route
          path="/login"
          element={<Auth onLogin={setUser} />}
        />

        <Route
          path="*"
          element={<Navigate to="/login" replace />}
        />
      </Routes>
    );
  }

  return (
    <Shell user={user} onLogout={logout}>
      <Routes>
        <Route path="/" element={<Dashboard />} />

        <Route path="/cohorts" element={<Cohorts />} />

        <Route
          path="/submissions"
          element={<Submissions />}
        />

        <Route path="/team" element={<Team />} />

        <Route
          path="/submissions/:id"
          element={<SubmissionDetail />}
        />

        <Route
          path="*"
          element={<Navigate to="/" replace />}
        />
      </Routes>
    </Shell>
  );
}
