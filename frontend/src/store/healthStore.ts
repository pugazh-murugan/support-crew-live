import { create } from "zustand";
import { health, type Health } from "../api/client";

interface HealthStore {
  health: Health | null;
  /** null = not checked yet */
  online: boolean | null;
  refresh: () => Promise<void>;
}

export const useHealth = create<HealthStore>((set) => ({
  health: null,
  online: null,
  refresh: async () => {
    try {
      set({ health: await health(), online: true });
    } catch {
      set({ online: false });
    }
  },
}));
