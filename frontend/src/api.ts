export type Point = ["lead", string, number] | ["strip", string];
export interface Component { id: string; kind: string; pins: [string, string]; value: number | null; attrs: Record<string, any> }
export interface Supply { plus: string; minus: string; volts: number }
export interface Circuit { components: Component[]; supply: Supply | null; name: string }
export interface Probe { mode: "continuity" | "resistance"; a: Point; b: Point }
export interface Part { id: string; kind: string; holes: Record<string, number>[]; values: Record<string, number>; flip_prob: number; attrs: Record<string, any> }
export interface Project {
  id: string; name: string; photos: number; supply: Supply; edited: boolean; circuit: Circuit;
  observation: { parts: Part[] };
  history: { probe: Probe; reading: boolean | number | null }[];
  summary: { confidence: number; entropy_bits: number; candidates: number; coverage: number; netlist_classes: number; measurements: number;
    inconsistent: boolean; indistinguishable: { classes: number; probability: number }[] };
  suggestion: (Probe & { gain_bits: number }) | null;
  connections: { a: Point; b: Point; probability: number; status: string }[];
  issues: { severity: string; code: string; message: string }[];
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init);
  if (response.status === 401 && !path.startsWith("/auth/")) dispatchEvent(new Event("cs:signed-out"));
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `${response.status} ${response.statusText}`);
  }
  return response.json();
}
export const json = (method: string, body: unknown): RequestInit =>
  ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const KIND_COLOR: Record<string, string> = { resistor: "#c2803a", led: "#e0455a", capacitor: "#3a7bd5", wire: "#2e9e6b", diode: "#8a5cc2", switch: "#777" };

export function formatValue(kind: string, v: number | null): string {
  if (v == null) return "unknown";
  if (kind === "capacitor") return v >= 1e-6 ? `${+(v * 1e6).toPrecision(3)} µF` : `${+(v * 1e9).toPrecision(3)} nF`;
  return v >= 1e6 ? `${v / 1e6} MΩ` : v >= 1e3 ? `${+(v / 1e3).toPrecision(3)} kΩ` : `${v} Ω`;
}

export function leadHole(circuit: Circuit, id: string, t: number): string | undefined {
  const c = circuit.components.find((x) => x.id === id);
  return c && (c.attrs.leads ?? c.pins)[t];
}

export function describePoint(p: Point, circuit: Circuit): string {
  if (p[0] === "lead") return `${p[1]} lead ${p[2] === 0 ? "①" : "②"} (near ${leadHole(circuit, p[1], p[2]) ?? "?"})`;
  const s = p[1];
  const rail: Record<string, string> = { "T+": "top + rail", "T-": "top − rail", "B+": "bottom + rail", "B-": "bottom − rail" };
  return rail[s] ?? `column ${s.slice(3)}, rows ${s.startsWith("top") ? "a–e" : "f–j"}`;
}
