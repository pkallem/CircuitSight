import { useEffect, useState } from "react";
import { api, Project } from "./api";

export default function Simulate({ project, fail }: { project: Project; fail: (e: unknown) => void }) {
  const [op, setOp] = useState<any>(null);
  const [tran, setTran] = useState<{ time: number[]; nodes: Record<string, number[]> } | null>(null);
  const [duration, setDuration] = useState(0.05);
  useEffect(() => { api(`/projects/${project.id}/simulate`).then(setOp).catch(fail); }, [project.id, fail]);
  const colors = ["#3a7bd5", "#e0455a", "#2e9e6b", "#c2803a", "#8a5cc2", "#888"];
  const tmax = tran?.time.at(-1) || 1;
  const vmax = tran ? Math.max(1, ...Object.values(tran.nodes).flat()) : 1;
  return (
    <>
      <div className="row">
        <button className="primary" onClick={() => api(`/projects/${project.id}/simulate`).then(setOp).catch(fail)}>DC operating point</button>
        <button onClick={() => api<any>(`/projects/${project.id}/simulate?analysis=tran&duration=${duration}`).then(setTran).catch(fail)}>Power-on transient</button>
        <label>seconds <input type="number" value={duration} step="0.01" min="0.001" onChange={(e) => setDuration(Number(e.target.value))} /></label>
      </div>
      <p className="muted">Simulates the {project.edited ? "hand-edited schematic" : "most probable reconstruction"} with generic part models.</p>
      {op && <>
        {op.warnings.map((w: string) => <p key={w} className="banner">{w}</p>)}
        <table><thead><tr><th>Part</th><th>Voltage</th><th>Current</th><th>Power</th></tr></thead><tbody>
          {Object.entries<any>(op.components).map(([id, r]) => <tr key={id}><td>{id}</td><td>{r.voltage.toFixed(3)} V</td>
            <td>{r.current == null ? "–" : `${(r.current * 1000).toFixed(3)} mA`}</td><td>{r.power == null ? "–" : `${(r.power * 1000).toFixed(2)} mW`}</td></tr>)}
        </tbody></table>
      </>}
      {tran && <svg viewBox="0 0 600 240" className="plot">
        <path d="M40 10 V210 H590" fill="none" stroke="currentColor" />
        <text x={4} y={18}>{vmax.toFixed(1)} V</text><text x={4} y={212}>0</text><text x={540} y={228}>{tmax.toPrecision(2)} s</text>
        {Object.entries(tran.nodes).map(([name, v], i) => <g key={name}>
          <polyline fill="none" stroke={colors[i % colors.length]} strokeWidth={1.5}
            points={v.map((y, k) => `${40 + (tran.time[k] / tmax) * 550},${210 - (y / vmax) * 200}`).join(" ")} />
          <text x={50 + i * 60} y={232} fill={colors[i % colors.length]}>{name}</text></g>)}
      </svg>}
    </>
  );
}
