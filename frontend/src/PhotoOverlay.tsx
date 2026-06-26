import { useState } from "react";
import { KIND_COLOR, Project } from "./api";

export default function PhotoOverlay({ project }: { project: Project }) {
  const [view, setView] = useState(0);
  const [show, setShow] = useState(true);
  const [size, setSize] = useState<[number, number]>([1600, 1000]);
  const current = Math.min(view, project.photos - 1);
  const probeLead = (id: string, t: number) => {
    const s = project.suggestion;
    if (!s) return null;
    return ([["A", s.a], ["B", s.b]] as const).find(([, p]) => p[0] === "lead" && p[1] === id && p[2] === t)?.[0] ?? null;
  };
  return (
    <section className="card">
      <div className="row">
        <h2>Photograph</h2>
        {project.photos > 1 && Array.from({ length: project.photos }, (_, i) =>
          <button key={i} className={i === current ? "on" : ""} onClick={() => setView(i)}>View {i + 1}</button>)}
        <label className="push"><input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} /> overlay</label>
      </div>
      <div className="photo">
        <img src={`/api/projects/${project.id}/photos/${current}`} alt="breadboard"
          onLoad={(e) => setSize([e.currentTarget.naturalWidth, e.currentTarget.naturalHeight])} />
        {show && <svg viewBox={`0 0 ${size[0]} ${size[1]}`}>
          {project.observation.parts.map((part) => {
            const points: number[][] | undefined = part.attrs.photo?.[String(current)];
            if (!points) return null;
            const confidence = Math.min(...part.holes.map((h) => Math.max(...Object.values(h))));
            const color = KIND_COLOR[part.kind];
            const [a, b] = points;
            return (
              <g key={part.id}>
                <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={color} strokeWidth={3} strokeDasharray={confidence < 0.9 ? "10 8" : undefined} />
                {points.map((p, t) => <g key={t}>
                  <circle cx={p[0]} cy={p[1]} r={probeLead(part.id, t) ? 18 : 10} fill={probeLead(part.id, t) ? "#ffd60a" : "none"} stroke={color} strokeWidth={3} />
                  {probeLead(part.id, t) && <text x={p[0]} y={p[1] + 7} textAnchor="middle" fontSize={22} fontWeight={700}>{probeLead(part.id, t)}</text>}
                </g>)}
                <text x={(a[0] + b[0]) / 2} y={(a[1] + b[1]) / 2 - 14} textAnchor="middle" className="tag" fill={color}>
                  {part.id} {(confidence * 100).toFixed(0)}%</text>
              </g>);
          })}
        </svg>}
      </div>
      <p className="muted">Percentages are the calibrated probability of the less certain lead’s hole, from vision alone. Dashed: below 90%.</p>
    </section>
  );
}
