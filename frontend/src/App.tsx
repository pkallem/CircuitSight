import { useCallback, useEffect, useState } from "react";
import { Icon, Select } from "./ui";
import Archive from "./bench/Archive";
import Auth, { signOut, User } from "./Auth";
import BenchProject from "./bench/Project";
import Shelf from "./bench/Shelf";
import { api, formatValue, Project } from "./api";
import { useBoard } from "./BoardView";
import Editor from "./Editor";
import PhotoOverlay from "./PhotoOverlay";
import Simulate from "./Simulate";
import Verify from "./Verify";

export default function App() {
  const [hash, setHash] = useState(location.hash);
  const [error, setError] = useState("");
  const fail = useCallback((e: unknown) => setError(e instanceof Error ? e.message : String(e)), []);
  useEffect(() => {
    const changed = () => { setHash(location.hash); setError(""); };
    addEventListener("hashchange", changed);
    return () => removeEventListener("hashchange", changed);
  }, []);
  const [user, setUser] = useState<User | null | undefined>(undefined);  // undefined: still asking
  useEffect(() => {
    api<User>("/auth/me").then(setUser).catch(() => setUser(null));
    const out = () => setUser(null);
    addEventListener("cs:signed-out", out);
    return () => removeEventListener("cs:signed-out", out);
  }, []);
  useEffect(() => {
    if (!error) return;
    const timer = setTimeout(() => setError(""), 7000);
    return () => clearTimeout(timer);
  }, [error]);
  const [, page, id] = hash.split("/");
  // The breadboard research tool only exists on a local server.
  if (hash.startsWith("#lab") && ["localhost", "127.0.0.1"].includes(location.hostname)) return <Breadboard />;
  if (user === undefined) return null;
  if (!user) return <Auth done={(u) => { setError(""); setUser(u); }} />;
  return (
    <>
      <header>
        <h1><a href="#/"><Icon name="logo" size={20} />Circuit<span>Sight</span></a></h1>
        <nav><a className={`navlink${!page ? " on" : ""}`} href="#/"><Icon name="grid" />Projects</a>
          <a className={`navlink${page === "archive" ? " on" : ""}`} href="#/archive"><Icon name="archive" />Archive</a>
          {page === "p" && <span className="navlink on"><Icon name="board" />Editor</span>}</nav>
        <span className="push account"><span className="avatar" aria-hidden="true">{user.name.slice(0, 1).toUpperCase()}</span><span className="who">{user.name}</span>
          <button className="ghost sm" onClick={() => signOut().finally(() => { location.hash = "/"; setUser(null); })}>Sign out</button></span>
      </header>
      {error && <p className="error toast" role="alert" title="Dismiss" onClick={() => setError("")}>{error}</p>}
      {page === "p" && id ? <BenchProject key={id} id={id} fail={fail} /> : page === "archive" ? <Archive fail={fail} /> : <Shelf fail={fail} />}
    </>
  );
}

function Breadboard() {
  const spec = useBoard();
  const [project, setProject] = useState<Project | null>(null);
  const [list, setList] = useState<{ id: string; name: string }[]>([]);
  const [tab, setTab] = useState(location.hash.split("/")[2] || "Verify");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [supply, setSupply] = useState({ plus: "T+3", minus: "T-3", volts: 5 });
  const [demoIndex, setDemoIndex] = useState(3);
  const fail = useCallback((e: unknown) => setError(e instanceof Error ? e.message : String(e)), []);
  const update = useCallback((p: Project) => { setProject(p); setError(""); }, []);
  const refresh = useCallback(() => api<{ id: string; name: string }[]>("/projects").then(setList).catch(fail), [fail]);
  const open = useCallback((id: string) => api<Project>(`/projects/${id}`).then((p) => { update(p); location.hash = `lab/${id}`; }).catch(fail), [fail, update]);
  useEffect(() => { refresh(); const [, last] = location.hash.split("/"); if (last) open(last); }, [refresh, open]);
  const create = (path: string, init: RequestInit) => {
    setBusy(true); setError("");
    api<Project>(path, init).then((p) => { update(p); location.hash = `lab/${p.id}`; refresh(); }).catch(fail).finally(() => setBusy(false));
  };
  const upload = (files: FileList | null) => {
    if (!files?.length) return;
    const form = new FormData();
    Array.from(files).forEach((f) => form.append("photos", f));
    form.append("name", files[0].name);
    Object.entries(supply).forEach(([k, v]) => form.append(k, String(v)));
    create("/projects", { method: "POST", body: form });
  };
  return (
    <>
      <header>
        <h1><a href="#/"><Icon name="logo" size={20} />Circuit<span>Sight</span></a></h1>
        <nav><a className="navlink" href="#/"><Icon name="grid" />Projects</a><a className="navlink" href="#/archive"><Icon name="archive" />Archive</a><span className="navlink on"><Icon name="gauge" />Breadboard lab</span></nav>
      </header>
      <div className="labbar card">
        <div className="field wide"><span>Project</span><Select label="Open project" placeholder="Open a project" value={project?.id ?? ""} onChange={open}
          options={list.map((p) => ({ value: p.id, label: p.name }))} /></div>
        {(["plus", "minus", "volts"] as const).map((k) => <label key={k} className="field short"><span>{k === "volts" ? "Supply (V)" : k === "plus" ? "+ hole" : "− hole"}</span>
          <input value={supply[k]} onChange={(e) => setSupply({ ...supply, [k]: k === "volts" ? Number(e.target.value) || 0 : e.target.value })} /></label>)}
        <label className="button primary"><Icon name="camera" />Upload photos<input type="file" accept="image/*" multiple hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} /></label>
        <span className="push row bottom">
          <label className="field short"><span>Demo board no.</span><input type="number" min={0} max={9999} value={demoIndex} onChange={(e) => setDemoIndex(Number(e.target.value))} /></label>
          <button onClick={() => create(`/demo?index=${demoIndex}`, { method: "POST" })}><Icon name="board" />Open demo</button>
        </span>
      </div>
      {error && <p className="error">{error}</p>}
      {busy && <p className="muted pad">Analysing photos…</p>}
      {!project || !spec ? <main className="empty"><div className="card">
        <h2>Photo → netlist, with the uncertainty left in</h2>
        <p>Upload one to six photos of the same unchanged breadboard (whole board visible, darker background), or open a demo board.</p>
        <p className="muted">The detector was trained only on rendered images. Expect errors on real photographs and check every result.</p>
      </div></main> : <main>
        <div>
          <PhotoOverlay project={project} />
          <section className="card">
            <h2>Detected parts</h2>
            <table><thead><tr><th>Part</th><th>Holes</th><th>Value</th></tr></thead><tbody>
              {project.circuit.components.map((c) => <tr key={c.id}><td>{c.id}</td><td>{c.pins.join(" – ")}</td>
                <td>{c.kind === "resistor" || c.kind === "capacitor" ? formatValue(c.kind, c.value) : c.attrs.color ?? "–"}</td></tr>)}
            </tbody></table>
            {project.issues.map((i, k) => <p key={k} className={`issue ${i.severity}`}>{i.message}</p>)}
            <div className="row">Export:{["spice", "kicad", "json"].map((f) => <a key={f} className="button" href={`/api/projects/${project.id}/export/${f}`}>{f}</a>)}</div>
          </section>
        </div>
        <section className="card">
          <nav>{["Verify", "Schematic", "Simulate"].map((t) => <button key={t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t}</button>)}</nav>
          {tab === "Verify" && <Verify project={project} spec={spec} update={update} fail={fail} />}
          {tab === "Schematic" && <Editor project={project} spec={spec} update={update} fail={fail} />}
          {tab === "Simulate" && <Simulate key={project.id + JSON.stringify(project.circuit)} project={project} fail={fail} />}
        </section>
      </main>}
    </>
  );
}
