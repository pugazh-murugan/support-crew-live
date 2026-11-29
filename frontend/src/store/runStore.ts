import { create } from "zustand";
import { ask, openStream } from "../api/client";
import type { AgentName, Packet, ProducedBy, RobotState, RunEvent } from "../types";

const idleRobots = (): Record<AgentName, RobotState> => ({
  assistant: { status: "idle", message: "" },
  search: { status: "idle", message: "" },
  entry: { status: "idle", message: "" },
});

interface RunStore {
  runId: string | null;
  question: string;
  error: string | null;
  running: boolean;
  events: RunEvent[];
  robots: Record<AgentName, RobotState>;
  packets: Packet[];
  pendingStart: Partial<Record<AgentName, string>>;
  finalAnswer: string;
  producedBy: ProducedBy | null;
  sources: string[];
  assistantAnswer: string;
  assistantConfidence: number | null;
  searchAnswer: string;
  searchError: string;
  toast: string | null;

  start: (question: string) => Promise<void>;
  applyEvent: (e: RunEvent) => void;
  packetArrived: (id: string) => void;
  setToast: (msg: string | null) => void;
}

let closeStream: (() => void) | null = null;
let packetSeq = 0;

export const useRunStore = create<RunStore>((set, get) => ({
  runId: null,
  question: "",
  error: null,
  running: false,
  events: [],
  robots: idleRobots(),
  packets: [],
  pendingStart: {},
  finalAnswer: "",
  producedBy: null,
  sources: [],
  assistantAnswer: "",
  assistantConfidence: null,
  searchAnswer: "",
  searchError: "",
  toast: null,

  setToast: (toast) => set({ toast }),

  start: async (question) => {
    closeStream?.();
    set({
      question,
      error: null,
      running: true,
      events: [],
      robots: idleRobots(),
      packets: [],
      pendingStart: {},
      finalAnswer: "",
      producedBy: null,
      sources: [],
      assistantAnswer: "",
      assistantConfidence: null,
      searchAnswer: "",
      searchError: "",
      toast: null,
    });
    try {
      const { run_id } = await ask(question);
      set({ runId: run_id });
      closeStream = openStream(run_id, get().applyEvent, (msg) =>
        set({ running: false, error: msg, toast: msg }),
      );
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Request failed";
      set({ running: false, error: msg, toast: msg });
    }
  },

  applyEvent: (e) =>
    set((s) => {
      const events = [...s.events, e];
      const robots = { ...s.robots };
      const patch = (a: AgentName, p: Partial<RobotState>) => {
        robots[a] = { ...robots[a], ...p };
      };

      switch (e.type) {
        case "run_started":
          return { events, robots: idleRobots() };
        case "agent_started": {
          if (!e.agent) break;
          // If a data packet is still travelling to this agent, wait for it to arrive.
          if (s.packets.some((p) => p.to === e.agent)) {
            return { events, pendingStart: { ...s.pendingStart, [e.agent]: e.message } };
          }
          patch(e.agent, { status: "working", message: e.message });
          break;
        }
        case "tool_called":
        case "tool_result":
          if (e.agent) patch(e.agent, { status: "working", message: e.message });
          break;
        case "agent_finished":
          if (e.agent) patch(e.agent, { status: "done", message: e.message });
          break;
        case "handoff": {
          const d = e.data as { from?: AgentName; to?: AgentName } | null | undefined;
          if (d?.from && d.to) {
            const packet: Packet = { id: `p${++packetSeq}`, from: d.from, to: d.to };
            return { events, robots, packets: [...s.packets, packet] };
          }
          break;
        }
        case "run_finished": {
          const d = (e.data ?? {}) as {
            final_answer?: string;
            produced_by?: ProducedBy;
            sources?: string[];
            assistant?: { answer?: string; confidence?: number };
            search?: { answer?: string };
            search_error?: string;
          };
          return {
            events,
            robots,
            running: false,
            finalAnswer: d.final_answer ?? "",
            producedBy: d.produced_by ?? null,
            sources: d.sources ?? [],
            assistantAnswer: d.assistant?.answer ?? "",
            assistantConfidence:
              typeof d.assistant?.confidence === "number" ? d.assistant.confidence : null,
            searchAnswer: d.search?.answer ?? "",
            searchError: d.search_error ?? "",
          };
        }
        case "error": {
          (Object.keys(robots) as AgentName[]).forEach((a) => {
            if (robots[a].status === "working") patch(a, { status: "error", message: e.message });
          });
          return { events, robots, running: false, error: e.message, toast: e.message };
        }
      }
      return { events, robots };
    }),

  packetArrived: (id) =>
    set((s) => {
      const packet = s.packets.find((p) => p.id === id);
      const packets = s.packets.filter((p) => p.id !== id);
      if (!packet) return { packets };
      const robots = { ...s.robots };
      const pending = { ...s.pendingStart };
      const stillComing = packets.some((p) => p.to === packet.to);
      if (!stillComing && robots[packet.to].status !== "done") {
        robots[packet.to] = {
          status: "working",
          message: pending[packet.to] ?? robots[packet.to].message,
        };
        delete pending[packet.to];
      }
      return { packets, robots, pendingStart: pending };
    }),
}));
