export type AgentName = "assistant" | "search" | "entry";

export type EventType =
  | "run_started"
  | "agent_started"
  | "tool_called"
  | "tool_result"
  | "agent_finished"
  | "handoff"
  | "run_finished"
  | "error";

export interface RunEvent {
  run_id: string;
  ts: number;
  type: EventType;
  agent: AgentName | null;
  message: string;
  data?: Record<string, unknown> | null;
}

export type RobotStatus = "idle" | "working" | "done" | "error";

export interface RobotState {
  status: RobotStatus;
  message: string;
}

export interface Packet {
  id: string;
  from: AgentName;
  to: AgentName;
}

export type ProducedBy = "assistant" | "search" | "none";

export interface KbStats {
  chunks: number;
  sources: { source: string; source_type: string; chunks: number }[];
}

export const AGENTS: AgentName[] = ["assistant", "search", "entry"];

export const AGENT_META: Record<AgentName, { label: string; color: string }> = {
  assistant: { label: "Assistant", color: "#4f9dff" },
  search: { label: "Search Assistant", color: "#ffb347" },
  entry: { label: "Entry Agent", color: "#b57bff" },
};
