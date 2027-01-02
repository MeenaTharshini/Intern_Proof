
import { useEffect, useMemo, useState, type FormEvent } from "react";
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
   ASSESSMENT TYPES
========================================================= */

type Track = "company" | "academic";
type AssessmentSection =
  | "project_quality"
  | "individual_contribution"
  | "demonstrated_competency";
type Applicability = "applicable" | "not_applicable";
type EvidenceStrength = "E0" | "E1" | "E2" | "E3" | "E4";

type Criterion = {
  id: string;
  name: string;
  weight: number;
  description: string;
  evidence_requirements?: string[];
};

type CriterionResult = {
  rating?: number;
  rationale: string;
  evidence_ids: string[];
  applicability: Applicability;
  evidence_strength: EvidenceStrength;
};

type EvidenceSourceType =
  | "student_explanation"
  | "practical_task"
  | "viva_response"
  | "repository_reference"
  | "documentation"
  | "external_corroboration"
  | "other";

type EvidenceItem = {
  evidence_id: string;
  source_type: EvidenceSourceType;
  description: string;
  reference: string;
};

type ClaimStatus =
  | "Supported"
  | "Partially supported"
  | "Not supported"
  | "Unverifiable"
  | "Conflicting";

type ClaimReview = {
  claim_id: string;
  claim_text: string;
  status: ClaimStatus;
  rationale: string;
  evidence_ids: string[];
};

type ActivityType =
  | "implementation_walkthrough"
  | "debugging_task"
  | "practical_modification"
  | "testing_task"
  | "design_explanation";

type ActivityStatus =
  | "Observed"
  | "Partially observed"
  | "Not demonstrated";

type CompetencyActivity = {
  activity_id: string;
  activity_type: ActivityType;
  status: ActivityStatus;
  description: string;
  reviewer_notes: string;
  evidence_ids: string[];
};

type AssessmentDraft = {
  project_quality: Record<string, CriterionResult>;
  individual_contribution: Record<string, CriterionResult>;
  demonstrated_competency: Record<string, CriterionResult>;
  evidence_register: EvidenceItem[];
  claim_reviews: Record<string, ClaimReview>;
  competency_activities: CompetencyActivity[];
  recommendation: string;
  conclusion: string;
};

/* =========================================================
   RUBRICS — EXISTING WEIGHTS PRESERVED
========================================================= */

const PROJECT_CORE: Criterion[] = [
  {
    id: "PQ01",
    name: "Problem understanding and requirements",
    weight: 8,
    description: "Understands the problem, requirements, users and acceptance criteria.",
  },
  {
    id: "PQ02",
    name: "Functionality and implementation",
    weight: 14,
    description: "Implements the required functionality correctly and appropriately.",
  },
  {
    id: "PQ03",
    name: "Architecture and maintainability",
    weight: 10,
    description: "Uses a coherent structure, suitable design decisions and maintainable code.",
  },
  {
    id: "PQ04",
    name: "Testing and reliability",
    weight: 10,
    description: "Provides meaningful tests and evidence of reliable behaviour.",
  },
  {
    id: "PQ05",
    name: "Security and privacy",
    weight: 8,
    description: "Handles validation, access, secrets and user data responsibly.",
  },
  {
    id: "PQ06",
    name: "Performance and scalability",
    weight: 5,
    description: "Considers performance, resource use and likely scaling constraints.",
  },
  {
    id: "PQ07",
    name: "User experience and accessibility",
    weight: 5,
    description: "Provides a usable, accessible and appropriate user experience.",
  },
  {
    id: "PQ08",
    name: "Documentation and deployment",
    weight: 5,
    description: "Documents setup, usage and deployment sufficiently for another person.",
  },
  {
    id: "PQ09",
    name: "Innovation and practical impact",
    weight: 5,
    description: "Provides a useful solution and justifies its practical value.",
  },
];

const CONTRIBUTION: Criterion[] = [
  {
    id: "IC01",
    name: "Responsibility alignment",
    weight: 20,
    description: "The intern's claimed responsibilities align with inspected evidence.",
  },
  {
    id: "IC02",
    name: "Feature ownership",
    weight: 25,
    description: "The intern can identify and explain the features they personally owned.",
  },
  {
    id: "IC03",
    name: "Implementation evidence",
    weight: 20,
    description: "Files, changes, pull requests or deliverables support the contribution claim.",
  },
  {
    id: "IC04",
    name: "Collaboration and corroboration",
    weight: 15,
    description: "Tasks, reviews, team records or mentor feedback corroborate the contribution.",
  },
  {
    id: "IC05",
    name: "Personal implementation explanation",
    weight: 20,
    description: "The intern can explain their own implementation decisions and trade-offs.",
  },
];

const COMPETENCY: Criterion[] = [
  {
    id: "DC01",
    name: "Implementation understanding",
    weight: 25,
    description: "Explains the implementation, data flow and relevant code accurately.",
  },
  {
    id: "DC02",
    name: "Technical reasoning",
    weight: 20,
    description: "Explains technical choices, trade-offs and alternatives.",
  },
  {
    id: "DC03",
    name: "Problem-solving and debugging",
    weight: 20,
    description: "Can investigate a problem, reason about its cause and propose a valid fix.",
  },
  {
    id: "DC04",
    name: "Practical modification",
    weight: 20,
    description: "Can make or clearly demonstrate a relevant change to the project.",
  },
  {
    id: "DC05",
    name: "Testing and validation",
    weight: 10,
    description: "Can validate a change using suitable tests or reproducible checks.",
  },
  {
    id: "DC06",
    name: "Technical communication",
    weight: 5,
    description: "Communicates technical work clearly and responds to follow-up questions.",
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

const EVIDENCE_STRENGTHS: EvidenceStrength[] = ["E0", "E1", "E2", "E3", "E4"];

const EVIDENCE_SOURCE_TYPES: {
  value: EvidenceSourceType;
  label: string;
}[] = [
  { value: "student_explanation", label: "Student explanation" },
  { value: "practical_task", label: "Practical task" },
  { value: "viva_response", label: "Viva response" },
  { value: "repository_reference", label: "Repository reference" },
  { value: "documentation", label: "Documentation" },
  { value: "external_corroboration", label: "External corroboration" },
  { value: "other", label: "Other" },
];

const CLAIM_STATUSES: ClaimStatus[] = [
  "Supported",
  "Partially supported",
  "Not supported",
  "Unverifiable",
  "Conflicting",
];

const ACTIVITY_TYPES: { value: ActivityType; label: string }[] = [
  { value: "implementation_walkthrough", label: "Implementation walkthrough" },
  { value: "debugging_task", label: "Debugging task" },
  { value: "practical_modification", label: "Practical modification" },
  { value: "testing_task", label: "Testing task" },
  { value: "design_explanation", label: "Design explanation" },
];

const ACTIVITY_STATUSES: ActivityStatus[] = [
  "Observed",
  "Partially observed",
  "Not demonstrated",
];

/* =========================================================
   DRAFT HELPERS
========================================================= */

const emptyDraft = (): AssessmentDraft => ({
  project_quality: {},
  individual_contribution: {},
  demonstrated_competency: {},
  evidence_register: [],
  claim_reviews: {},
  competency_activities: [],
  recommendation: "Partially meets expectations",
  conclusion: "",
});

const emptyCriterionResult = (): CriterionResult => ({
  rationale: "",
  evidence_ids: [],
  applicability: "applicable",
  evidence_strength: "E0",
});

function isObject(value: unknown): value is Record<string, any> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function normaliseCriterionResults(
  values: unknown
): Record<string, CriterionResult> {
  const result: Record<string, CriterionResult> = {};

  if (!Array.isArray(values)) return result;

  for (const item of values) {
    if (!isObject(item) || typeof item.criterion_id !== "string") continue;

    result[item.criterion_id] = {
      rating: typeof item.rating === "number" ? item.rating : undefined,
      rationale: String(item.rationale || ""),
      evidence_ids: Array.isArray(item.evidence_ids)
        ? item.evidence_ids.filter(
            (id: unknown): id is string => typeof id === "string"
          )
        : [],
      applicability:
        item.applicability === "not_applicable"
          ? "not_applicable"
          : "applicable",
      evidence_strength: EVIDENCE_STRENGTHS.includes(item.evidence_strength)
        ? item.evidence_strength
        : "E0",
    };
  }

  return result;
}

function normaliseDraft(value: unknown): AssessmentDraft {
  const base = emptyDraft();
  if (!isObject(value)) return base;

  const projectQuality = isObject(value.project_quality)
    ? value.project_quality
    : {};

  const claimReviews: Record<string, ClaimReview> = {};

  if (Array.isArray(value.claim_reviews)) {
    for (const item of value.claim_reviews) {
      if (!isObject(item) || typeof item.claim_id !== "string") continue;

      claimReviews[item.claim_id] = {
        claim_id: item.claim_id,
        claim_text: String(item.claim_text || ""),
        status: CLAIM_STATUSES.includes(item.status)
          ? item.status
          : "Unverifiable",
        rationale: String(item.rationale || ""),
        evidence_ids: Array.isArray(item.evidence_ids)
          ? item.evidence_ids.filter(
              (id: unknown): id is string => typeof id === "string"
            )
          : [],
      };
    }
  }

  return {
    project_quality: {
      ...normaliseCriterionResults(projectQuality.core_assessments),
      ...normaliseCriterionResults(projectQuality.specific_assessments),
    },
    individual_contribution: normaliseCriterionResults(
      value.individual_contribution
    ),
    demonstrated_competency: normaliseCriterionResults(
      value.demonstrated_competency
    ),
    evidence_register: Array.isArray(value.evidence_register)
      ? value.evidence_register.filter(
          (item: unknown) =>
            isObject(item) &&
            typeof item.evidence_id === "string" &&
            typeof item.source_type === "string"
        )
      : [],
    claim_reviews: claimReviews,
    competency_activities: Array.isArray(value.competency_activities)
      ? value.competency_activities.filter(
          (item: unknown) => isObject(item) && typeof item.activity_id === "string"
        )
      : [],
    recommendation: String(value.recommendation || base.recommendation),
    conclusion: String(value.conclusion || ""),
  };
}

function criterionResult(
  source: Record<string, CriterionResult>,
  id: string
): CriterionResult {
  return source[id] || emptyCriterionResult();
}

function toCriterionArray(
  criteria: Criterion[],
  results: Record<string, CriterionResult>
) {
  return criteria.map((criterion) => {
    const result = criterionResult(results, criterion.id);

    return {
      criterion_id: criterion.id,
      applicability: result.applicability,
      rating:
        result.applicability === "applicable"
          ? result.rating ?? null
          : null,
      rationale: result.rationale.trim(),
      evidence_ids: result.evidence_ids,
      evidence_strength: result.evidence_strength,
    };
  });
}

function toAssessmentPayload(
  draft: AssessmentDraft,
  projectCriteria: Criterion[]
) {
  const coreIds = new Set(PROJECT_CORE.map((item) => item.id));

  return {
    project_quality: {
      core_assessments: toCriterionArray(PROJECT_CORE, draft.project_quality),
      specific_assessments: toCriterionArray(
        projectCriteria.filter((item) => !coreIds.has(item.id)),
        draft.project_quality
      ),
    },
    individual_contribution: toCriterionArray(
      CONTRIBUTION,
      draft.individual_contribution
    ),
    demonstrated_competency: toCriterionArray(
      COMPETENCY,
      draft.demonstrated_competency
    ),
    evidence_register: draft.evidence_register,
    claim_reviews: Object.values(draft.claim_reviews),
    competency_activities: draft.competency_activities,
    recommendation: draft.recommendation,
    conclusion: draft.conclusion.trim(),
  };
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

function makeId(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function removeEvidenceLinks(
  source: Record<string, CriterionResult>,
  evidenceId: string
): Record<string, CriterionResult> {
  return Object.fromEntries(
    Object.entries(source).map(([id, result]) => [
      id,
      {
        ...result,
        evidence_ids: result.evidence_ids.filter((value) => value !== evidenceId),
      },
    ])
  );
}

/* =========================================================
   CRITERION EDITOR
========================================================= */

function CriterionEditor({
  criterion,
  result,
  evidence,
  onChange,
  disabled,
}: {
  criterion: Criterion;
  result: CriterionResult;
  evidence: EvidenceItem[];
  onChange: (next: CriterionResult) => void;
  disabled?: boolean;
}) {
  const update = (patch: Partial<CriterionResult>) =>
    onChange({ ...result, ...patch });

  return (
    <details className="rubric-criterion">
      <summary>
        <b>{criterion.id} — {criterion.name}</b>
        <span className="muted"> · Weight: {criterion.weight}</span>
        <span className="muted">
          {" "}· {result.applicability === "not_applicable"
            ? "N/A"
            : result.rating
              ? `Rating ${result.rating}/4`
              : "Not rated"}
        </span>
      </summary>

      <p className="muted">{criterion.description}</p>

      {criterion.evidence_requirements?.length ? (
        <ul className="muted">
          {criterion.evidence_requirements.map((item, index) => (
            <li key={`${criterion.id}-requirement-${index}`}>{item}</li>
          ))}
        </ul>
      ) : null}

      <label>
        Applicability
        <select
          disabled={disabled}
          value={result.applicability}
          onChange={(event) => {
            const next = event.target.value as Applicability;
            update({
              applicability: next,
              ...(next === "not_applicable"
                ? { rating: undefined, evidence_ids: [] }
                : {}),
            });
          }}
        >
          <option value="applicable">Applicable</option>
          <option value="not_applicable">Not applicable</option>
        </select>
      </label>

      {result.applicability === "not_applicable" ? (
        <label>
          Reason for N/A (minimum 10 characters)
          <textarea
            disabled={disabled}
            minLength={10}
            value={result.rationale}
            onChange={(event) => update({ rationale: event.target.value })}
            placeholder="Explain why this criterion does not apply."
          />
        </label>
      ) : (
        <>
          <label>
            Rating
            <select
              disabled={disabled}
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
                <option key={number} value={number}>{number}</option>
              ))}
            </select>
          </label>

          <label>
            Evidence strength
            <select
              disabled={disabled}
              value={result.evidence_strength}
              onChange={(event) =>
                update({ evidence_strength: event.target.value as EvidenceStrength })
              }
            >
              {EVIDENCE_STRENGTHS.map((strength) => (
                <option key={strength} value={strength}>{strength}</option>
              ))}
            </select>
          </label>

          <label>
            Rationale (minimum 10 characters)
            <textarea
              disabled={disabled}
              minLength={10}
              value={result.rationale}
              onChange={(event) => update({ rationale: event.target.value })}
              placeholder="Explain what was inspected, what it demonstrates and any limitations."
            />
          </label>

          <fieldset>
            <legend>Link inspected evidence</legend>
            {evidence.length === 0 && (
              <p className="muted">Add evidence to the evidence register before linking it here.</p>
            )}
            {evidence.map((item) => (
              <label key={item.evidence_id}>
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={result.evidence_ids.includes(item.evidence_id)}
                  onChange={(event) =>
                    update({
                      evidence_ids: event.target.checked
                        ? [...result.evidence_ids, item.evidence_id]
                        : result.evidence_ids.filter((id) => id !== item.evidence_id),
                    })
                  }
                />{" "}
                {item.description || item.evidence_id}
              </label>
            ))}
          </fieldset>
        </>
      )}
    </details>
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
  const permissions = getStoredUser() as any;

  const allowedTracks: Track[] = Array.isArray(permissions?.assessment_tracks)
    ? permissions.assessment_tracks.filter(
        (item: string): item is Track =>
          item === "company" || item === "academic"
      )
    : ["company", "academic"];

  const [track, setTrack] = useState<Track>(
    allowedTracks.includes("company")
      ? "company"
      : allowedTracks[0] || "company"
  );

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

  const [loadingTrack, setLoadingTrack] = useState(false);
  const [link, setLink] = useState("");

  const { message, setMessage, run } = useRun();

  const current = drafts[track];
  const currentSaved = data.assessments?.[track];
  const claims: any[] = Array.isArray(data.claims) ? data.claims : [];

  const projectSpecific: Criterion[] = useMemo(() => {
    const snapshot = data.rubric_snapshot;
    const candidates = [
      snapshot?.project_specific_criteria,
      snapshot?.project_quality?.specific_criteria,
      data.project_specific_criteria,
    ];

    const found = candidates.find(Array.isArray);
    if (!found) return [];

    return found
      .filter(
        (item: any) =>
          item && typeof item.id === "string" && typeof item.name === "string"
      )
      .map((item: any) => ({
        id: item.id,
        name: item.name,
        weight: Number(item.weight || 0),
        description: String(item.description || ""),
        evidence_requirements: Array.isArray(item.evidence_requirements)
          ? item.evidence_requirements
          : [],
      }));
  }, [data.rubric_snapshot, data.project_specific_criteria]);

  const projectCriteria = useMemo(
    () => [...PROJECT_CORE, ...projectSpecific],
    [projectSpecific]
  );

  const observations: any[] = Array.isArray(data.analysis?.evidence)
    ? data.analysis.evidence
    : [];

  const answers: any[] = Array.isArray(data.student_answers)
    ? data.student_answers
    : [];

  const canUseCompany = allowedTracks.includes("company");
  const canUseAcademic = allowedTracks.includes("academic");
  const finalized = currentSaved?.status === "finalized";

  useEffect(() => {
    if (allowedTracks.length > 0 && !allowedTracks.includes(track)) {
      setTrack(allowedTracks[0]);
    }
  }, [track, allowedTracks.join(",")]);

  useEffect(() => {
    let active = true;

    const loadTrack = async () => {
      if (!data.id || loaded[track] || !allowedTracks.includes(track)) return;

      setLoadingTrack(true);
      setMessage("");

      try {
        const result = await api(`/submissions/${data.id}/assessments/${track}`);
        if (!active) return;

        const content = isObject(result.content) ? result.content : {};

        setDrafts((previous) => ({
          ...previous,
          [track]: normaliseDraft(content),
        }));

        setSavedAt((previous) => ({
          ...previous,
          [track]: result.updated_at || "",
        }));

        setLoaded((previous) => ({ ...previous, [track]: true }));
      } catch (error) {
        if (!active) return;
        setMessage(
          error instanceof Error ? error.message : "Could not load the assessment."
        );
      } finally {
        if (active) setLoadingTrack(false);
      }
    };

    void loadTrack();
    return () => {
      active = false;
    };
  }, [data.id, track, loaded, allowedTracks.join(",")]);

  const updateDraft = (patch: Partial<AssessmentDraft>) => {
    setDrafts((previous) => ({
      ...previous,
      [track]: { ...previous[track], ...patch },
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

  /* SAVE */

  const saveDraft = async () => {
    if (finalized) {
      throw new Error(
        "This assessment is finalized. An authorised administrator must reopen it before editing."
      );
    }

    const payload = toAssessmentPayload(current, projectCriteria);
    const result = await api(
      `/submissions/${data.id}/assessments/${track}/draft`,
      {
        method: "PUT",
        body: JSON.stringify(payload),
      }
    );

    setSavedAt((previous) => ({
      ...previous,
      [track]:
        result.updated_at ||
        result.assessment?.updated_at ||
        new Date().toISOString(),
    }));

    setLoaded((previous) => ({ ...previous, [track]: true }));
    setMessage(`${track === "company" ? "Company" : "Academic"} assessment draft saved.`);
    await reload();
  };

  /* VALIDATION */

  const validateSection = (
    criteria: Criterion[],
    results: Record<string, CriterionResult>,
    sectionName: string
  ): string => {
    for (const criterion of criteria) {
      const result = results[criterion.id];

      if (!result) return `${sectionName}: ${criterion.id} has not been assessed.`;

      if (result.applicability === "not_applicable") {
        if (result.rationale.trim().length < 10) {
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

      if (result.rationale.trim().length < 10) {
        return `${criterion.id}: provide a rationale of at least 10 characters.`;
      }

      if (result.rating >= 3 && result.evidence_ids.length === 0) {
        return `${criterion.id}: ratings of 3 or 4 require linked evidence.`;
      }

      if (
        result.evidence_ids.some(
          (id) => !current.evidence_register.some((item) => item.evidence_id === id)
        )
      ) {
        return `${criterion.id}: one or more linked evidence records are missing.`;
      }
    }

    return "";
  };

  const validateProjectSpecific = (): string => {
    if (projectSpecific.length === 0) {
      return "No project-specific criteria are configured. Configure the project-specific rubric before finalising.";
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

  const validateClaims = (): string => {
    for (const claim of claims) {
      const claimId = String(claim.id || claim.claim_id || "");

      if (!claimId) return "A student claim is missing its claim ID.";

      const review = current.claim_reviews[claimId];
      if (!review) return `Review the student claim: ${claim.title || claimId}.`;

      if (!CLAIM_STATUSES.includes(review.status)) {
        return `Choose a valid review status for ${claim.title || claimId}.`;
      }

      if (review.rationale.trim().length < 10) {
        return `Provide a review rationale of at least 10 characters for ${claim.title || claimId}.`;
      }
    }

    return "";
  };

  const validateActivities = (): string => {
    if (current.competency_activities.length === 0) {
      return "Record at least one competency activity before finalising.";
    }

    const practical = current.competency_activities.find(
      (activity) =>
        activity.activity_type === "practical_modification" &&
        activity.status === "Observed" &&
        activity.reviewer_notes.trim().length >= 10 &&
        activity.evidence_ids.length > 0
    );

    if (!practical) {
      return "Record a directly observed practical modification with reviewer notes and linked evidence before finalising.";
    }

    for (const activity of current.competency_activities) {
      if (activity.description.trim().length < 5) {
        return "Each competency activity needs a meaningful description.";
      }

      if (activity.reviewer_notes.trim().length < 10) {
        return "Each competency activity needs reviewer notes of at least 10 characters.";
      }

      if (
        activity.evidence_ids.some(
          (id) => !current.evidence_register.some((item) => item.evidence_id === id)
        )
      ) {
        return "A competency activity references missing evidence.";
      }
    }

    return "";
  };

  /* FINALIZE */

  const finalise = async () => {
    if (!allowedTracks.includes(track)) {
      throw new Error("You do not have permission to assess this track.");
    }

    if (finalized) throw new Error("This assessment has already been finalized.");

    const projectError = validateProjectSpecific();
    if (projectError) throw new Error(projectError);

    const validationError =
      validateSection(projectCriteria, current.project_quality, "Project quality") ||
      validateSection(CONTRIBUTION, current.individual_contribution, "Individual contribution") ||
      validateSection(COMPETENCY, current.demonstrated_competency, "Demonstrated competency") ||
      validateClaims() ||
      validateActivities();

    if (validationError) throw new Error(validationError);

    if (current.conclusion.trim().length < 30) {
      throw new Error("Overall conclusion must contain at least 30 characters.");
    }

    if (!RECOMMENDATIONS.includes(current.recommendation)) {
      throw new Error("Choose a valid recommendation.");
    }

    if (!window.confirm(`Finalize the ${track} assessment? This will finalize only this track.`)) {
      return;
    }

    const payload = toAssessmentPayload(current, projectCriteria);

    const saveResult = await api(
      `/submissions/${data.id}/assessments/${track}/draft`,
      {
        method: "PUT",
        body: JSON.stringify(payload),
      }
    );

    setSavedAt((previous) => ({
      ...previous,
      [track]:
        saveResult.updated_at ||
        saveResult.assessment?.updated_at ||
        new Date().toISOString(),
    }));

    await post(`/submissions/${data.id}/assessments/${track}/finalize`);

    setMessage(`${track === "company" ? "Company" : "Academic"} assessment finalized.`);
    setLoaded((previous) => ({ ...previous, [track]: false }));
    await reload();
  };

  /* REOPEN */

  const reopen = async () => {
    if (getStoredUser()?.role !== "admin") {
      throw new Error("Only an administrator can reopen an assessment.");
    }

    if (!window.confirm(`Reopen the finalized ${track} assessment?`)) return;

    await post(`/submissions/${data.id}/assessments/${track}/reopen`);
    setLoaded((previous) => ({ ...previous, [track]: false }));
    setMessage(`${track} assessment reopened.`);
    await reload();
  };

  /* EVIDENCE */

  const addEvidence = () => {
    const item: EvidenceItem = {
      evidence_id: makeId("evidence"),
      source_type: "student_explanation",
      description: "",
      reference: "",
    };

    updateDraft({ evidence_register: [...current.evidence_register, item] });
  };

  const updateEvidence = (
    evidenceId: string,
    patch: Partial<EvidenceItem>
  ) => {
    updateDraft({
      evidence_register: current.evidence_register.map((item) =>
        item.evidence_id === evidenceId ? { ...item, ...patch } : item
      ),
    });
  };

  const removeEvidence = (evidenceId: string) => {
    if (!window.confirm("Remove this evidence record? Any links to it will also be removed.")) {
      return;
    }

    updateDraft({
      evidence_register: current.evidence_register.filter(
        (item) => item.evidence_id !== evidenceId
      ),
      project_quality: removeEvidenceLinks(current.project_quality, evidenceId),
      individual_contribution: removeEvidenceLinks(
        current.individual_contribution,
        evidenceId
      ),
      demonstrated_competency: removeEvidenceLinks(
        current.demonstrated_competency,
        evidenceId
      ),
      claim_reviews: Object.fromEntries(
        Object.entries(current.claim_reviews).map(([id, review]) => [
          id,
          {
            ...review,
            evidence_ids: review.evidence_ids.filter((value) => value !== evidenceId),
          },
        ])
      ),
      competency_activities: current.competency_activities.map((activity) => ({
        ...activity,
        evidence_ids: activity.evidence_ids.filter((value) => value !== evidenceId),
      })),
    });
  };

  /* CLAIM REVIEWS */

  const updateClaimReview = (claim: any, patch: Partial<ClaimReview>) => {
    const claimId = String(claim.id || claim.claim_id || "");

    const existing = current.claim_reviews[claimId] || {
      claim_id: claimId,
      claim_text: String(claim.description || claim.title || ""),
      status: "Unverifiable" as ClaimStatus,
      rationale: "",
      evidence_ids: [],
    };

    updateDraft({
      claim_reviews: {
        ...current.claim_reviews,
        [claimId]: {
          ...existing,
          ...patch,
          claim_id: claimId,
          claim_text: String(
            claim.description || claim.title || existing.claim_text
          ),
        },
      },
    });
  };

  /* COMPETENCY ACTIVITIES */

  const addActivity = () => {
    const activity: CompetencyActivity = {
      activity_id: makeId("activity"),
      activity_type: "implementation_walkthrough",
      status: "Not demonstrated",
      description: "",
      reviewer_notes: "",
      evidence_ids: [],
    };

    updateDraft({
      competency_activities: [...current.competency_activities, activity],
    });
  };

  const updateActivity = (
    activityId: string,
    patch: Partial<CompetencyActivity>
  ) => {
    updateDraft({
      competency_activities: current.competency_activities.map((activity) =>
        activity.activity_id === activityId ? { ...activity, ...patch } : activity
      ),
    });
  };

  const removeActivity = (activityId: string) => {
    updateDraft({
      competency_activities: current.competency_activities.filter(
        (activity) => activity.activity_id !== activityId
      ),
    });
  };

  /* RUBRIC RENDERER */

  const renderCriteria = (
    heading: string,
    description: string,
    criteria: Criterion[],
    section: AssessmentSection
  ) => (
    <div>
      <h3>{heading}</h3>
      <p className="muted">{description}</p>

      <p>
        <b>Current weighted average:</b>{" "}
        {calculateScore(criteria, current[section])} / 4
      </p>

      {criteria.map((criterion) => (
        <CriterionEditor
          key={criterion.id}
          criterion={criterion}
          result={criterionResult(current[section], criterion.id)}
          evidence={current.evidence_register}
          disabled={finalized}
          onChange={(result) => updateCriterion(section, criterion.id, result)}
        />
      ))}
    </div>
  );

  if (allowedTracks.length === 0) {
    return (
      <section className="panel">
        <h3>Assessment unavailable</h3>
        <p className="muted">
          Your account has not been assigned a company or academic assessment track.
          Contact your administrator.
        </p>
      </section>
    );
  }

  return (
    <section className="panel">
      {/* 1. INTERN OVERVIEW */}

      <details open>
        <summary><b>1. Intern overview</b></summary>

        <h3>Intern summary</h3>

        <div className="ledger">
          <div>
            <h4>Claimed</h4>
            <p>{data.responsibilities || "No responsibility summary supplied."}</p>

            {claims.map((claim: any, index: number) => (
              <p key={claim.id || claim.claim_id || index}>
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

              {data.contributions && (
                <li>
                  {data.contributions.own} of {data.contributions.total} recent
                  commits attributed to {data.contributions.username}
                </li>
              )}
            </ul>
            <p className="muted">
              Repository observations do not independently prove authorship or runtime correctness.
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
      </details>

      {/* 2. STUDENT VERIFICATION */}

      <details>
        <summary><b>2. Student verification</b></summary>

        <h3>Student questions and answers</h3>
        <p className="muted">
          Student responses are shown for reference. Contribution claims are reviewed separately.
        </p>

        <button
          type="button"
          className="secondary"
          onClick={() =>
            run(async () => {
              const result = await post(`/submissions/${data.id}/response-link`);
              setLink(window.location.origin + result.path);
            })
          }
        >
          Create student answer link
        </button>{" "}

        <button
          type="button"
          className="secondary"
          onClick={() => run(async () => { await reload(); })}
        >
          Check for answers
        </button>

        {link && (
          <p className="notice" style={{ overflowWrap: "anywhere" }}>
            Send privately to the student: {link}
          </p>
        )}

        {answers.map((answer: any, index: number) => (
          <div key={answer.question_id || index}>
            <p><b>{answer.question}</b></p>
            <p>{answer.answer}</p>
          </div>
        ))}

        <hr />

        <h3>Commit history</h3>

        <button
          type="button"
          className="secondary"
          onClick={() =>
            run(async () => {
              await post(`/submissions/${data.id}/contributions`);
              await reload();
            })
          }
        >
          Check commits
        </button>

        {data.contributions && (
          <div>
            <p>
              {data.contributions.username}: {data.contributions.own} of{" "}
              {data.contributions.total} commits
              {data.contributions.capped ? " (latest 100 only)" : ""}
              {data.contributions.first
                ? `, ${data.contributions.first} to ${data.contributions.last}`
                : ""}
            </p>

            <ul>
              {(data.contributions.recent || []).map((item: any) => (
                <li key={item.sha}>
                  {item.date} {item.sha} {item.message}
                </li>
              ))}
            </ul>

            <p className="muted">
              Commit counts are supporting evidence only; they are not a contribution score.
            </p>
          </div>
        )}

        <hr />
        <Viva data={data} reload={reload} />
      </details>

      <hr />

      {/* 3. INDEPENDENT EVALUATION */}

      <details open>
        <summary><b>3. Independent evaluation</b></summary>

        <p className="muted">
          Company and academic assessments are stored separately. Their ratings and conclusions are not averaged or merged.
        </p>

        <div className="track-tabs" role="tablist" aria-label="Assessment track">
          {canUseCompany && (
            <button
              type="button"
              role="tab"
              aria-selected={track === "company"}
              className={track === "company" ? "primary" : "secondary"}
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
              className={track === "academic" ? "primary" : "secondary"}
              onClick={() => setTrack("academic")}
            >
              Academic assessment
            </button>
          )}
        </div>

        {loadingTrack && <p className="muted">Loading {track} assessment...</p>}

        <h3>{track === "company" ? "Company evaluation" : "Academic evaluation"}</h3>

        <p className="muted">
          {track === "company"
            ? "Focus on business or user value, delivery, maintainability, reliability and workplace readiness."
            : "Focus on problem definition, technical depth, engineering principles, methodology and learning outcomes."}
        </p>

        {finalized && (
          <p className="notice">
            This assessment is finalized. Editing is disabled until an authorised administrator reopens it.
          </p>
        )}

        {/* EVIDENCE REGISTER */}

        <details>
          <summary><b>Evidence register</b> ({current.evidence_register.length})</summary>

          <p className="muted">
            Record evidence inspected by the evaluator. Link these records to rubric ratings, claim reviews and competency activities.
          </p>

          {!finalized && (
            <button type="button" className="secondary" onClick={addEvidence}>
              Add evidence record
            </button>
          )}

          {current.evidence_register.map((item) => (
            <div className="rubric-criterion" key={item.evidence_id}>
              <p><b>{item.evidence_id}</b></p>

              <label>
                Evidence source
                <select
                  disabled={finalized}
                  value={item.source_type}
                  onChange={(event) =>
                    updateEvidence(item.evidence_id, {
                      source_type: event.target.value as EvidenceSourceType,
                    })
                  }
                >
                  {EVIDENCE_SOURCE_TYPES.map((source) => (
                    <option key={source.value} value={source.value}>{source.label}</option>
                  ))}
                </select>
              </label>

              <label>
                Description
                <textarea
                  disabled={finalized}
                  value={item.description}
                  onChange={(event) =>
                    updateEvidence(item.evidence_id, { description: event.target.value })
                  }
                  placeholder="Describe the evidence inspected."
                />
              </label>

              <label>
                Reference
                <input
                  disabled={finalized}
                  value={item.reference}
                  onChange={(event) =>
                    updateEvidence(item.evidence_id, { reference: event.target.value })
                  }
                  placeholder="Repository path, document reference, task ID, or other locator"
                />
              </label>

              {!finalized && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => removeEvidence(item.evidence_id)}
                >
                  Remove evidence
                </button>
              )}
            </div>
          ))}
        </details>

        {/* CLAIM REVIEWS */}

        <details>
          <summary><b>Student contribution claim reviews</b> ({claims.length})</summary>

          <p className="muted">
            Review each submitted claim separately. A repository indicator alone is not proof of individual authorship.
          </p>

          {claims.length === 0 && (
            <p className="muted">No structured contribution claims were submitted.</p>
          )}

          {claims.map((claim: any, index: number) => {
            const claimId = String(claim.id || claim.claim_id || "");
            const review = current.claim_reviews[claimId] || {
              claim_id: claimId,
              claim_text: String(claim.description || claim.title || ""),
              status: "Unverifiable" as ClaimStatus,
              rationale: "",
              evidence_ids: [],
            };

            return (
              <div className="rubric-criterion" key={claimId || index}>
                <h4>{claim.title || `Claim ${index + 1}`}</h4>
                <p>{claim.description}</p>

                <label>
                  Review status
                  <select
                    disabled={finalized}
                    value={review.status}
                    onChange={(event) =>
                      updateClaimReview(claim, { status: event.target.value as ClaimStatus })
                    }
                  >
                    {CLAIM_STATUSES.map((status) => (
                      <option key={status} value={status}>{status}</option>
                    ))}
                  </select>
                </label>

                <label>
                  Reviewer rationale
                  <textarea
                    disabled={finalized}
                    minLength={10}
                    value={review.rationale}
                    onChange={(event) =>
                      updateClaimReview(claim, { rationale: event.target.value })
                    }
                    placeholder="Explain why the claim is supported, partially supported, or not verified."
                  />
                </label>

                <fieldset>
                  <legend>Evidence supporting this review</legend>
                  {current.evidence_register.map((evidence) => (
                    <label key={evidence.evidence_id}>
                      <input
                        type="checkbox"
                        disabled={finalized}
                        checked={review.evidence_ids.includes(evidence.evidence_id)}
                        onChange={(event) =>
                          updateClaimReview(claim, {
                            evidence_ids: event.target.checked
                              ? [...review.evidence_ids, evidence.evidence_id]
                              : review.evidence_ids.filter(
                                  (id) => id !== evidence.evidence_id
                                ),
                          })
                        }
                      />{" "}
                      {evidence.description || evidence.evidence_id}
                    </label>
                  ))}
                </fieldset>
              </div>
            );
          })}
        </details>

        {/* RUBRIC GUIDE */}

        <details>
          <summary><b>Rating guide and assessment standards</b></summary>

          <ol>
            {RATING_GUIDE.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ol>

          <p className="muted">
            Evidence strength and competency rating are different. A repository scan alone cannot justify a strong rating for runtime behaviour, test execution or practical competency.
          </p>
        </details>

        {/* A. PROJECT QUALITY */}

        <details>
          <summary>
            <b>A. Project quality</b>
            <span className="muted">
              {" "}· 9 core criteria + project-specific criteria ·{" "}
              {calculateScore(projectCriteria, current.project_quality)}/4
            </span>
          </summary>

          {renderCriteria(
            "A. Project quality",
            "Common project criteria carry 70 points. Project-specific criteria carry 30 points. N/A criteria are excluded from the applicable-weight denominator.",
            projectCriteria,
            "project_quality"
          )}
        </details>

        {/* B. INDIVIDUAL CONTRIBUTION */}

        <details>
          <summary>
            <b>B. Individual contribution</b>
            <span className="muted">
              {" "}· 5 criteria ·{" "}
              {calculateScore(CONTRIBUTION, current.individual_contribution)}/4
            </span>
          </summary>

          {renderCriteria(
            "B. Individual contribution",
            "Evaluate the intern's own contribution, not the overall quality of the team's project.",
            CONTRIBUTION,
            "individual_contribution"
          )}
        </details>

        {/* C. DEMONSTRATED COMPETENCY */}

        <details>
          <summary>
            <b>C. Demonstrated competency</b>
            <span className="muted">
              {" "}· 6 criteria ·{" "}
              {calculateScore(COMPETENCY, current.demonstrated_competency)}/4
            </span>
          </summary>

          {renderCriteria(
            "C. Demonstrated competency",
            "Use explanations and practical demonstrations where possible. Written answers alone should not establish strong practical competency.",
            COMPETENCY,
            "demonstrated_competency"
          )}
        </details>

        {/* PRACTICAL VERIFICATION */}

        <details>
          <summary>
            <b>Practical competency activities</b>
            <span className="muted"> · {current.competency_activities.length} recorded</span>
          </summary>

          <p className="muted">
            Finalisation requires an observed practical modification with reviewer notes and linked evidence.
          </p>

          {!finalized && (
            <button type="button" className="secondary" onClick={addActivity}>
              Add competency activity
            </button>
          )}

          {current.competency_activities.map((activity) => (
            <div className="rubric-criterion" key={activity.activity_id}>
              <p><b>{activity.activity_id}</b></p>

              <label>
                Activity type
                <select
                  disabled={finalized}
                  value={activity.activity_type}
                  onChange={(event) =>
                    updateActivity(activity.activity_id, {
                      activity_type: event.target.value as ActivityType,
                    })
                  }
                >
                  {ACTIVITY_TYPES.map((type) => (
                    <option key={type.value} value={type.value}>{type.label}</option>
                  ))}
                </select>
              </label>

              <label>
                Observation status
                <select
                  disabled={finalized}
                  value={activity.status}
                  onChange={(event) =>
                    updateActivity(activity.activity_id, {
                      status: event.target.value as ActivityStatus,
                    })
                  }
                >
                  {ACTIVITY_STATUSES.map((status) => (
                    <option key={status} value={status}>{status}</option>
                  ))}
                </select>
              </label>

              <label>
                Activity description
                <textarea
                  disabled={finalized}
                  value={activity.description}
                  onChange={(event) =>
                    updateActivity(activity.activity_id, {
                      description: event.target.value,
                    })
                  }
                  placeholder="Describe the task or activity given to the intern."
                />
              </label>

              <label>
                Reviewer notes (minimum 10 characters)
                <textarea
                  disabled={finalized}
                  minLength={10}
                  value={activity.reviewer_notes}
                  onChange={(event) =>
                    updateActivity(activity.activity_id, {
                      reviewer_notes: event.target.value,
                    })
                  }
                  placeholder="Record what the intern demonstrated and what remains unverified."
                />
              </label>

              <fieldset>
                <legend>Link activity evidence</legend>
                {current.evidence_register.map((evidence) => (
                  <label key={evidence.evidence_id}>
                    <input
                      type="checkbox"
                      disabled={finalized}
                      checked={activity.evidence_ids.includes(evidence.evidence_id)}
                      onChange={(event) =>
                        updateActivity(activity.activity_id, {
                          evidence_ids: event.target.checked
                            ? [...activity.evidence_ids, evidence.evidence_id]
                            : activity.evidence_ids.filter(
                                (id) => id !== evidence.evidence_id
                              ),
                        })
                      }
                    />{" "}
                    {evidence.description || evidence.evidence_id}
                  </label>
                ))}
              </fieldset>

              {!finalized && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => removeActivity(activity.activity_id)}
                >
                  Remove activity
                </button>
              )}
            </div>
          ))}
        </details>

        {/* FINAL DECISION */}

        <details open>
          <summary><b>Final decision</b></summary>

          <h3>Track recommendation</h3>

          <label>
            Recommendation
            <select
              disabled={finalized}
              value={current.recommendation}
              onChange={(event) => updateDraft({ recommendation: event.target.value })}
            >
              {RECOMMENDATIONS.map((item) => (
                <option key={item} value={item}>{item}</option>
              ))}
            </select>
          </label>

          <label>
            Overall conclusion (minimum 30 characters)
            <textarea
              disabled={finalized}
              minLength={30}
              value={current.conclusion}
              onChange={(event) => updateDraft({ conclusion: event.target.value })}
              placeholder="Summarise the evidence, strengths, limitations and reasons for this track's recommendation."
            />
          </label>

          {savedAt[track] && (
            <p className="muted">
              Last saved: {new Date(savedAt[track]).toLocaleString()}
            </p>
          )}

          {finalized && (
            <p className="notice">This track has a finalized assessment.</p>
          )}

          {!finalized && (
            <>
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
                Finalize {track} assessment
              </button>
            </>
          )}

          {finalized && getStoredUser()?.role === "admin" && (
            <button
              type="button"
              className="secondary"
              onClick={() => run(reopen)}
            >
              Reopen {track} assessment
            </button>
          )}
        </details>
      </details>

      {/* ADMINISTRATION */}

      {getStoredUser()?.role === "admin" && (
        <div>
          <h3>Administration</h3>
          <button
            type="button"
            className="secondary"
            onClick={() => {
              if (window.confirm("Permanently delete this submission?")) {
                run(async () => {
                  await api(`/submissions/${data.id}`, { method: "DELETE" });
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
        <p className="notice" role="status">{message}</p>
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
          const result = await post("/team/invitations", { email });
          setLink(`${window.location.origin}/invite/${result.invitation_token}`);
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

      <button className="primary">Create invitation</button>

      {link && (
        <p className="notice" style={{ overflowWrap: "anywhere" }}>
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
              if (window.confirm(`Deactivate ${member.name}?`)) {
                run(async () => {
                  await api(`/team/${member.id}/deactivate`, { method: "PATCH" });
                  await load();
                });
              }
            }}
          >
            Deactivate
          </button>
        </p>
      ))}

      {message && <p className="error">{message}</p>}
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
              type={key === "name" ? "text" : key}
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

        {message && <p className="error">{message}</p>}
        <button className="primary full">Create account</button>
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
      const result = await api(`/public/responses/${last()}`);
      setContext(result);
    });
  }, []);

  return (
    <div className="public-page">
      <div className="public-card">
        <h1>{context?.title || "Technical questions"}</h1>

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
                  await post(`/public/responses/${last()}`, { answers });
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
              <button className="primary full">Submit answers</button>
            </form>
          )
        )}

        {message && <p className="error">{message}</p>}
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
  const [rating, setRating] = useState<number>(viva?.rating || 0);
  const [note, setNote] = useState<string>(viva?.note || "");
  const { message, setMessage, run } = useRun();
  const path = `/submissions/${data.id}/viva`;

  useEffect(() => {
    setRating(viva?.rating || 0);
    setNote(viva?.note || "");
  }, [viva?.rating, viva?.note, viva?.sha, viva?.path]);

  return (
    <div>
      <h3>Live code viva</h3>
      <p className="muted">
        Show the student their own code and record how they explain or change it.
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

          <pre style={{ overflowX: "auto" }}>{viva.code}</pre>
          <p>{viva.question}</p>

          <label>
            Rating (1 to 4)
            <select
              value={rating || ""}
              onChange={(event) => setRating(Number(event.target.value))}
            >
              <option value="">Choose...</option>
              {[1, 2, 3, 4].map((number) => (
                <option key={number} value={number}>{number}</option>
              ))}
            </select>
          </label>

          <label>
            What the student said or changed (10+ characters)
            <textarea
              minLength={10}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>

          <button
            type="button"
            className="secondary"
            onClick={() =>
              run(async () => {
                if (rating < 1 || rating > 4) {
                  throw new Error("Choose a viva rating from 1 to 4.");
                }

                if (note.trim().length < 10) {
                  throw new Error("Enter at least 10 characters in the viva note.");
                }

                await api(path, {
                  method: "PATCH",
                  body: JSON.stringify({ rating, note }),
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

      {message && <p className="notice" role="status">{message}</p>}
    </div>
  );
}
