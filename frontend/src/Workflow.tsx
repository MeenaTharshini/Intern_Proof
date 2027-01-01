
import { useEffect, useState, type FormEvent } from "react";
import { api, setSession, getStoredUser } from "./api";

/* =========================================================
   SHARED HELPERS
========================================================= */

const post = (path: string, body?: unknown) =>
  api(path, {
    method: "POST",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

const last = () =>
  decodeURIComponent(window.location.pathname.split("/").pop() || "");

function useRun() {
  const [message, setMessage] = useState("");

  const run = async (task: () => Promise<void>) => {
    setMessage("");

    try {
      await task();
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "An unexpected error occurred."
      );
    }
  };

  return { message, setMessage, run };
}

/* =========================================================
   HYBRID ASSESSMENT RUBRIC
========================================================= */

type Track = "company" | "academic";

type AssessmentSection =
  | "project_quality"
  | "individual_contribution"
  | "demonstrated_competency";

type Criterion = {
  id: string;
  name: string;
  weight: number;
  description: string;
  evidence_requirements?: string[];
};

const PROJECT_CORE: Criterion[] = [
  {
    id: "PQ01",
    name: "Problem understanding and requirements",
    weight: 8,
    description:
      "Understands the problem, requirements, users and acceptance criteria.",
  },
  {
    id: "PQ02",
    name: "Functionality and implementation",
    weight: 14,
    description:
      "Implements the required functionality correctly and appropriately.",
  },
  {
    id: "PQ03",
    name: "Architecture and maintainability",
    weight: 10,
    description:
      "Uses a coherent structure, suitable design decisions and maintainable code.",
  },
  {
    id: "PQ04",
    name: "Testing and reliability",
    weight: 10,
    description:
      "Provides meaningful tests and evidence of reliable behaviour.",
  },
  {
    id: "PQ05",
    name: "Security and privacy",
    weight: 8,
    description:
      "Handles validation, access, secrets and user data responsibly.",
  },
  {
    id: "PQ06",
    name: "Performance and scalability",
    weight: 5,
    description:
      "Considers performance, resource use and likely scaling constraints.",
  },
  {
    id: "PQ07",
    name: "User experience and accessibility",
    weight: 5,
    description:
      "Provides a usable, accessible and appropriate user experience.",
  },
  {
    id: "PQ08",
    name: "Documentation and deployment",
    weight: 5,
    description:
      "Documents setup, usage and deployment sufficiently for another person.",
  },
  {
    id: "PQ09",
    name: "Innovation and practical impact",
    weight: 5,
    description:
      "Provides a useful solution and justifies its practical value.",
  },
];

const CONTRIBUTION: Criterion[] = [
  {
    id: "IC01",
    name: "Responsibility alignment",
    weight: 20,
    description:
      "The intern's claimed responsibilities align with inspected evidence.",
  },
  {
    id: "IC02",
    name: "Feature ownership",
    weight: 25,
    description:
      "The intern can identify and explain the features they personally owned.",
  },
  {
    id: "IC03",
    name: "Implementation evidence",
    weight: 20,
    description:
      "Files, changes, pull requests or deliverables support the contribution claim.",
  },
  {
    id: "IC04",
    name: "Collaboration and corroboration",
    weight: 15,
    description:
      "Tasks, reviews, team records or mentor feedback corroborate the contribution.",
  },
  {
    id: "IC05",
    name: "Personal implementation explanation",
    weight: 20,
    description:
      "The intern can explain their own implementation decisions and trade-offs.",
  },
];

const COMPETENCY: Criterion[] = [
  {
    id: "DC01",
    name: "Implementation understanding",
    weight: 25,
    description:
      "Explains the implementation, data flow and relevant code accurately.",
  },
  {
    id: "DC02",
    name: "Technical reasoning",
    weight: 20,
    description:
      "Explains technical choices, trade-offs and alternatives.",
  },
  {
    id: "DC03",
    name: "Problem-solving and debugging",
    weight: 20,
    description:
      "Can investigate a problem, reason about its cause and propose a valid fix.",
  },
  {
    id: "DC04",
    name: "Practical modification",
    weight: 20,
    description:
      "Can make or clearly demonstrate a relevant change to the project.",
  },
  {
    id: "DC05",
    name: "Testing and validation",
    weight: 10,
    description:
      "Can validate a change using suitable tests or reproducible checks.",
  },
  {
    id: "DC06",
    name: "Technical communication",
    weight: 5,
    description:
      "Communicates technical work clearly and responds to follow-up questions.",
  },
];

const RATING_GUIDE = [
  "Not demonstrated — relevant evidence is absent, incorrect or substantially insufficient.",
  "Partially demonstrated — some relevant evidence exists, but important gaps remain.",
  "Demonstrated — evidence is relevant and substantially correct; normal follow-up questions are answered.",
  "Strongly demonstrated — multiple sources support the result; reasoning, validation and limitations are explained independently.",
];

const RECOMMENDATIONS = [
  "Meets expectations",
  "Partially meets expectations",
  "Does not yet meet expectations",
];

type CriterionResult = {
  rating?: number;
  rationale: string;
  evidence_ids: string[];
  applicability: "applicable" | "not_applicable";
  na_reason?: string;
};

type AnswerReview = {
  decision: string;
  note: string;
};

type AssessmentDraft = {
  project_quality: Record<string, CriterionResult>;
  individual_contribution: Record<string, CriterionResult>;
  demonstrated_competency: Record<string, CriterionResult>;
  recommendation: string;
  conclusion: string;
  answer_reviews: Record<string, AnswerReview>;
};

const emptyDraft = (): AssessmentDraft => ({
  project_quality: {},
  individual_contribution: {},
  demonstrated_competency: {},
  recommendation: "Partially meets expectations",
  conclusion: "",
  answer_reviews: {},
});

function normaliseDraft(value: any): AssessmentDraft {
  const base = emptyDraft();

  if (!value || typeof value !== "object") {
    return base;
  }

  return {
    ...base,
    ...value,
    project_quality: value.project_quality || {},
    individual_contribution: value.individual_contribution || {},
    demonstrated_competency: value.demonstrated_competency || {},
    answer_reviews: value.answer_reviews || {},
  };
}

function criterionResult(
  source: Record<string, CriterionResult>,
  id: string
): CriterionResult {
  return (
    source[id] || {
      rationale: "",
      evidence_ids: [],
      applicability: "applicable",
    }
  );
}

function calculateScore(
  criteria: Criterion[],
  results: Record<string, CriterionResult>
): string {
  let weighted = 0;
  let totalWeight = 0;

  for (const criterion of criteria) {
    const result = results[criterion.id];

    if (
      result?.applicability === "applicable" &&
      typeof result.rating === "number" &&
      result.rating >= 1 &&
      result.rating <= 4
    ) {
      weighted += criterion.weight * result.rating;
      totalWeight += criterion.weight;
    }
  }

  return totalWeight ? (weighted / totalWeight).toFixed(2) : "—";
}

/* =========================================================
   CRITERION EDITOR
========================================================= */

function CriterionEditor({
  criterion,
  result,
  evidence,
  onChange,
}: {
  criterion: Criterion;
  result: CriterionResult;
  evidence: any[];
  onChange: (next: CriterionResult) => void;
}) {
  const update = (patch: Partial<CriterionResult>) => {
    onChange({ ...result, ...patch });
  };

  return (
    <div
      className="rubric-criterion"
      style={{
        borderTop: "1px solid var(--border, #ddd)",
        paddingTop: 12,
        marginTop: 12,
      }}
    >
      <div>
        <b>
          {criterion.id} — {criterion.name}
        </b>{" "}
        <span className="muted">Weight: {criterion.weight}</span>

        <p className="muted">{criterion.description}</p>

        {criterion.evidence_requirements &&
          criterion.evidence_requirements.length > 0 && (
            <ul className="muted">
              {criterion.evidence_requirements.map((item, index) => (
                <li key={index}>{item}</li>
              ))}
            </ul>
          )}
      </div>

      <label>
        Applicability
        <select
          value={result.applicability || "applicable"}
          onChange={(event) => {
            const nextValue = event.target.value as
              | "applicable"
              | "not_applicable";

            update({
              applicability: nextValue,
              ...(nextValue === "not_applicable"
                ? { rating: undefined }
                : { na_reason: "" }),
            });
          }}
        >
          <option value="applicable">Applicable</option>
          <option value="not_applicable">Not applicable</option>
        </select>
      </label>

      {result.applicability === "not_applicable" ? (
        <label>
          Reason for N/A
          <textarea
            minLength={10}
            value={result.na_reason || ""}
            onChange={(event) =>
              update({ na_reason: event.target.value })
            }
            placeholder="Explain why this criterion does not apply to this project."
          />
        </label>
      ) : (
        <>
          <label>
            Rating
            <select
              value={result.rating ?? ""}
              onChange={(event) =>
                update({
                  rating: event.target.value
                    ? Number(event.target.value)
                    : undefined,
                })
              }
            >
              <option value="">Choose rating...</option>
              {[1, 2, 3, 4].map((number) => (
                <option key={number} value={number}>
                  {number}
                </option>
              ))}
            </select>
          </label>

          <label>
            Rationale (minimum 10 characters)
            <textarea
              minLength={10}
              value={result.rationale || ""}
              onChange={(event) =>
                update({ rationale: event.target.value })
              }
              placeholder="Explain what you inspected, what it demonstrates and any limitations."
            />
          </label>

          <fieldset
            style={{
              border: 0,
              padding: 0,
              margin: "10px 0",
            }}
          >
            <legend>Link inspected evidence</legend>

            {evidence.length === 0 && (
              <p className="muted">
                No evidence records are available. Add evidence through the
                evidence-review workflow first.
              </p>
            )}

            {evidence.map((item: any, index: number) => {
              // Only actual evidence record IDs are accepted here.
              // A criterion ID is not an evidence record ID.
              const evidenceId = item.evidence_id || item.id;

              if (!evidenceId) {
                return null;
              }

              const label = [
                item.criterion || item.title || "Evidence",
                item.status ? ` — ${item.status}` : "",
                item.file_path ? ` (${item.file_path})` : "",
              ].join("");

              return (
                <label
                  key={evidenceId || index}
                  style={{ display: "block" }}
                >
                  <input
                    type="checkbox"
                    checked={(result.evidence_ids || []).includes(
                      evidenceId
                    )}
                    onChange={(event) => {
                      const current = result.evidence_ids || [];

                      update({
                        evidence_ids: event.target.checked
                          ? [...current, evidenceId]
                          : current.filter(
                              (existing) => existing !== evidenceId
                            ),
                      });
                    }}
                  />{" "}
                  {label}
                </label>
              );
            })}
          </fieldset>
        </>
      )}
    </div>
  );
}

/* =========================================================
   ASSESSMENT COMPONENT
========================================================= */

export function Assessment({
  data,
  reload,
}: {
  data: any;
  reload: () => unknown;
}) {
  const [track, setTrack] = useState<Track>("company");

  const [drafts, setDrafts] = useState<Record<Track, AssessmentDraft>>({
    company: emptyDraft(),
    academic: emptyDraft(),
  });

  const [loaded, setLoaded] = useState<Record<Track, boolean>>({
    company: false,
    academic: false,
  });

  const [savedAt, setSavedAt] = useState<Record<Track, string>>({
    company: "",
    academic: "",
  });

  const [link, setLink] = useState("");
  const [loadingTrack, setLoadingTrack] = useState(false);

  const { message, setMessage, run } = useRun();

  const current = drafts[track];
  const currentSaved = data.assessments?.[track];
  const contributions = data.contributions;

  const permissions = getStoredUser() as any;

  // The server must enforce track permissions too.
  const allowedTracks: Track[] = Array.isArray(
    permissions?.assessment_tracks
  )
    ? permissions.assessment_tracks.filter(
        (item: string): item is Track =>
          item === "company" || item === "academic"
      )
    : ["company", "academic"];

  const canUseCompany = allowedTracks.includes("company");
  const canUseAcademic = allowedTracks.includes("academic");

  const availableTracks = allowedTracks;

  const projectSpecific: Criterion[] =
    data.rubric_snapshot?.project_specific_criteria ||
    data.project_specific_criteria ||
    [];

  const projectCriteria = [...PROJECT_CORE, ...projectSpecific];

  // Only evidence_records are used as linkable evidence.
  // Analysis findings are displayed as observations, not selectable evidence IDs.
  const evidenceRecords: any[] = Array.isArray(data.evidence_records)
    ? data.evidence_records
    : [];

  const observations: any[] = Array.isArray(data.analysis?.evidence)
    ? data.analysis.evidence
    : [];

  const answers: any[] = Array.isArray(data.student_answers)
    ? data.student_answers
    : [];

  /* -----------------------------------------
     Track permission correction
  ----------------------------------------- */

  useEffect(() => {
    if (availableTracks.length === 0) {
      return;
    }

    if (!availableTracks.includes(track)) {
      setTrack(availableTracks[0]);
    }
  }, [track, availableTracks.join(",")]);

  /* -----------------------------------------
     Load selected track
  ----------------------------------------- */

  const loadedForTrack = loaded[track];

  useEffect(() => {
    let active = true;

    const loadTrack = async () => {
      if (!data.id || loadedForTrack || !allowedTracks.includes(track)) {
        return;
      }

      setLoadingTrack(true);
      setMessage("");

      try {
        const result = await api(
          `/submissions/${data.id}/assessments/${track}`
        );

        if (!active) return;

        setDrafts((previous) => ({
          ...previous,
          [track]: normaliseDraft(
            result.assessment || result
          ),
        }));

        setSavedAt((previous) => ({
          ...previous,
          [track]: result.updated_at || "",
        }));

        setLoaded((previous) => ({
          ...previous,
          [track]: true,
        }));
      } catch (error) {
        if (!active) return;

        setMessage(
          error instanceof Error
            ? error.message
            : "Could not load the assessment."
        );
      } finally {
        if (active) {
          setLoadingTrack(false);
        }
      }
    };

    void loadTrack();

    return () => {
      active = false;
    };
  }, [data.id, track, loadedForTrack, allowedTracks.join(","), setMessage]);

  /* -----------------------------------------
     Draft updates
  ----------------------------------------- */

  const updateDraft = (patch: Partial<AssessmentDraft>) => {
    setDrafts((previous) => ({
      ...previous,
      [track]: {
        ...previous[track],
        ...patch,
      },
    }));
  };

  const updateCriterion = (
    section: AssessmentSection,
    id: string,
    result: CriterionResult
  ) => {
    setDrafts((previous) => ({
      ...previous,
      [track]: {
        ...previous[track],
        [section]: {
          ...previous[track][section],
          [id]: result,
        },
      },
    }));
  };

  /* -----------------------------------------
     Save draft
  ----------------------------------------- */

  const saveDraft = async () => {
    await post(
      `/submissions/${data.id}/assessments/${track}/draft`,
      {
        ...current,
        track,
        submission_version: data.submission_version,
        repository_commit_sha:
          data.repository_commit_sha || data.commit_sha,
      }
    );

    setSavedAt((previous) => ({
      ...previous,
      [track]: new Date().toISOString(),
    }));

    setLoaded((previous) => ({
      ...previous,
      [track]: true,
    }));

    setMessage(
      `${track === "company" ? "Company" : "Academic"} assessment draft saved.`
    );

    await reload();
  };

  /* -----------------------------------------
     Validate criteria
  ----------------------------------------- */

  const validateSection = (
    criteria: Criterion[],
    results: Record<string, CriterionResult>,
    sectionName: string
  ): string => {
    for (const criterion of criteria) {
      const result = results[criterion.id];

      if (!result) {
        return `${sectionName}: ${criterion.id} has not been assessed.`;
      }

      if (result.applicability === "not_applicable") {
        if ((result.na_reason || "").trim().length < 10) {
          return `${criterion.id}: provide a meaningful reason for N/A.`;
        }

        continue;
      }

      if (
        typeof result.rating !== "number" ||
        result.rating < 1 ||
        result.rating > 4
      ) {
        return `${criterion.id}: choose a rating from 1 to 4.`;
      }

      if ((result.rationale || "").trim().length < 10) {
        return `${criterion.id}: provide a rationale of at least 10 characters.`;
      }

      if (
        result.rating >= 3 &&
        (!result.evidence_ids || result.evidence_ids.length === 0)
      ) {
        return `${criterion.id}: ratings of 3 or 4 require linked evidence.`;
      }
    }

    return "";
  };

  /* -----------------------------------------
     Validate project-specific rubric
  ----------------------------------------- */

  const validateProjectSpecific = (): string => {
    if (projectSpecific.length === 0) {
      return (
        "No project-specific criteria are configured. " +
        "Configure the project-specific rubric before finalising."
      );
    }

    const total = projectSpecific.reduce(
      (sum, item) => sum + Number(item.weight || 0),
      0
    );

    if (total !== 30) {
      return `Project-specific criteria must total 30 points. Current total: ${total}.`;
    }

    const ids = projectSpecific.map((item) => item.id);

    if (new Set(ids).size !== ids.length) {
      return "Project-specific criterion IDs must be unique.";
    }

    return "";
  };

  /* -----------------------------------------
     Finalise selected track
  ----------------------------------------- */

  const finalise = async () => {
    if (!allowedTracks.includes(track)) {
      setMessage("You do not have permission to assess this track.");
      return;
    }

    const projectSpecificError = validateProjectSpecific();

    if (projectSpecificError) {
      setMessage(projectSpecificError);
      return;
    }

    const error =
      validateSection(
        projectCriteria,
        current.project_quality,
        "Project quality"
      ) ||
      validateSection(
        CONTRIBUTION,
        current.individual_contribution,
        "Individual contribution"
      ) ||
      validateSection(
        COMPETENCY,
        current.demonstrated_competency,
        "Demonstrated competency"
      );

    if (error) {
      setMessage(error);
      return;
    }

    if ((current.conclusion || "").trim().length < 30) {
      setMessage(
        "Overall conclusion must contain at least 30 characters."
      );
      return;
    }

    const confirmed = window.confirm(
      `Finalise the ${track} assessment? This will finalise only this track.`
    );

    if (!confirmed) {
      return;
    }

    await post(
      `/submissions/${data.id}/assessments/${track}/finalize`,
      {
        ...current,
        track,
        submission_version: data.submission_version,
        repository_commit_sha:
          data.repository_commit_sha || data.commit_sha,
      }
    );

    setMessage(
      `${track === "company" ? "Company" : "Academic"} assessment finalised.`
    );

    await reload();
  };

  /* -----------------------------------------
     Render rubric section
  ----------------------------------------- */

  const renderCriteria = (
    heading: string,
    description: string,
    criteria: Criterion[],
    section: AssessmentSection
  ) => (
    <section>
      <h3>{heading}</h3>
      <p className="muted">{description}</p>

      {criteria.map((criterion) => (
        <CriterionEditor
          key={criterion.id}
          criterion={criterion}
          result={criterionResult(
            current[section],
            criterion.id
          )}
          evidence={evidenceRecords}
          onChange={(result) =>
            updateCriterion(section, criterion.id, result)
          }
        />
      ))}

      <p>
        <b>Current weighted score:</b>{" "}
        {calculateScore(criteria, current[section])} / 4
      </p>
    </section>
  );

  /* -----------------------------------------
     No track permission
  ----------------------------------------- */

  if (availableTracks.length === 0) {
    return (
      <section className="panel">
        <h3>Assessment unavailable</h3>
        <p className="muted">
          Your account has not been assigned a company or academic assessment
          track. Contact your administrator.
        </p>
      </section>
    );
  }

  /* =====================================================
     MAIN ASSESSMENT UI
  ===================================================== */

  return (
    <section className="panel">
      <h3>Intern summary</h3>

      <div className="ledger">
        <div>
          <h4>Claimed</h4>

          <p>
            {data.responsibilities ||
              "No responsibility summary supplied."}
          </p>

          {(data.claims || []).map((claim: any, index: number) => (
            <p key={claim.id || index}>
              <b>{claim.title || `Claim ${index + 1}`}:</b>{" "}
              {claim.description}
            </p>
          ))}
        </div>

        <div>
          <h4>Observed in the repository</h4>

          <ul>
            {observations.map((item: any, index: number) => (
              <li key={item.criterion_id || index}>
                {item.criterion || item.criterion_id}:{" "}
                {item.status || "Observation recorded"}
              </li>
            ))}

            {contributions && (
              <li>
                {contributions.own} of {contributions.total} recent commits
                attributed to {contributions.username}
              </li>
            )}
          </ul>

          <p className="muted">
            Repository observations do not independently prove authorship
            or runtime correctness.
          </p>
        </div>

        <div>
          <h4>Explained</h4>

          <ul>
            <li>{answers.length} written answers</li>
            <li>
              {data.viva?.rating
                ? `Viva rated ${data.viva.rating} of 4`
                : "No viva rating yet"}
            </li>
          </ul>
        </div>

        <div>
          <h4>Still unverified</h4>

          <ul>
            <li>Authorship unless independently corroborated</li>
            <li>Runtime behaviour unless executed or demonstrated</li>
            <li>Test success unless test results were inspected</li>
          </ul>
        </div>
      </div>

      {/* STUDENT QUESTIONS AND ANSWERS */}

      <h3>Student questions and answers</h3>

      <p className="muted">
        Approve questions in the question-review workflow, then send the
        response link to the student.
      </p>

      <button
        type="button"
        className="secondary"
        onClick={() =>
          run(async () => {
            const result = await post(
              `/submissions/${data.id}/response-link`
            );

            setLink(
              window.location.origin + result.path
            );
          })
        }
      >
        Create student answer link
      </button>{" "}

      <button
        type="button"
        className="secondary"
        onClick={() =>
          run(async () => {
            await reload();
          })
        }
      >
        Check for answers
      </button>

      {link && (
        <p
          className="notice"
          style={{ overflowWrap: "anywhere" }}
        >
          Send privately to the student: {link}
        </p>
      )}

      {answers.map((answer: any) => {
        const review =
          current.answer_reviews[answer.question_id] || {
            decision: "",
            note: "",
          };

        return (
          <div key={answer.question_id}>
            <p>
              <b>{answer.question}</b>
            </p>

            <p>{answer.answer}</p>

            <label>
              Decision
              <select
                value={review.decision}
                onChange={(event) =>
                  updateDraft({
                    answer_reviews: {
                      ...current.answer_reviews,
                      [answer.question_id]: {
                        ...review,
                        decision: event.target.value,
                      },
                    },
                  })
                }
              >
                <option value="">Choose...</option>
                <option value="Demonstrates understanding">
                  Demonstrates understanding
                </option>
                <option value="Partially demonstrates understanding">
                  Partially demonstrates understanding
                </option>
                <option value="Insufficient explanation">
                  Insufficient explanation
                </option>
              </select>
            </label>

            <label>
              Review note
              <textarea
                minLength={8}
                value={review.note}
                onChange={(event) =>
                  updateDraft({
                    answer_reviews: {
                      ...current.answer_reviews,
                      [answer.question_id]: {
                        ...review,
                        note: event.target.value,
                      },
                    },
                  })
                }
              />
            </label>
          </div>
        );
      })}

      {/* COMMIT HISTORY */}

      <h3>Commit history</h3>

      <button
        type="button"
        className="secondary"
        onClick={() =>
          run(async () => {
            await post(
              `/submissions/${data.id}/contributions`
            );

            await reload();
          })
        }
      >
        Check commits
      </button>

      {contributions && (
        <div>
          <p>
            {contributions.username}: {contributions.own} of{" "}
            {contributions.total} commits
            {contributions.capped ? " (latest 100 only)" : ""}
            {contributions.first
              ? `, ${contributions.first} to ${contributions.last}`
              : ""}
          </p>

          <ul>
            {(contributions.recent || []).map((item: any) => (
              <li key={item.sha}>
                {item.date} {item.sha} {item.message}
              </li>
            ))}
          </ul>

          <p className="muted">
            Commit counts are supporting evidence only; they are not a
            contribution score.
          </p>
        </div>
      )}

      {/* EXISTING VIVA COMPONENT */}

      <Viva data={data} reload={reload} />

      <hr />

      {/* INDEPENDENT ASSESSMENT */}

      <h3>Independent evaluation</h3>

      <p className="muted">
        Company and academic assessments are stored separately. Their
        ratings and conclusions are not averaged or merged.
      </p>

      <div
        className="track-tabs"
        role="tablist"
        aria-label="Assessment track"
      >
        {canUseCompany && (
          <button
            type="button"
            role="tab"
            aria-selected={track === "company"}
            className={
              track === "company" ? "primary" : "secondary"
            }
            onClick={() => setTrack("company")}
          >
            Company assessment
          </button>
        )}

        {canUseAcademic && (
          <button
            type="button"
            role="tab"
            aria-selected={track === "academic"}
            className={
              track === "academic" ? "primary" : "secondary"
            }
            onClick={() => setTrack("academic")}
          >
            Academic assessment
          </button>
        )}
      </div>

      {loadingTrack && (
        <p className="muted">
          Loading {track} assessment...
        </p>
      )}

      <div>
        <h3>
          {track === "company"
            ? "Company evaluation"
            : "Academic evaluation"}
        </h3>

        <p className="muted">
          {track === "company"
            ? "Focus on business or user value, delivery, maintainability, reliability and workplace readiness."
            : "Focus on problem definition, technical depth, engineering principles, methodology and learning outcomes."}
        </p>

        <h4>Rating guide</h4>

        <ol>
          {RATING_GUIDE.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ol>

        <p className="muted">
          Evidence strength and competency rating are different. A
          repository scan alone cannot justify a strong rating for runtime
          behaviour, test execution or practical competency.
        </p>

        {renderCriteria(
          "A. Project quality",
          "Common project criteria carry 70 points. Project-specific criteria carry 30 points. N/A criteria are excluded from the applicable-weight denominator; their weights are not redistributed.",
          projectCriteria,
          "project_quality"
        )}

        {renderCriteria(
          "B. Individual contribution",
          "Evaluate the intern's own contribution, not the overall quality of the team's project.",
          CONTRIBUTION,
          "individual_contribution"
        )}

        {renderCriteria(
          "C. Demonstrated competency",
          "Use explanations and practical demonstrations where possible. Written answers alone should not establish strong practical competency.",
          COMPETENCY,
          "demonstrated_competency"
        )}

        {/* RECOMMENDATION */}

        <h3>Track recommendation</h3>

        <label>
          Recommendation
          <select
            value={current.recommendation}
            onChange={(event) =>
              updateDraft({
                recommendation: event.target.value,
              })
            }
          >
            {RECOMMENDATIONS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>

        <label>
          Overall conclusion (minimum 30 characters)
          <textarea
            minLength={30}
            value={current.conclusion}
            onChange={(event) =>
              updateDraft({
                conclusion: event.target.value,
              })
            }
            placeholder="Summarise the evidence, strengths, limitations and reasons for this track's recommendation."
          />
        </label>

        {savedAt[track] && (
          <p className="muted">
            Last saved:{" "}
            {new Date(savedAt[track]).toLocaleString()}
          </p>
        )}

        {currentSaved?.status === "finalised" && (
          <p className="notice">
            This track has a finalised assessment. Reopening must be
            handled through the authorised admin workflow.
          </p>
        )}

        <button
          type="button"
          className="secondary"
          disabled={loadingTrack}
          onClick={() => run(saveDraft)}
        >
          Save {track} draft
        </button>{" "}

        <button
          type="button"
          className="primary"
          disabled={loadingTrack}
          onClick={() => run(finalise)}
        >
          Finalise {track} assessment
        </button>
      </div>

      {/* ADMINISTRATION */}

      {getStoredUser()?.role === "admin" && (
        <div>
          <h3>Administration</h3>

          <button
            type="button"
            className="secondary"
            onClick={() => {
              if (
                window.confirm(
                  "Permanently delete this submission?"
                )
              ) {
                run(async () => {
                  await api(`/submissions/${data.id}`, {
                    method: "DELETE",
                  });

                  window.location.assign("/submissions");
                });
              }
            }}
          >
            Delete submission
          </button>
        </div>
      )}

      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
    </section>
  );
}

/* =========================================================
   TEAM MANAGEMENT
========================================================= */

export function Team() {
  const [email, setEmail] = useState("");
  const [link, setLink] = useState("");
  const { message, run } = useRun();
  const [members, setMembers] = useState<any[]>([]);

  const load = async () => {
    setMembers(await api("/team"));
  };

  useEffect(() => {
    void load().catch(() => {
      // Errors are shown through actions initiated by the user.
    });
  }, []);

  return (
    <form
      className="panel"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();

        run(async () => {
          const result = await post(
            "/team/invitations",
            { email }
          );

          setLink(
            `${window.location.origin}/invite/${result.invitation_token}`
          );
        });
      }}
    >
      <h3>Invite an evaluator (admin only)</h3>

      <label>
        Email
        <input
          type="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
      </label>

      <button className="primary">
        Create invitation
      </button>

      {link && (
        <p
          className="notice"
          style={{ overflowWrap: "anywhere" }}
        >
          Send privately (valid 7 days): {link}
        </p>
      )}

      {members.map((member: any) => (
        <p key={member.id}>
          {member.name} ({member.email}){" "}

          <button
            type="button"
            className="secondary"
            onClick={() => {
              if (
                window.confirm(
                  `Deactivate ${member.name}?`
                )
              ) {
                run(async () => {
                  await api(
                    `/team/${member.id}/deactivate`,
                    { method: "PATCH" }
                  );

                  await load();
                });
              }
            }}
          >
            Deactivate
          </button>
        </p>
      ))}

      {message && (
        <p className="error">{message}</p>
      )}
    </form>
  );
}

/* =========================================================
   ACCEPT INVITATION
========================================================= */

export function AcceptInvite() {
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
  });

  const { message, run } = useRun();

  return (
    <div className="auth-wrap">
      <form
        className="auth-card"
        onSubmit={(event) => {
          event.preventDefault();

          run(async () => {
            const session = await post(
              `/team/accept?token=${encodeURIComponent(last())}`,
              form
            );

            setSession(session);
            window.location.assign("/");
          });
        }}
      >
        <h1>Join as evaluator</h1>

        {(["name", "email", "password"] as const).map((key) => (
          <label key={key}>
            {key}

            <input
              required
              type={
                key === "name"
                  ? "text"
                  : key
              }
              minLength={key === "password" ? 10 : 2}
              value={form[key]}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  [key]: event.target.value,
                }))
              }
            />
          </label>
        ))}

        {message && (
          <p className="error">{message}</p>
        )}

        <button className="primary full">
          Create account
        </button>
      </form>
    </div>
  );
}

/* =========================================================
   STUDENT RESPONSE PAGE
========================================================= */

export function Respond() {
  const [context, setContext] = useState<any>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [done, setDone] = useState(false);

  const { message, run } = useRun();

  useEffect(() => {
    void run(async () => {
      const result = await api(
        `/public/responses/${last()}`
      );

      setContext(result);
    });
  }, []);

  return (
    <div className="public-page">
      <div className="public-card">
        <h1>
          {context?.title || "Technical questions"}
        </h1>

        {done ? (
          <p className="success">
            Answers submitted. Your evaluator will review them.
          </p>
        ) : (
          context && (
            <form
              className="public-form"
              onSubmit={(event) => {
                event.preventDefault();

                run(async () => {
                  await post(
                    `/public/responses/${last()}`,
                    { answers }
                  );

                  setDone(true);
                });
              }}
            >
              {context.questions.map((question: any) => (
                <label key={question.id}>
                  {question.question}

                  <textarea
                    required
                    minLength={30}
                    maxLength={5000}
                    rows={5}
                    value={answers[question.id] || ""}
                    onChange={(event) =>
                      setAnswers((previous) => ({
                        ...previous,
                        [question.id]: event.target.value,
                      }))
                    }
                  />
                </label>
              ))}

              <button className="primary full">
                Submit answers
              </button>
            </form>
          )
        )}

        {message && (
          <p className="error">{message}</p>
        )}
      </div>
    </div>
  );
}

/* =========================================================
   LIVE CODE VIVA
========================================================= */

function Viva({
  data,
  reload,
}: {
  data: any;
  reload: () => unknown;
}) {
  const viva = data.viva;

  const [rating, setRating] = useState<number>(
    viva?.rating || 0
  );

  const [note, setNote] = useState<string>(
    viva?.note || ""
  );

  const {
    message,
    setMessage,
    run,
  } = useRun();

  const path = `/submissions/${data.id}/viva`;

  // Refresh local form values when a new viva is loaded.
  useEffect(() => {
    setRating(viva?.rating || 0);
    setNote(viva?.note || "");
  }, [viva?.rating, viva?.note, viva?.sha, viva?.path]);

  return (
    <div>
      <h3>Live code viva</h3>

      <p className="muted">
        Show the student their own code and record how they explain
        or change it.
      </p>

      <button
        type="button"
        className="secondary"
        onClick={() =>
          run(async () => {
            await post(path);
            await reload();
          })
        }
      >
        {viva ? "Pick another function" : "Pick a function"}
      </button>

      {viva && (
        <>
          <p>
            <b>{viva.name}</b> in {viva.path}, line {viva.line}
          </p>

          <pre style={{ overflowX: "auto" }}>
            {viva.code}
          </pre>

          <p>{viva.question}</p>

          <label>
            Rating (1 to 4)
            <select
              value={rating || ""}
              onChange={(event) =>
                setRating(Number(event.target.value))
              }
            >
              <option value="">Choose...</option>

              {[1, 2, 3, 4].map((number) => (
                <option key={number} value={number}>
                  {number}
                </option>
              ))}
            </select>
          </label>

          <label>
            What the student said or changed (10+ characters)
            <textarea
              minLength={10}
              value={note}
              onChange={(event) =>
                setNote(event.target.value)
              }
            />
          </label>

          <button
            type="button"
            className="secondary"
            onClick={() =>
              run(async () => {
                if (rating < 1 || rating > 4) {
                  throw new Error(
                    "Choose a viva rating from 1 to 4."
                  );
                }

                if (note.trim().length < 10) {
                  throw new Error(
                    "Enter at least 10 characters in the viva note."
                  );
                }

                await api(path, {
                  method: "PATCH",
                  body: JSON.stringify({
                    rating,
                    note,
                  }),
                });

                await reload();
                setMessage("Viva saved.");
              })
            }
          >
            Save viva result
          </button>
        </>
      )}

      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
    </div>
  );
}
