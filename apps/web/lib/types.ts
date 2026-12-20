// Exact TypeScript mirror of core/contracts.py (v2) and the v1 models it re-exports from core/schemas.py.
// Datetimes arrive as ISO-8601 strings. Keep in sync when the backend contract changes.

// ---------------------------------------------------------------------------
// v1 building blocks (core/schemas.py)
// ---------------------------------------------------------------------------
export type VerificationStatus = "verified" | "inferred" | "unknown" | "rejected";

export interface Evidence {
  id: string;
  claim: string;
  status: VerificationStatus;
  source_url?: string | null;
  source_title?: string | null;
  excerpt?: string | null;
  retrieved_at?: string | null;
  produced_by: string;
  note?: string | null;
}

export interface ProductInput {
  name: string;
  description: string;
  category: string;
  certifications: string[];
  price_range_eur?: string | null;
  exw_price_eur?: number | null;
  shelf_life?: string | null;
  min_order_quantity?: string | null;
  packaging?: string | null;
}

export interface CompanyProfile {
  name: string;
  country: string;
  sector: string;
  description: string;
  website?: string | null;
  export_objectives: string;
  is_illustrative: boolean;
  products: ProductInput[];
}

export interface RegulatoryFlag {
  topic: string;
  why_it_matters: string;
  status: "needs_human_verification";
}

export interface ProductIntelligence {
  product_name: string;
  key_attributes: string[];
  differentiators: string[];
  japan_positioning: string;
  target_channels: string[];
  readiness_score: number;
  readiness_gaps: string[];
  regulatory_flags: RegulatoryFlag[];
  assumptions: string[];
}

export interface MarketEvidence {
  sector_summary: string;
  channels: string[];
  observations: Evidence[];
  risks: string[];
}

export type ChannelType =
  | "importer" | "distributor" | "trading_company" | "retailer"
  | "department_store" | "e_commerce" | "food_service" | "other";

export interface ProspectCandidate {
  id: string;
  name: string;
  website?: string | null;
  channel_type: ChannelType;
  location?: string | null;
  discovery_source_url?: string | null;
  discovery_reason: string;
  is_illustrative: boolean;
}

export interface ProspectDossier {
  prospect: ProspectCandidate;
  summary: string;
  business_activities: string[];
  portfolio_signals: string[];
  evidence: Evidence[];
  unknowns: string[];
}

export interface FactorScore {
  score: number;
  rationale: string;
}

export interface FitFactors {
  product_category_fit: FactorScore; // P
  channel_compatibility: FactorScore; // C
  market_positioning: FactorScore; // M
  distribution_capability: FactorScore; // D
  regional_relevance: FactorScore; // R
  evidence_quality: FactorScore; // E (computed in code)
}

export type MatchTier = "high" | "medium" | "review";

export interface MatchResult {
  prospect_id: string;
  prospect_name: string;
  factors: FitFactors;
  score: number;
  tier: MatchTier;
  rationale: string;
  missing_information: string[];
  disclaimer: string;
}

export interface SimulatedObjection {
  objection_en: string;
  objection_ja: string;
  suggested_response_en: string;
  label: "AI-simulated — not real buyer feedback";
}

export interface LanguageIssue {
  code: string;
  level: "fail" | "warn";
  message: string;
}

export type ProposalStatus = "draft" | "approved" | "sent" | "replied" | "declined";

export interface Proposal {
  id: string;
  prospect_id: string;
  prospect_name: string;
  subject_ja: string;
  body_ja: string;
  back_translation_en: string;
  cultural_notes: string[];
  placeholders_to_fill: string[];
  simulated_objections: SimulatedObjection[];
  language_issues: LanguageIssue[];
  status: ProposalStatus;
  requires_human_review: true;
}

export interface QACheck {
  target: string;
  result: "pass" | "flag" | "fail";
  reason: string;
}

export interface QAReport {
  checks: QACheck[];
  verified_claims: number;
  inferred_claims: number;
  unknown_claims: number;
  rejected_claims: number;
  overall: "pass" | "pass_with_flags" | "fail";
}

export interface NextAction {
  priority: number; // 1..5
  action: string;
  owner: "founder" | "ai" | "buyer";
  related_prospect_id?: string | null;
}

export type BuyerOutcome = "positive" | "neutral" | "negative" | "no_reply";

export interface BuyerResponse {
  proposal_id: string;
  outcome: BuyerOutcome;
  notes: string;
  recorded_at: string;
}

// ---------------------------------------------------------------------------
// v2 contracts (core/contracts.py)
// ---------------------------------------------------------------------------
export interface ProjectSettings {
  max_prospects: number; // 1..40
  top_proposals: number; // 1..10
  fx_eur_jpy: number; // > 0
  target_channels: string[];
  language: "en" | "ro" | "ja";
}

export interface ProjectCreate {
  company?: CompanyProfile | null;
  website_url?: string | null;
  settings?: Partial<ProjectSettings>;
}

export interface Project {
  id: string;
  created_at: string;
  company?: CompanyProfile | null;
  website_url?: string | null;
  settings: ProjectSettings;
  job_ids: string[];
}

export type TaskStatus = "pending" | "running" | "done" | "failed" | "skipped";
export type JobStatus = "queued" | "running" | "completed" | "failed";

export interface JobProgress {
  total: number;
  done: number;
  failed: number;
  running: number;
  pending: number;
}

export interface Job {
  id: string;
  project_id: string;
  mode: "mock" | "live";
  status: JobStatus;
  created_at: string;
  updated_at: string;
  finished_at?: string | null;
  progress: JobProgress;
  error?: string | null;
}

export interface Event {
  job_id: string;
  seq: number;
  at: string;
  level: "info" | "warn" | "error";
  agent: string;
  task_key?: string | null;
  message: string;
}

export interface RegulatoryItem {
  topic: string;
  authority: string;
  requirement_summary: string;
  applies_because: string;
  official_source_url?: string | null;
  priority: "blocker" | "important" | "check";
  status: "needs_human_verification";
}

export interface RegulatoryChecklist {
  product_name: string;
  category: string;
  items: RegulatoryItem[];
  disclaimer: string;
}

export interface LandedCostInput {
  exw_price_eur: number;
  units: number;
  freight_eur_total: number;
  insurance_pct: number;
  tariff_pct: number;
  consumption_tax_pct: number;
  import_costs_jpy_total: number;
  importer_margin_pct: number;
  wholesale_margin_pct: number;
  retail_margin_pct: number;
  fx_eur_jpy: number;
}

export interface CostLine {
  label: string;
  jpy_per_unit: number;
  note: string;
}

export interface LandedCostScenario {
  product_name: string;
  input: LandedCostInput;
  lines: CostLine[];
  landed_cost_jpy: number;
  importer_price_jpy: number;
  wholesale_price_jpy: number;
  shelf_price_jpy: number;
  shelf_price_multiple: number;
  assumptions: string[];
  exw_price_source: "producer" | "default";
  is_estimate: true;
}

export interface SpecField {
  label_ja: string;
  label_en: string;
  value: string;
  status: "provided" | "to_confirm";
}

export interface SpecSheet {
  product_name_ja: string;
  product_name_en: string;
  fields: SpecField[];
  notes: string[];
}

export interface Shortlist {
  prospect_ids: string[];
  rationale: string;
}

export type FollowUpChannel = "email" | "phone" | "sample" | "meeting" | "trade_fair" | "other";

export interface FollowUpStep {
  prospect_id: string;
  prospect_name: string;
  step: string;
  due_in_business_days: number;
  channel: FollowUpChannel;
  note: string;
}

export interface FollowUpPlan {
  steps: FollowUpStep[];
  principles: string[];
}

export interface Citation {
  ref: string;
  label: string;
  url?: string | null;
  status?: VerificationStatus | null;
}

export interface CopilotRequest {
  question: string;
}

export interface CopilotAnswer {
  question: string;
  answer: string;
  citations: Citation[];
  grounded: boolean;
  mode: "mock" | "live";
}

export type PipelineStage =
  | "discovered" | "researched" | "qualified" | "proposal_drafted"
  | "approved" | "sent" | "replied" | "declined";

export interface ProductView {
  key: string;
  input: ProductInput;
  intel?: ProductIntelligence | null;
  regulatory?: RegulatoryChecklist | null;
  market?: MarketEvidence | null;
  pricing?: LandedCostScenario | null;
  specsheet?: SpecSheet | null;
}

export interface ProspectView {
  candidate: ProspectCandidate;
  dossier?: ProspectDossier | null;
  match?: MatchResult | null;
  proposal?: Proposal | null;
  stage: PipelineStage;
  adjusted_score?: number | null;
  responses: BuyerResponse[];
}

export interface TaskView {
  key: string;
  kind: string;
  agent: string;
  status: TaskStatus;
  deps: string[];
  detail: string;
  duration_ms?: number | null;
}

export interface TelemetrySummary {
  calls?: number;
  live_calls?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  models?: string[] | Record<string, number>;
  [k: string]: unknown;
}

export interface Workspace {
  project: Project;
  job: Job;
  tasks: TaskView[];
  events: Event[];
  company?: CompanyProfile | null;
  products: ProductView[];
  prospects: ProspectView[];
  shortlist?: Shortlist | null;
  followup?: FollowUpPlan | null;
  qa?: QAReport | null;
  next_actions: NextAction[];
  telemetry_summary: TelemetrySummary;
}

// GET /health
export interface Health {
  status: string;
  mode: "mock" | "live" | string;
  storage: string;
  model?: string | null;
  client_executes: boolean;
  live_ready: boolean;
  version: string;
}

export interface ApproveBody {
  approved_by: string;
  subject_ja?: string;
  body_ja?: string;
}

export interface ResponseBody {
  outcome: BuyerOutcome;
  notes: string;
}
