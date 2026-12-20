// Mirrors core/schemas.py. Keep in sync when the backend contract changes.
export type Status = "verified" | "inferred" | "unknown" | "rejected";

export interface Evidence {
  id: string; claim: string; status: Status; source_url?: string | null; source_title?: string | null;
  excerpt?: string | null; produced_by: string; note?: string | null;
}
export interface Factor { score: number; rationale: string }
export interface Prospect {
  id: string; name: string; website?: string | null; channel_type: string; location?: string | null;
  discovery_source_url?: string | null; discovery_reason: string; is_illustrative: boolean;
}
export interface Dossier {
  prospect: Prospect; summary: string; business_activities: string[]; portfolio_signals: string[];
  evidence: Evidence[]; unknowns: string[];
}
export interface Match {
  prospect_id: string; prospect_name: string; score: number; tier: "high" | "medium" | "review";
  rationale: string; missing_information: string[]; disclaimer: string;
  factors: Record<
    "product_category_fit" | "channel_compatibility" | "market_positioning" |
    "distribution_capability" | "regional_relevance" | "evidence_quality", Factor>;
}
export interface Objection { objection_en: string; objection_ja: string; suggested_response_en: string; label: string }
export interface Proposal {
  id: string; prospect_id: string; prospect_name: string; subject_ja: string; body_ja: string;
  back_translation_en: string; cultural_notes: string[]; placeholders_to_fill: string[];
  simulated_objections: Objection[]; status: string; requires_human_review: boolean;
  language_issues: { code: string; level: "fail" | "warn"; message: string }[];
}
export interface Step { agent: string; status: string; duration_ms: number; detail: string }
export interface ProductIntel {
  product_name: string; key_attributes: string[]; differentiators: string[]; japan_positioning: string;
  target_channels: string[]; readiness_score: number; readiness_gaps: string[];
  regulatory_flags: { topic: string; why_it_matters: string }[]; assumptions: string[];
}
export interface Run {
  id: string; project_id: string; mode: "mock" | "live"; status: string; created_at: string;
  steps: Step[]; product_intelligence: ProductIntel[]; candidates: Prospect[]; dossiers: Dossier[];
  matches: Match[]; proposals: Proposal[];
  market_evidence?: { sector_summary: string; channels: string[]; observations: Evidence[]; risks: string[] } | null;
  qa?: { overall: string; verified_claims: number; inferred_claims: number; unknown_claims: number;
         rejected_claims: number; checks: { target: string; result: string; reason: string }[] } | null;
  next_actions: { priority: number; action: string; owner: string }[];
  telemetry: { agent: string; mode: string; model?: string; ms: number; prompt_tokens?: number | null;
               completion_tokens?: number | null }[];
  finished_at?: string | null;
  error?: string | null;
}
export interface RankingRow {
  prospect_id: string; prospect_name: string; model_score: number; adjusted_score: number; tier: string;
  real_outcomes: string[];
}
export interface Project { id: string; company: { name: string; country: string; is_illustrative: boolean;
  description: string; products: { name: string; category: string }[] } }
