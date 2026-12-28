// Mirrors src/ppc/api/schemas.py, src/ppc/api/history.py and src/ppc/policy/schema.py.
// src/types/contract.test.ts fails if they drift apart
// (regenerate openapi.json with `uv run python scripts/export_contract.py`).

export type Action = "no_warning" | "specific_warning" | "mask_redact" | "request_review" | "block";
export type Evidence = "image" | "caption" | "both";
export type Variant = "M1" | "M2" | "M3" | "M4";
export type Risk = "low" | "high";

export interface Region {
  x: number;
  y: number;
  w: number;
  h: number;
}
export interface Span {
  start: number;
  end: number;
}

export interface Finding {
  category: string;
  score: number;
  evidence: Evidence;
  image_region: Region | null;
  caption_spans: Span[];
  rule_id: string | null;
  reason: string | null;
}

export interface CategoryResult {
  category: string;
  risk: Risk;
  score: number;
  detected: boolean;
  evidence: Evidence | null;
  threshold: number | null;
  above_threshold: boolean;
  action: Action;
  rule_id: string | null;
}

/** One modality's answer for the same post (D-072). Unavailable views carry the reason. */
/** KW = the caption keyword baseline (D-095): a word list, not a trained model. */
export type ViewDetector = Variant | "KW";
export type Input = "image" | "caption";

export interface ModalityView {
  view: "image" | "caption" | "combined";
  detector: ViewDetector;
  available: boolean;
  reason: string | null;
  action: Action | null;
  findings: Finding[];
  categories: CategoryResult[];
}

export interface AnalyzeResponse {
  action: Action;
  policy_on: boolean;
  policy_version: string;
  detector: Variant;
  mock: boolean;
  model: string | null;
  findings: Finding[];
  categories: CategoryResult[];
  /** Which parts of the post were read (detector + caption keyword baseline, D-095). */
  inputs_checked: Input[];
  /** Keyword baseline that read the caption, or null. Not a trained model. */
  caption_baseline: string | null;
  comparison: ModalityView[] | null;
  analysis_id: string | null;
}

export interface AnalyzeRequest {
  image: File;
  caption: string;
  variant: Variant;
  policy_on: boolean;
  save_history: boolean;
  compare?: boolean;
}

export interface VersionInfo {
  app_version: string;
  git_sha: string;
  environment: string;
  policy_version: string;
  detector: "mock" | "model";
  model: string | null;
  variants: Variant[];
  history: boolean;
}

// GET /policy — the written policy the API applies now (D-062).
export interface PolicyRule {
  id: string;
  category: string;
  risk: Risk;
  when: {
    score_at_least: number;
    score_below: number | null;
    evidence: Evidence[];
    disagreement_at_least: number | null;
  };
  action: Exclude<Action, "no_warning">;
  reason: string;
  source: string;
}

export interface Policy {
  version: string;
  status: "mock" | "interim" | "draft" | "frozen";
  categories: Record<string, Risk>;
  baseline: { warn_at_least: number };
  rules: PolicyRule[];
}

// POST /policy/simulate
export interface ScoreInput {
  category: string;
  score: number;
  evidence: Evidence;
}
export interface SimulateRequest {
  policy: Policy;
  scores: ScoreInput[];
  policy_on: boolean;
}
export interface FindingDecision {
  category: string;
  score: number;
  evidence: Evidence;
  action: Action;
  rule_id: string | null;
  reason: string | null;
}
export interface SimulateResponse {
  decision: { action: Action; policy_on: boolean; policy_version: string; findings: FindingDecision[] };
  categories: CategoryResult[];
}
export interface PolicyErrorBody {
  detail: string;
  errors: { loc: string[]; msg: string }[];
}

// /history (metadata only, D-065)
export interface HistoryCategory {
  category: string;
  risk: string;
  score: number;
  threshold: number | null;
  action: Action;
  rule_id: string | null;
}
export interface HistoryItem {
  id: string;
  created_at: string;
  mock: boolean;
  model: string | null;
  policy_version: string;
  detector: Variant;
  policy_on: boolean;
  action: Action;
  top_category: string | null;
  top_score: number | null;
  categories: HistoryCategory[];
}
export interface HistoryPage {
  enabled: boolean;
  retention_days: number;
  total: number;
  items: HistoryItem[];
}
export interface HistoryQuery {
  q?: string;
  action?: Action | "";
  detector?: Variant | "";
  limit?: number;
  offset?: number;
}

// GET /results — read from committed files only (rule 5)
export interface Interval {
  estimate: number | null;
  low: number | null;
  high: number | null;
  n_boot?: number;
  alpha?: number;
  unstable?: boolean;
}
export interface Provenance {
  timestamp_utc?: string | null;
  git_sha?: string | null;
  environment?: string | null;
}
export interface ModelCardCategory {
  val_ap: number | null;
  ece_before: number | null;
  ece_after: number | null;
  threshold: number | null;
  recall_at_threshold: number | null;
  val_positives: number;
}
export type ServedModel =
  | { available: false; reason: string }
  | {
      available: true;
      name: string;
      kind?: string;
      variants?: string[];
      categories?: string[];
      label_space?: string;
      data?: string;
      head?: string;
      calibration?: string;
      val_macro_ap?: number;
      per_category?: Record<string, ModelCardCategory>;
      policy_version?: string;
      not_for?: string;
      provenance?: Provenance | null;
    };
export interface CalibrationBin {
  [key: string]: number | null;
}
export interface SourceBlock {
  n_posts: number;
  n_groups: number;
  rq1?: Record<string, { macro_f1: Interval; macro_ap: Interval; high_risk_recall: Interval }>;
  rq2?: Record<
    string,
    { difference: number | null; low: number | null; high: number | null; p_holm?: number | null }
  >;
  calibration?: Record<
    string,
    {
      macro_ece: number | null;
      per_category: Record<string, { ece: number; brier: number; positives: number }>;
    }
  >;
  [key: string]: unknown;
}
export type Evaluation =
  | { available: false; split: string; reason: string; command: string }
  | {
      available: true;
      split: string;
      rehearsal: boolean;
      provenance: Provenance | null;
      policy: { file: string; version: string; status: string } | null;
      policy_model: string | null;
      models: string[];
      seeds: number[];
      categories: Record<string, Risk>;
      by_source: Record<string, SourceBlock>;
    };
export interface ResultsResponse {
  served_model: ServedModel;
  evaluation: { val: Evaluation; test: Evaluation };
}

// GET /datasets
export interface DatasetInfo {
  id: string;
  name: string;
  available: boolean;
  reason?: string;
  kind?: string;
  unit?: string;
  split_by?: string;
  source?: string | null;
  source_commit?: string | null;
  manifest_sha256?: string | null;
  counts?: Record<string, number | null>;
  per_split?: Record<string, Record<string, number>>;
  label_positives?: Record<string, number>;
  profile_attributes?: Record<string, number>;
  note?: string;
  provenance?: Provenance | null;
  report: string;
}
export interface TaxonomyCategory {
  id: string | null;
  name: string;
  tier: string;
}
export interface TargetCounts {
  items: number | null;
  positives: Record<string, number>;
  items_without_any_target: number | null;
  of_which_public: number | null;
  of_which_only_labels_outside_the_taxonomy: number | null;
}
export interface SheetStatus {
  sheet: string;
  posts: number | null;
  annotated: number | null;
  annotators: string[];
  errors: number;
}
/** Pilot prevalence → projected validation positives (D-020, D-102); a planning estimate. */
export interface PowerCategory {
  id: string;
  name: string | null;
  tier: string | null;
  prevalence?: number | null;
  prevalence_low?: number | null;
  val_expected?: number | null;
  val_pessimistic?: number | null;
  recall_ci_halfwidth_val?: number | null;
  below_min?: boolean | null;
}
export interface PowerInfo {
  basis: string | null;
  min_val_positives: number | null;
  assumed_recall_for_ci: number | null;
  n_posts: number | null;
  val_posts: number | null;
  pilot_posts: Record<string, number | null>;
  categories: PowerCategory[];
  flagged: string[];
  flagged_high_risk: string[];
  provenance: Provenance | null;
}
/** Label-quality reports (D-118): every number from a committed results/p1 file. */
export interface AgreementRow {
  id: string;
  name: string | null;
  kappa: number | null;
  alpha: number | null;
  positive_agreement: number | null;
  negative_agreement: number | null;
  pabak: number | null;
  ac1: number | null;
  meets_gate: boolean | null;
  n_both_assessable: number | null;
}
export interface QualityInfo {
  practice: {
    annotator: string;
    share_correct: number | null;
    correct: number | null;
    decisions: number | null;
    passed: boolean | null;
  }[];
  agreements: { kind: string; n_items: number | null; categories: AgreementRow[]; below_gate: string[] }[];
  annotators: {
    annotator: string;
    done: number | null;
    sessions: number | null;
    median_seconds_per_post: number | null;
    fast_share: number | null;
    uncertain_share: number | null;
    warnings: string[];
  }[];
  reasons: {
    conflicts: number | null;
    not_coded: number | null;
    categories: Record<string, Record<string, number | string | null>>;
  } | null;
  data_card: boolean;
}
export interface ProgressStep {
  id: string;
  label: string;
  status: "done" | "in_progress" | "open";
  source: string;
}
export interface MappingRow {
  source_label: string;
  decision: string;
  target_id: string | null;
  target: string | null;
  tier: string | null;
}
export interface LabelsInfo {
  available: boolean;
  schema_version: string;
  taxonomy: TaxonomyCategory[];
  mapping: { valid: boolean; rows: number; mapped: number; excluded: number } | null;
  finevip_targets: Record<string, TargetCounts>;
  finevip_targets_note: string | null;
  prism_eligibility: {
    posts: number;
    eligible: number;
    excluded_no_image: number;
    excluded_no_caption: number;
  } | null;
  annotation: {
    valid: boolean;
    errors: number;
    warnings: number;
    sheets: SheetStatus[];
    leakage: Record<string, number | null>;
    provenance: Provenance | null;
  } | null;
  power?: PowerInfo | null;
  quality?: QualityInfo | null;
  progress?: ProgressStep[];
  mapping_rows?: MappingRow[];
  gate: string;
  gate_frozen: boolean;
  reports: string[];
}
export interface DatasetsResponse {
  datasets: DatasetInfo[];
  label_inventory: string | null;
  labels?: LabelsInfo;
}

// Field lists used by the contract test.
export const FINDING_FIELDS = [
  "category",
  "score",
  "evidence",
  "image_region",
  "caption_spans",
  "rule_id",
  "reason",
] as const;
export const RESPONSE_FIELDS = [
  "action",
  "policy_on",
  "policy_version",
  "detector",
  "mock",
  "model",
  "findings",
  "categories",
  "inputs_checked",
  "caption_baseline",
  "comparison",
  "analysis_id",
] as const;
export const CATEGORY_RESULT_FIELDS = [
  "category",
  "risk",
  "score",
  "detected",
  "evidence",
  "threshold",
  "above_threshold",
  "action",
  "rule_id",
] as const;
export const HISTORY_ITEM_FIELDS = [
  "id",
  "created_at",
  "mock",
  "model",
  "policy_version",
  "detector",
  "policy_on",
  "action",
  "top_category",
  "top_score",
  "categories",
] as const;
export const ACTIONS: readonly Action[] = [
  "no_warning",
  "specific_warning",
  "mask_redact",
  "request_review",
  "block",
];
/** The three actions of the thesis (§1.5). Policy files use only these (D-071). */
export const THESIS_ACTIONS: readonly Action[] = ["no_warning", "specific_warning", "request_review"];
export const VARIANTS: readonly Variant[] = ["M1", "M2", "M3", "M4"];
