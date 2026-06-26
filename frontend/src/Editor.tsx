import { useEffect, useState } from "react";
import { api, Circuit, Component, json, Project } from "./api";
import BoardView, { BoardSpec } from "./BoardView";
import Schematic from "./Schematic";

export default function Editor({ project, spec, update, fail }: { project: Project; spec: BoardSpec; update: (p: Project) => void; fail: (e: unknown) => void }) {
  const [draft, setDraft] = useState<Circuit>(project.circuit);
  const [selected, setSelected] = useState<string | null>(null);
  const [placing, setPlacing] = useState<number | null>(null);
  useEffect(() => { setDraft(project.circuit); }, [project.circuit]);
  const part = draft.components.find((c) => c.id === selected);
  const change = (patch: Partial<Component>) => setDraft({ ...draft, components: draft.components.map((c) => c.id === selected ? { ...c, ...patch } : c) });
  const movePin = (hole: string) => {
    if (!part || placing === null) return;
    const pins = [...part.pins] as [string, string];
    pins[placing] = hole;
    const { leads, ...attrs } = part.attrs;
    change({ pins, attrs });
    setPlacing(null);
  };
  const add = (kind: string) => {
    const prefix = { resistor: "R", led: "D", capacitor: "C", wire: "W" }[kind]!;
    let n = 1;
    while (draft.components.some((c) => c.id === `${prefix}${n}`)) n++;
    const id = `${prefix}${n}`;
    setDraft({ ...draft, components: [...draft.components, { id, kind, pins: ["a40", "a44"], value: kind === "resistor" ? 1000 : kind === "capacitor" ? 1e-6 : null, attrs: {} }] });
    setSelected(id);
  };
  const dirty = JSON.stringify(draft) !== JSON.stringify(project.circuit);
  const save = () => api<Project>(`/projects/${project.id}/circuit`, json("PUT", draft)).then(update).catch(fail);
  return (
    <>
      {project.edited && <p className="banner">Hand-edited schematic: your claim, not verified by measurement. <button onClick={() => api<Project>(`/projects/${project.id}/circuit`, { method: "DELETE" }).then(update).catch(fail)}>Restore reconstruction</button></p>}
      <Schematic circuit={draft} />
      <h3>Breadboard editor</h3>
      <BoardView spec={spec} circuit={draft} selected={selected} onSelect={setSelected} onHole={movePin} />
      <div className="row">
        {["resistor", "led", "capacitor", "wire"].map((k) => <button key={k} onClick={() => add(k)}>+ {k}</button>)}
        <button className="primary push" disabled={!dirty} onClick={save}>Apply changes</button>
      </div>
      {part ? <div className="row">
        <strong>{part.id}</strong>
        {[0, 1].map((t) => <button key={t} className={placing === t ? "on" : ""} onClick={() => setPlacing(t)}>
          {part.kind === "led" ? (t ? "cathode" : "anode") : `lead ${t + 1}`}: {part.pins[t]}</button>)}
        {(part.kind === "resistor" || part.kind === "capacitor") && <label>{part.kind === "resistor" ? "Ω" : "F"}
          <input type="number" min="0" step="any" value={part.value ?? ""} onChange={(e) => change({ value: e.target.value ? Number(e.target.value) : null })} /></label>}
        {part.kind === "led" && <button onClick={() => change({ pins: [part.pins[1], part.pins[0]] })}>flip polarity</button>}
        <button onClick={() => { setDraft({ ...draft, components: draft.components.filter((c) => c.id !== part.id) }); setSelected(null); }}>delete</button>
        {placing !== null && <span className="muted">click a hole to move the lead</span>}
      </div> : <p className="muted">Click a part to edit it.</p>}
    </>
  );
}
