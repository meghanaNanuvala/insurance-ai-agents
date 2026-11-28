import type { RunEvent } from "./types";

/** The seven agents, in pipeline order, with what each one does in plain terms. */
export const AGENTS = [
  { name: "FNOLAgent", label: "Intake", role: "Creates the claim record from the first notice of loss" },
  { name: "DocumentParser", label: "Documents", role: "Reads the claim form, photos and police report" },
  { name: "CoverageAgent", label: "Coverage", role: "Checks the policy period and exclusions" },
  { name: "FraudScreener", label: "Fraud screen", role: "Scores the claim for known red flags" },
  { name: "AssessmentAgent", label: "Assessment", role: "Prices the damage from photo evidence" },
  { name: "DecisionAgent", label: "Decision", role: "Approves, denies or escalates to a person" },
  { name: "ComplianceAgent", label: "Compliance", role: "Checks the decision and can veto it" },
] as const;

export type AgentStatus = "waiting" | "working" | "done";

export interface AgentView {
  name: string;
  label: string;
  role: string;
  status: AgentStatus;
  startedAt?: number;
  finishedAt?: number;
  result?: string;
  handoff?: { to: string; reason: string };
  args?: Record<string, unknown>;
}

/** Turn a raw tool result into one readable line. */
function summarizeResult(tool: string, output: string): string {
  if (tool === "assess_damage") {
    try {
      const a = JSON.parse(output);
      return `Estimated payout $${Number(a.net_payout).toLocaleString()} from ${a.line_items.length} line items`;
    } catch {
      return "Assessment complete";
    }
  }
  return output.replace(/\s+/g, " ").trim();
}

export function deriveAgents(events: RunEvent[], finished: boolean): AgentView[] {
  const views: AgentView[] = AGENTS.map((a) => ({ ...a, status: "waiting" }));
  const byName = new Map(views.map((v) => [v.name, v]));
  let current: AgentView | undefined;

  for (const ev of events) {
    if (ev.type === "agent_started") {
      if (current) {
        current.status = "done";
        current.finishedAt = ev.t;
      }
      current = byName.get(ev.agent);
      if (current) {
        current.status = "working";
        current.startedAt = ev.t;
      }
    } else if (ev.type === "tool_call") {
      const v = byName.get(ev.agent);
      if (v && ev.tool === "process_fnol") v.args = ev.args;
    } else if (ev.type === "tool_result") {
      const v = byName.get(ev.agent);
      if (v) v.result = summarizeResult(ev.tool, ev.output);
    } else if (ev.type === "handoff") {
      const v = byName.get(ev.agent);
      if (v) v.handoff = { to: ev.to, reason: ev.reason };
    } else if (ev.type === "completed" || ev.type === "error") {
      if (current) {
        current.status = "done";
        current.finishedAt = ev.t;
      }
    }
  }
  if (finished && current && current.status === "working") current.status = "done";
  return views;
}

export const labelFor = (name: string) => AGENTS.find((a) => a.name === name)?.label ?? name;
