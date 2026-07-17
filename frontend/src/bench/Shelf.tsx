import { useEffect, useState } from "react";
import { api } from "../api";
import { Icon, Select } from "../ui";
import { Library } from "./parts";
import { Bench, send, Shelf as ShelfData } from "./types";

export default function Shelf({ fail }: { fail: (e: unknown) => void }) {
  const [data, setData] = useState<ShelfData | null>(null);
  const [name, setName] = useState("");
  const [objective, setObjective] = useState("");
  const [board, setBoard] = useState("arduino_uno");
  const [boards, setBoards] = useState<Library["boards"]>({});
  useEffect(() => { api<Library>("/bench/library").then((l) => setBoards(l.boards)).catch(fail); }, [fail]);
  useEffect(() => { api<ShelfData>("/bench").then(setData).catch(fail); }, [fail]);
  const start = () => send<Bench>("", "POST", { name, objective, board }).then((b) => { location.hash = `/p/${b.project.id}`; }).catch(fail);
  return (
    <div className="shelf">
      <form className="card intake" onSubmit={(e) => { e.preventDefault(); if (name.trim() || objective.trim()) start(); }}>
        <h2>New project</h2>
        <label className="field"><span>Name</span><input placeholder="e.g. Plant watering alarm" value={name} onChange={(e) => setName(e.target.value)} /></label>
        <div className="field"><span>Board</span><Select label="Board" value={board} onChange={setBoard}
          options={Object.entries(boards).map(([v, b]) => ({ value: v, label: b.name, hint: `${b.logic} V logic` }))} /></div>
        <label className="field"><span>Objective</span><textarea rows={3} placeholder="What should it do, and where will it be used?" value={objective} onChange={(e) => setObjective(e.target.value)} /></label>
        <div className="row"><button className="primary" type="submit" disabled={!name.trim() && !objective.trim()}><Icon name="plus" />Create project</button></div>
      </form>
      <h3>Projects</h3>
      {data && !data.projects.some((p) => !p.archived) && <p className="muted">No projects in progress. Finished ones are in the <a href="#/archive">archive</a>.</p>}
      <div className="tags">{data?.projects.filter((p) => !p.archived).map((p) => (
        <button key={p.id} className="card jobtag" onClick={() => { location.hash = `/p/${p.id}`; }}>
          <div className="thumb"><img src={`/api/bench/${p.id}/diagram.svg?v=${p.updated}`} alt="" loading="lazy" /></div><b>{p.name}</b><span className="muted">{p.objective.slice(0, 110) || "No objective yet"}</span>
          <span className="small muted meta"><Icon name="clock" size={13} />{new Date(p.updated * 1000).toLocaleDateString()} · revision {p.revisions}</span>
        </button>))}</div>
    </div>
  );
}
