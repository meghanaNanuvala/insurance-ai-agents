import type { Decision, RunEvent, RunRecord, Scenario } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let message = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join(" ");
    } catch {
      /* keep the generic message */
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const getConfig = () => request<{ live_available: boolean }>("/api/config");

export const getScenarios = () => request<Scenario[]>("/api/scenarios");

export const createRun = (scenario: string, mode: "replay" | "live", passcode?: string) =>
  request<{ run_id: string }>("/api/runs", {
    method: "POST",
    body: JSON.stringify({ scenario, mode, passcode: passcode || null }),
  });

export const getRun = (runId: string) => request<RunRecord>(`/api/runs/${runId}`);

export const submitReview = (
  runId: string,
  action: "approve" | "override",
  reason: string,
  finalDecision?: Decision,
) =>
  request<RunRecord>(`/api/runs/${runId}/review`, {
    method: "POST",
    body: JSON.stringify({ action, reason, final_decision: finalDecision ?? null }),
  });

/** Follow a run's server-sent events. Returns a function that stops listening. */
export function followRun(
  runId: string,
  onEvent: (ev: RunEvent) => void,
  onEnd: () => void,
  onError: (message: string) => void,
): () => void {
  const source = new EventSource(`/api/runs/${runId}/events`);
  let finished = false;
  source.onmessage = (msg) => onEvent(JSON.parse(msg.data) as RunEvent);
  source.addEventListener("end", () => {
    finished = true;
    source.close();
    onEnd();
  });
  source.onerror = () => {
    if (finished) return;
    source.close();
    onError("Lost the connection to the server while the run was streaming.");
  };
  return () => source.close();
}
