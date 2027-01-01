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

  // A date without a time is read as local, so it does not shift a day.
  const date = new Date(
    /^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T00:00:00` : value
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
  const [mode, setMode] = useState<"login" | "register">(
    "login"
  );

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
      // Login and registration have different request schemas.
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

          <button
            type="button"
            onClick={switchMode}
          >
            {mode === "login"
              ? "Create account"
              : "Sign in"}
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
    {
      label: "Active cohorts",
      value: stats?.cohorts ?? "—",
      Icon: Layers,
    },
    {
      label: "Submissions",
      value: stats?.submissions ?? "—",
      Icon: FileText,
    },
    {
      label: "Analysed",
      value: stats?.analysed ?? "—",
      Icon: CheckCircle2,
    },
    {
      label: "Reviewed",
      value: stats?.reviewed ?? "—",
      Icon: ClipboardCheck,
    },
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

          <h2>
            Evidence first. Human judgement always.
          </h2>

          <p>
            Collect project submissions, inspect explainable
            evidence, and let evaluators make the final decision.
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
              <span>
                {String(index + 1).padStart(2, "0")}
              </span>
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
          criteria: criteriaText.split("\n").filter((l) => l.trim()).map((l) => {
            const [name, weight, description] = l.split("|").map((x) => x.trim());
            return { name, weight: Number(weight) || 1, description: description || "" };
          }),
        }),
      });

      setShow(false);

      setForm({
        name: "",
        description: "",
        deadline: "",
      });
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
        <form
          className="panel form-grid"
          onSubmit={create}
        >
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
              placeholder="e.g. Full Stack AI – December 2026"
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
              placeholder={"Code quality | 2 | Readable, consistent structure\nTesting | 1 | Meaningful automated tests"}
            />
            <span className="hint">
              One per line: name | weight | description. Weight defaults to 1.
            </span>
          </label>

          <div className="wide actions">
            <button
              type="submit"
              className="primary"
              disabled={busy}
            >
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

          <span className="count">
            {items.length} total
          </span>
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
                        onClick={() =>
                          void copyLink(cohort.public_token)
                        }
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
    return (
      <small>No direct file reference recorded.</small>
    );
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
              source.line_start
                ? `:${source.line_start}`
                : ""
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

            {source.kind && (
              <small> · {source.kind}</small>
            )}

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
   EVIDENCE REVIEW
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
  }, [
    evidence.evaluator_status,
    evidence.evaluator_note,
  ]);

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
    <div className="evidence">
      <div className="evidence-main">
        <b>{evidence.criterion}</b>

        <span className="pill">
          System: {evidence.status}
        </span>

        <p>{evidence.explanation}</p>

        <div className="evidence-sources">
          <b>Evidence references</b>
          <SourceList sources={evidence.sources} />
        </div>

        <small>
          Method: {evidence.method || "Not specified"}
        </small>
      </div>

      <div className="review-actions">
        <label>
          Evaluator decision

          <select
            value={status}
            onChange={(event) =>
              setStatus(event.target.value)
            }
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
          Evaluator note

          <textarea
            value={note}
            maxLength={3000}
            onChange={(event) =>
              setNote(event.target.value)
            }
            placeholder="Record the reasoning behind this decision."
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
  const [text, setText] = useState(
    question.question || ""
  );

  const [approved, setApproved] = useState(
    Boolean(question.approved)
  );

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
          onChange={(event) =>
            setText(event.target.value)
          }
        />

        {question.basis && (
          <small>{question.basis}</small>
        )}

        {Array.isArray(question.evidence_paths) &&
          question.evidence_paths.length > 0 && (
            <small>
              Evidence paths:{" "}
              {question.evidence_paths.join(", ")}
            </small>
          )}
      </div>

      <div className="question-controls">
        <label>
          <input
            type="checkbox"
            checked={approved}
            onChange={(event) =>
              setApproved(event.target.checked)
            }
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
   SUBMISSION DETAIL
========================================================= */

function SubmissionDetail() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [submission, setSubmission] =
    useState<Submission | null>(null);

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
  const evidence: Evidence[] = Array.isArray(
    analysis?.evidence
  )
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
          <small>Responsibilities</small>
          <b>
            {submission.responsibilities || "Not provided"}
          </b>
        </div>
      </div>

      {/* STUDENT-SUBMITTED DOCUMENTATION */}

      <div className="panel">
        <div className="panel-title">
          <div>
            <h3>Student-submitted documentation</h3>
            <p>
              Documentation provided by the student in the original submission.
            </p>
          </div>
          <span className="count">
            {submission.documentation_text?.trim() ? "Submitted" : "Not provided"}
          </span>
        </div>

        {submission.documentation_text?.trim() ? (
          <div className="doc-text">
            {submission.documentation_text}
          </div>
        ) : (
          <p className="muted">
            No documentation text was provided by the student.
          </p>
        )}

        {submission.document_name && (
          <p className="muted">
            Previously attached document: {submission.document_name}
          </p>
        )}
      </div>

      {/* REPOSITORY ANALYSIS */}

      <div className="panel">
        <div className="panel-title">
          <div>
            <h3>Repository analysis</h3>
            <p>
              Static inspection only. Submitted repository
              code is never executed.
            </p>
          </div>

          <button
            type="button"
            className="primary"
            onClick={() => void analyse()}
            disabled={busy}
          >
            <RefreshCw size={15} />
            {busy ? "Analysing…" : "Run analysis"}
          </button>
        </div>

        {!analysis ? (
          <Empty text="Run repository analysis to create explainable evidence findings and suggested questions." />
        ) : (
          <>
            {/* SUMMARY */}

            <div className="analysis-summary">
              {Object.entries(analysis.summary || {})
                .filter(
                  ([key]) =>
                    ![
                      "limitations",
                      "inspection_warnings",
                    ].includes(key)
                )
                .map(([key, value]) => (
                  <div key={key}>
                    <small>
                      {key.replace(/_/g, " ")}
                    </small>

                    <b>{formatValue(value)}</b>
                  </div>
                ))}
            </div>

            {analysis.summary?.limitations && (
              <div className="notice">
                <b>Analysis limitations</b>
                <p>{analysis.summary.limitations}</p>
              </div>
            )}

            {Array.isArray(
              analysis.summary?.inspection_warnings
            ) &&
              analysis.summary.inspection_warnings.length > 0 && (
                <div className="notice">
                  <b>Inspection warnings</b>

                  <ul>
                    {analysis.summary.inspection_warnings.map(
                      (warning: string, index: number) => (
                        <li key={`${warning}-${index}`}>
                          {warning}
                        </li>
                      )
                    )}
                  </ul>
                </div>
              )}

            {/* AI INTERPRETATION */}

            {analysis.ai_assessment && (
              <div className="notice">
                <b>
                  AI interpretation:{" "}
                  {analysis.ai_assessment.status}
                </b>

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
                      <b>Potential strengths</b>

                      <ul>
                        {analysis.ai_assessment.result.strengths.map(
                          (item: string, index: number) => (
                            <li key={`${item}-${index}`}>
                              {item}
                            </li>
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
                      <b>Potential gaps</b>

                      <ul>
                        {analysis.ai_assessment.result.gaps.map(
                          (item: string, index: number) => (
                            <li key={`${item}-${index}`}>
                              {item}
                            </li>
                          )
                        )}
                      </ul>
                    </>
                  )}
              </div>
            )}

            {/* EVIDENCE REVIEW */}

            <div className="panel-title">
              <h3>Evidence findings</h3>

              <span className="count">
                {reviewedCount}/{evidence.length} reviewed
              </span>
            </div>

            {!evidence.length ? (
              <Empty text="No evidence findings were returned by the analysis." />
            ) : (
              evidence.map((item) => (
                <EvidenceCard
                  key={item.criterion_id}
                  evidence={item}
                  submissionId={id || ""}
                  onSaved={load}
                />
              ))
            )}

            {/* QUESTIONS */}

            <div className="panel-title">
              <h3>Suggested technical questions</h3>

              <span className="count">
                {questions.length} questions
              </span>
            </div>

            {!questions.length ? (
              <Empty text="No technical questions have been suggested yet." />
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

            {/* REPORT */}

            <div className="report-status">
              <span className="eyebrow">
                EVALUATOR REVIEW PROGRESS
              </span>

              <b>
                {allReviewed
                  ? "All evidence criteria have evaluator decisions."
                  : `${reviewedCount} of ${evidence.length} evidence criteria reviewed.`}
              </b>

              <small>
                Completion of evidence review does not itself
                certify authorship, runtime correctness or
                individual contribution. Confirm the report's
                status with the backend before treating it as final.
              </small>
            </div>

            <Assessment key={id} data={submission} reload={load} />

            <div className="actions">
              <button
                type="button"
                className="primary"
                onClick={() => void generateReport()}
                disabled={downloading}
              >
                <Download size={15} />
                {downloading ? "Preparing report…" : "Generate PDF report"}
              </button>
            </div>
          </>
        )}
      </div>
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

        if (active) {
          setCohort(data);
        }
      } catch (error: any) {
        if (active) {
          setError(
            error.message || "Could not load this cohort."
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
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

            <p className="muted">
              {cohort.description}
            </p>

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
              <form
                onSubmit={submit}
                className="public-form"
              >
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
                  <input value={form.github_username} maxLength={39} onChange={(e) => setForm((p) => ({ ...p, github_username: e.target.value }))} />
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

export default function App() {
  const { user, setUser } = useUser();

  const [checking, setChecking] = useState(
    Boolean(localStorage.getItem("ip_token"))
  );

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
      if (!localStorage.getItem("ip_token")) {
        if (active) {
          setChecking(false);
        }
        return;
      }

      try {
        const currentUser = await api<User>("/auth/me");

        if (active) {
          setUser(currentUser);
        }
      } catch {
        clearSession();

        if (active) {
          setUser(null);
        }
      } finally {
        if (active) {
          setChecking(false);
        }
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

  // Public submission pages do not require evaluator login.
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
