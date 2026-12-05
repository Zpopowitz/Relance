export type ProjectType =
  | "new_construction"
  | "major_renovation"
  | "systems_repair"
  | "other"
  | string;

export type TierName = "critical" | "high" | "medium" | "low" | string;

export interface RiskFactor {
  key: string;
  label: string;
  weight: number;
  raw_value: number | string;
  normalized: number;
  contribution: number;
  source_file: string;
  source_is_simulated: boolean;
  explanation: string;
}

export interface ProjectCost {
  total_usd: number;
  capital_plan_usd: number;
  estimate_low_usd: number;
  estimate_high_usd: number;
  basis: string;
  sources: string[];
}

export interface ProjectRisk {
  score: number;
  rank: number;
  tier: TierName;
  factors: RiskFactor[];
}

export interface Project {
  project_id: string;
  project_name: string;
  school_name: string;
  building_id: string | null;
  neighborhood: string | null;
  project_type: ProjectType;
  needs_building_program: boolean;
  cost: ProjectCost;
  risk: ProjectRisk;
  data_flags: string[];
  brief_path: string;
  rank_stability: RankStability | null;
}

export interface RankStability {
  median: number;
  p10: number;
  p90: number;
  label: string;
  pct_funded: number | null;
  pct_in_top10: number | null;
}

export interface StabilityMembership {
  project_id: string;
  pct_funded: number | null;
  median_rank: number | null;
  base_rank: number | null;
}

export interface ProjectsFile {
  generated_at: string;
  budget_total_usd: number;
  budget_source: string;
  weights: Record<string, number>;
  projects: Project[];
  warnings: string[];
}

export interface ArchSheet {
  sheet_number: string;
  title: string;
  svg_path: string;
}

export interface ArchProject {
  project_id: string;
  project_name: string;
  school_name: string;
  building_id: string | null;
  design_enrollment: number | null;
  grades: string;
  gross_sf: number | null;
  program_path: string;
  program_md_path: string;
  sheets: ArchSheet[];
  planset_pdf_path: string | null;
  model_glb: string | null;
  render: string | null;
  render_cutaway: string | null;
  walkthrough: string | null;
  sources: string[];
  assumptions: string[];
}

export interface ArchitectureIndex {
  generated_at: string;
  projects: ArchProject[];
}

export interface ProgramSpace {
  category: string;
  name: string;
  count: number;
  nsf_each: number;
  nsf_total: number;
  notes: string;
}

export interface BuildingProgram {
  project_id: string;
  design_enrollment: number | null;
  enrollment_is_simulated: boolean;
  grades: string;
  standard: string;
  spaces: ProgramSpace[];
  total_nsf: number | null;
  grossing_factor: number | null;
  gross_sf: number | null;
  assumptions: string[];
  sources: string[];
}

export interface PublishedFunded {
  project_id: string;
  amount_usd: number;
  cumulative_usd: number;
  rank: number;
}

export interface PublishedDeferred {
  project_id: string;
  amount_usd: number;
  rank: number;
  reason: string;
}

export interface PublishedAllocation {
  budget_total_usd: number;
  method: string;
  funded: PublishedFunded[];
  deferred: PublishedDeferred[];
  cut_line_rank: number;
  unallocated_usd: number;
  robust_funded: StabilityMembership[];
  swing_projects: StabilityMembership[];
}

export type FundingChoice = "auto" | "fund" | "defer";

export interface ProjectOverride {
  score: number | null;
  funding: FundingChoice;
  reviewer: string;
  reason: string;
  at: string;
}

export interface AuditEntry {
  id: string;
  at: string;
  actor: string;
  action: string;
  project_id: string;
  detail: string;
  reason: string;
}

export interface SnapshotRow {
  project_id: string;
  project_name: string;
  school_name: string;
  score: number;
  rank: number;
  tier: string;
  decision: "funded" | "deferred";
  amount_usd: number;
  reason: string;
}

export interface ApprovalSnapshot {
  id: string;
  at: string;
  approver: string;
  note: string;
  weights: Record<string, number>;
  overrides: Record<string, ProjectOverride>;
  rows: SnapshotRow[];
  budget_total_usd: number;
  funded_usd: number;
  deferred_usd: number;
  unallocated_usd: number;
  cut_line_rank: number;
  signature: string;
}

export interface Catalog {
  source: "fixture" | "output";
  generatedAt: string;
  budgetTotal: number;
  budgetSource: string;
  publishedWeights: Record<string, number>;
  projects: Project[];
  factorOrder: string[];
  factorLabels: Record<string, string>;
  architectureById: Map<string, ArchProject>;
  publishedAllocation: PublishedAllocation | null;
  costModel: CostModel | null;
  enrichment: EnrichmentIndex | null;
  warnings: string[];
}

export interface IndicatorMeta {
  key: string;
  label: string;
  source_url: string;
  retrieved: string;
}

export interface EnrichmentBuilding {
  building_id: string;
  school_name: string;
  flags: string[];
  values: Record<string, unknown>;
}

export interface EnrichmentIndex {
  generated_at: string;
  indicators: Record<string, IndicatorMeta>;
  byBuilding: Record<string, EnrichmentBuilding>;
}

export interface DelaySlice {
  label: string;
  usd: number;
  source: string;
  is_simulated: boolean;
}

export interface CostRange {
  p10: number;
  p50: number;
  p90: number;
}

export interface CostModelProject {
  project_id: string;
  project_name: string;
  school_name: string;
  building_id: string | null;
  neighborhood: string | null;
  project_type: string;
  capital_plan_usd: number;
  escalated_usd: number;
  msba_reimbursement_usd: number;
  msba_reimbursement_rate: number;
  msba_eligible: boolean;
  msba_in_pipeline: boolean;
  net_city_cost_usd: number;
  delay_1yr_usd: number;
  delay_3yr_usd: number;
  delay_5yr_usd: number;
  delay_3yr_rank: number;
  range: CostRange | null;
  delay_range: CostRange | null;
  horizons: Record<"1yr" | "3yr" | "5yr", DelaySlice[]>;
  notes: string[];
  data_flags: string[];
}

export interface CostModel {
  generated_at: string;
  description: string;
  problems: string[];
  totals: {
    project_count: number;
    capital_plan_usd: number;
    escalated_usd: number;
    msba_reimbursement_usd: number;
    net_city_cost_usd: number;
    delay_1yr_usd: number;
    delay_3yr_usd: number;
    delay_3yr_once_usd: number;
    delay_5yr_usd: number;
  };
  uncertainty: PackageUncertainty | null;
  projects: CostModelProject[];
}

export interface PackageUncertainty {
  draws: number | null;
  envelope_usd: number | null;
  gross: CostRange | null;
  net: CostRange | null;
  gross_fy27_only: CostRange | null;
  point_gross: number | null;
  point_net: number | null;
  method: string;
}
