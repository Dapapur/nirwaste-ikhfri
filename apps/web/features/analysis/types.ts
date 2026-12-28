import type { Item } from "@/app/lib/api";

export type AnalysisProps = {
  locationId: string;
  csrfToken: string;
  canWrite: boolean;
  items: Item[];
};
export type ActualWaste = {
  item_id?: string;
  value: string | number | null;
  unit: string;
  status: string;
  provenance: Record<string, string | null>;
  limitations: string[];
}[];

export type Snapshot = {
  snapshot_id: string;
  as_of: string;
  demand_cutoff: string;
  revision: number;
  item_count: number;
  batch_count: number;
  demand_observation_count: number;
};
export type Forecast = {
  forecast_id: string;
  snapshot_id: string;
  cutoff: string;
  horizon_days: number;
  model: string;
  model_version: string;
  provisional: boolean;
  status: string;
  limitations: string[];
  input_provenance: {
    source_id: string;
    kind: string;
    origin: string;
    version: string;
  }[];
  items: {
    item_id: string;
    status: string;
    unit: string;
    target_kind: string | null;
    reason: string | null;
    points: {
      period: string;
      quantity: string;
      unit: string;
      target_kind: string;
      granularity: string;
    }[];
  }[];
};
export type Risk = {
  risk_report_id: string;
  snapshot_id: string;
  location_revision: number;
  cutoff: string;
  horizon_days: number;
  algorithm_version: string;
  status: string;
  limitations: string[];
  forecasts: {
    forecast_id: string;
    model: string;
    model_version: string;
    provisional: boolean;
    status: string;
    source_ids: string[];
  }[];
  items: {
    item_id: string;
    unit: string;
    status: string;
    starting_physical_qty: string | null;
    starting_usable_qty: string | null;
    projected_expired_qty: string | null;
    unmet_qty: string | null;
    ending_physical_qty: string | null;
    ending_usable_qty: string | null;
    daily: {
      period: string;
      demand_qty: string | null;
      fulfilled_qty: string | null;
      unmet_qty: string | null;
    }[];
    batches: {
      entity_kind: string;
      batch_id: string | null;
      inbound_id: string | null;
      source_id: string;
      expiry_on: string | null;
      eligibility: string;
      unit: string;
      projected_expired_qty: string | null;
      ending_physical_qty: string | null;
      ending_usable_qty: string | null;
      status: string;
    }[];
  }[];
};
export type PlanLine = {
  item_id: string;
  unit: string;
  quantity: string | null;
  supplier_id: string | null;
  supplier_term_id: string | null;
  unit_cost_idr: number | null;
  cost_idr: number;
  pack_qty: string | null;
  min_order_qty: string | null;
  lead_days: number | null;
  arrival_on: string | null;
  projected_unmet_demand: string | null;
  projected_expiry_waste: string | null;
  status: string;
  limitations: string[];
};
export type Plan = {
  plan_id: string;
  snapshot_id: string;
  risk_report_id: string;
  location_revision: number;
  cutoff: string;
  horizon_days: number;
  algorithm_version: string;
  budget_idr: number;
  remaining_budget_idr: number;
  total_cost_idr: number;
  status: string;
  item_priority: string[];
  order_bounds: Record<string, string>;
  forecasts: {
    forecast_id: string;
    model: string;
    model_version: string;
    provisional: boolean;
    status: string;
    cutoff: string;
    horizon_days: number;
    source_ids: string[];
  }[];
  lines: PlanLine[];
  limitations: string[];
};
export type Proposal = {
  proposal_id: string;
  location_id: string;
  plan_id: string;
  snapshot_id: string;
  risk_report_id: string;
  location_revision: number;
  version: number;
  status: "pending" | "approved" | "rejected" | "expired" | "stale";
  evidence: Record<string, unknown>;
  created_at: string;
  expires_at: string;
};
export type Decision = {
  decision_id: string;
  proposal_id: string;
  action: "approve" | "reject";
  actor_id: string;
  decided_at: string;
  proposal_version: number;
  version: number;
  location_revision: number;
  reason: string | null;
  status: string;
};
export type Supplier = { supplier_id: string; code: string; name: string };
export type SupplierTermRef = {
  term_id: string;
  supplier_id: string;
  item_id: string;
};
