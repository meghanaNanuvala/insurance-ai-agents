export type Decision = "APPROVED" | "DENIED" | "ESCALATED";

export interface Evidence {
  document: string;
  excerpt: string;
}

export interface LineItem {
  item: string;
  parts: number;
  labor_hours: number;
  labor: number;
  refinish: number;
  subtotal: number;
  evidence: Evidence[];
}

export interface Assessment {
  line_items: LineItem[];
  gross_estimate: number;
  deductible: number;
  coverage_limit: number;
  net_payout: number;
  calculation: string;
  not_assessed: { source: string; excerpt: string; note: string }[];
  requires_human_appraisal: boolean;
}

export interface AuditEntry {
  timestamp: string;
  agent: string;
  action: string;
  detail?: string;
}

export interface Claim {
  claim_id: string;
  claim_type?: string;
  decision?: Decision;
  decision_reasoning?: string;
  decision_reason_codes?: string[];
  coverage_verified?: boolean;
  coverage_reasoning?: string;
  fraud_score?: number;
  red_flags?: string[];
  fraud_recommendation?: string;
  estimated_payout?: number;
  assessment?: Assessment;
  compliance_issues?: string[];
  audit_log?: AuditEntry[];
}

export type RunEvent =
  | { t: number; type: "agent_started"; agent: string }
  | { t: number; type: "tool_call"; agent: string; tool: string; args: Record<string, unknown> }
  | { t: number; type: "tool_result"; agent: string; tool: string; output: string }
  | { t: number; type: "handoff"; agent: string; to: string; reason: string }
  | { t: number; type: "agent_message"; agent: string; text: string }
  | { t: number; type: "completed"; claim: Claim | null; final_message: string }
  | { t: number; type: "error"; message: string };

export interface Review {
  action: "approve" | "override";
  ai_decision: Decision | null;
  final_decision: Decision;
  reason: string;
  created_at: string;
}

export interface RunRecord {
  id: string;
  scenario: string;
  mode: "replay" | "live";
  status: "running" | "completed" | "failed";
  created_at: string;
  events: RunEvent[];
  claim: Claim | null;
  reviews: Review[];
}

export interface Scenario {
  id: string;
  title: string;
  summary: string;
  expected: Decision;
  claim: { name: string; policy_number: string; date_of_loss: string; description: string };
  policy: {
    inception_date: string;
    expiration_date: string;
    coverage_limit: number;
    deductible: number;
    coverage_sections: string;
    exclusions: string[];
  };
  documents: { type: string; description?: string; summary?: string; fields?: Record<string, string> }[];
  claims_history: { date: string; type: string; amount: number }[];
  fnol_date: string;
  has_recording: boolean;
}
