import { create } from 'zustand';

interface AppState {
  wsConnected: boolean;
  wsEverConnected: boolean;
  reconnectAttempt: number;
  wsEventsLastMinute: number;
  wsEventTimestamps: number[];
  lastUpdated: string | null;
  filters: Record<string, unknown>;
  setWsConnected: (value: boolean) => void;
  setReconnectAttempt: (attempt: number) => void;
  recordWsEvents: (count: number) => void;
  touch: () => void;
  setFilters: (filters: Record<string, unknown>) => void;
}

export const useAppStore = create<AppState>((set) => ({
  wsConnected: false,
  wsEverConnected: false,
  reconnectAttempt: 0,
  wsEventsLastMinute: 0,
  wsEventTimestamps: [],
  lastUpdated: null,
  filters: {},
  setWsConnected: (wsConnected) => set((state) => ({
    wsConnected,
    wsEverConnected: wsConnected ? true : state.wsEverConnected,
    reconnectAttempt: wsConnected ? 0 : state.reconnectAttempt
  })),
  setReconnectAttempt: (reconnectAttempt) => set({ reconnectAttempt }),
  recordWsEvents: (count) => set((state) => {
    const now = Date.now();
    const timestamps = [...state.wsEventTimestamps.filter((ts) => now - ts < 60_000), ...Array.from({ length: count }, () => now)];
    return { wsEventTimestamps: timestamps, wsEventsLastMinute: timestamps.length };
  }),
  touch: () => set({ lastUpdated: new Date().toISOString() }),
  setFilters: (filters) => set({ filters })
}));
