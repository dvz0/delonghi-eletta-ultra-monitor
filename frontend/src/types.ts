export interface Snapshot {
  updated_at: number;
  pool: string;
  serial_redacted: string;
  model: string;
  summary: {
    state?: string | null;
    mode?: number | null;
    dispensing?: number | null;
  };
  lan: { ok: boolean; error?: string | null };
  cloud: { ok: boolean; error?: string | null; shadow_errors?: Record<string, string> };
  status: Record<string, unknown>;
  capabilities: Record<string, unknown>;
  statistics: Record<string, unknown>;
  settings: Record<string, unknown>;
  visible_recipes: number[];
  alerts: string[];
  history?: HistoryEntry[];
  control_enabled?: boolean;
}

export type Row = [string, unknown];

export interface HistoryEntry {
  t: number;
  sig: string;
  state: string;
  mode: unknown;
  dispensing: unknown;
  alerts: string[];
  lan: boolean;
  cloud: boolean;
}
