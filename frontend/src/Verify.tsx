import { useState } from "react";
import { api, describePoint, json, Probe, Project } from "./api";
import BoardView, { BoardSpec } from "./BoardView";

const STATUS: Record<string, string> = { verified: "verified", verified_open: "verified apart", observed: "observed", inferred: "inferred", unresolved: "unresolved" };

export default function Verify({ project, spec, update, fail }: { project: Project; spec: BoardSpec; update: (p: Project) => void; fail: (e: unknown) => void }) {
  const [ohms, setOhms] = useState("");
  const s = project.suggestion, sum = project.summary;
  const send = (probe: Probe, body: { beep?: boolean; ohms?: number | null }) =>
    api<Project>(`/projects/${project.id}/measurements`, json("POST", { probe: { mode: probe.mode, a: probe.a, b: probe.b }, ...body }))
      .then((p) => { setOhms(""); update(p); }).catch(fail);
  const simulate = () => api<{ beep: boolean | null; ohms: number | null }>(`/projects/${project.id}/simulated-reading`)
    .then((r) => s && send(s, s.mode === "continuity" ? { beep: !!r.beep } : { ohms: r.ohms })).catch(fail);
  return (
    <>
      <div className="stats">
        <div><b>{(sum.confidence * 100).toFixed(1)}%</b><span>probability of top netlist</span></div>
        <div><b>{sum.netlist_classes}</b><span>netlists considered</span></div>
        <div><b>{sum.entropy_bits.toFixed(2)}</b><span>bits of uncertainty</span></div>
        <div><b>{sum.measurements}</b><span>measurements</span></div>
      </div>
      {sum.inconsistent && <p className="banner">A reading matched none of the candidates. Re-check the probe points, or the photos may have been misread. Do not trust the result below.</p>}
      {sum.coverage < 0.95 && <p className="banner">Too much is uncertain to consider every possibility: the candidates cover only {(sum.coverage * 100).toFixed(0)}% of it. The percentages above may be overconfident. Add a clearer photo.</p>}
      {sum.indistinguishable.length > 0 && <p className="banner">Some likely netlists give identical meter readings. Add another photo or inspect by eye.</p>}
      {s ? <div className="card next">
        <h3>Next measurement <span className="muted">expected {s.gain_bits.toFixed(2)} bits</span></h3>
        <p><b>Disconnect power and discharge capacitors first.</b> Set the meter to <b>{s.mode}</b>.</p>
        <p>A: {describePoint(s.a, project.circuit)}<br />B: {describePoint(s.b, project.circuit)}</p>
        <BoardView spec={spec} circuit={project.circuit} probe={s} />
        <div className="row">
          {s.mode === "continuity" ? <>
            <button className="primary" onClick={() => send(s, { beep: true })}>It beeps</button>
            <button className="primary" onClick={() => send(s, { beep: false })}>No beep</button>
          </> : <>
            <input type="number" min="0" step="any" placeholder="ohms" value={ohms} onChange={(e) => setOhms(e.target.value)} />
            <button className="primary" disabled={ohms === ""} onClick={() => send(s, { ohms: Number(ohms) })}>Record</button>
            <button onClick={() => send(s, { ohms: null })}>Over limit (open)</button>
          </>}
          {project.name.startsWith("Demo") && <button className="push" onClick={simulate}>Use simulated reading</button>}
        </div>
      </div> : <p className="card">No further measurement would change much. Anything still marked unresolved cannot be settled with this meter.</p>}
      {project.history.length > 0 && <>
        <h3>Readings</h3>
        <ol>{project.history.map((h, i) => <li key={i}>{h.probe.mode}: {describePoint(h.probe.a, project.circuit)} ↔ {describePoint(h.probe.b, project.circuit)}:
          <b> {h.probe.mode === "continuity" ? (h.reading ? "beep" : "no beep") : h.reading === null ? "open" : `${h.reading} Ω`}</b></li>)}</ol>
        <button onClick={() => api<Project>(`/projects/${project.id}/measurements/last`, { method: "DELETE" }).then(update).catch(fail)}>Undo last</button>
      </>}
      <h3>Connections and provenance</h3>
      <table><thead><tr><th>Between</th><th>P(connected)</th><th>Status</th></tr></thead><tbody>
        {project.connections.map((c, i) => <tr key={i}>
          <td>{describePoint(c.a, project.circuit)} ↔ {describePoint(c.b, project.circuit)}</td>
          <td>{(c.probability * 100).toFixed(1)}%</td>
          <td><span className={`badge ${c.status}`}>{STATUS[c.status]}</span></td></tr>)}
      </tbody></table>
      <p className="muted">Only “verified” rows rest on a low-resistance meter reading. Observed and inferred rows are estimates.</p>
    </>
  );
}
