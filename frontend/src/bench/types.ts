import { api, json } from "../api";

export interface End { part: string; pin: string }
export interface Wire { a: End; b: End; status: string; how?: string; evidence?: string; alternative?: boolean }
export interface Design { summary?: string; could_not_see?: string[]; photo_advice?: string[];
  parts: { id: string; type: string; name?: string; value?: string }[]; wires: Wire[] }
export interface Verdict { applicable: boolean; reason?: string; steps: string[]; fixes?: string[]; introduces?: { message: string }[]; parts_delta?: number }
export interface Analysis { rows: { when: string; part: string; mA: number; mW: number | null }[]; note: string }
export interface Proposal { title: string; why: string; gain: string; cost: string; priority: string; verdict: Verdict }
export interface Option { name: string; pros: string[]; cons: string[]; cost: string; effort: string; verdict: Verdict | null }
export interface Advice {
  id: string; kind: string; revision: number; question: string; created: number;
  result: { headline: string; answer?: string; proposals?: Proposal[]; questions?: string[];
    decisions?: { decision: string; recommendation: string; options: Option[] }[];
    steps?: { title: string; do: string; check: string }[]; shopping?: string[]; code?: string; code_language?: string; cautions?: string[]; corrected?: string[]; firmware_problems?: string[] };
}
export interface Brief { name: string; objective: string; constraints: string; inventory: string; level: string; built: string; notes: string; tags: string; board: string }
export interface Bench {
  project: Brief & { id: string; archived: number | null }; revision: number; head: number; design: Design; photos: number[];
  findings: { severity: string; message: string }[]; analysis: Analysis; steps: { wire: number; text: string }[]; questions: { wire: number; question: string }[];
  bom: { part: string; value: string; qty: number; refs: string[] }[];
  history: { n: number; source: string; note: string; created: number }[]; advice: Advice[];
}
export interface Entry { id: string; name: string; objective: string; built: string; notes: string; tags: string; archived: number | null;
  created: number; updated: number; revisions: number; photos: number[]; parts: { type: string; name: string }[] }
export interface Shelf { projects: Entry[]; agents: Record<string, string> }

const HEADERS = { "X-CircuitSight": "1" };
export const send = <T,>(path: string, method: string, body?: unknown): Promise<T> => {
  const init = body === undefined ? { method, headers: {} } : json(method, body);
  return api<T>(`/bench${path}`, { ...init, headers: { ...init.headers, ...HEADERS } });
};
/** Shrink a photo before sending: hosts limit request size, and 2000 px is enough to read pins. */
async function shrink(file: File): Promise<Blob> {
  const image = await createImageBitmap(file).catch(() => null);
  if (!image) return file;
  const scale = Math.min(1, 2000 / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale); canvas.height = Math.round(image.height * scale);
  canvas.getContext("2d")!.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done) => canvas.toBlob((b) => done(b ?? file), "image/jpeg", 0.85));
}
export const upload = async <T,>(path: string, files: FileList | File[]): Promise<T> => {
  const photos = await Promise.all(Array.from(files).map(async (f) => [await shrink(f), f.name] as const));
  // Kept photos go one per request; photos to be read go together.
  const batches = path.includes("read=false") ? photos.map((p) => [p]) : [photos];
  let reply!: T;
  for (const batch of batches) {
    const form = new FormData();
    batch.forEach(([blob, name]) => form.append("photos", blob, name));
    reply = await api<T>(`/bench${path}`, { method: "POST", body: form, headers: HEADERS });
  }
  return reply;
};
