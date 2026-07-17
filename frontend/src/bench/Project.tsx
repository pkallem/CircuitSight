import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Confirm, Icon, Menu, Question, Select } from "../ui";
import { Bench, Brief, End, send, Shelf, upload } from "./types";
import { day } from "./Archive";
import Canvas from "./Canvas";
import { layout, Library, setLibrary } from "./parts";
import PartPicker from "./PartPicker";
import Workshop, { Preview } from "./Workshop";

const TABS: [string, string][] = [["Diagram", "board"], ["Build", "wrench"], ["Numbers", "gauge"], ["Parts", "list"], ["Connections", "link"], ["Photo", "image"]];
const EXPORTS = [["sheet", "Build sheet", "Parts and wiring as Markdown"], ["kicad", "KiCad netlist", "For PCB tools"], ["svg", "Diagram", "Vector image"]];
const STATUS: Record<string, string> = { agreed: "read twice", proposed: "to build" };
const query = (p: Preview) => Object.entries(p).filter(([k, v]) => k !== "title" && v !== undefined).map(([k, v]) => `${k}=${v}`).join("&");

export default function Project({ id, fail }: { id: string; fail: (e: unknown) => void }) {
  const [bench, setBench] = useState<Bench | null>(null);
  const [agents, setAgents] = useState<Record<string, string>>({});
  const [brief, setBrief] = useState<Brief | null>(null);
  const [tab, setTab] = useState("Diagram");
  const [power, setPower] = useState(false);
  const [ghost, setGhost] = useState<{ design: Bench["design"]; changed: [string, string][] } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);  // the long job: an agent or a photo reading
  const [saving, setSaving] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [stamp, setStamp] = useState(0);
  const [skip, setSkip] = useState(0);
  const [wire, setWire] = useState({ aPart: "", aPin: "", bPart: "", bPin: "" });
  const [question, setQuestion] = useState<Question | null>(null);
  const [details, setDetails] = useState(false);
  const [library, setLib] = useState<Library | null>(null);

  const show = useCallback((b: Bench) => { setBench(b); setStamp((s) => s + 1); setPreview(null); }, []);
  useEffect(() => {
    setGhost(null);
    if (preview) api<{ design: Bench["design"]; changed: [string, string][] }>(`/bench/${id}/preview?${query(preview)}`).then(setGhost).catch(fail);
  }, [preview, id, fail]);
  useEffect(() => {
    api<Shelf>("/bench").then((s) => setAgents(s.agents)).catch(fail);
    api<Library>("/bench/library").then((l) => { setLibrary(l); setLib(l); }).catch(fail);
    api<Bench>(`/bench/${id}`).then((b) => { show(b); setBrief(b.project); if (!b.design.parts.length && b.photos.length) setTab("Photo"); }).catch(fail);
  }, [id, show, fail]);
  if (!bench || !brief || !library) return <p className="pad muted">Fetching from the shelf…</p>;

  const base = `/${id}`;
  const run = (kind: string, work: Promise<Bench>) => {
    const long = kind === "photo" || kind === "store";
    (long ? () => setBusy(kind) : () => setSaving(true))();
    work.then(show).catch(fail).finally(() => long ? setBusy(null) : setSaving(false));
  };
  const save = () => send<Bench>(base, "PATCH", brief).then(setBench).catch(fail);
  const consult = (kind: string, question = "") => {
    setBusy(kind);
    send<Bench>(base, "PATCH", brief).then(() => send<Bench>(`${base}/agents/${kind}`, "POST", { question }))
      .then(show).catch(fail).finally(() => setBusy(null));
  };
  const apply = (p: Preview, risky: boolean) => {
    const { title, ...body } = p;
    const go = () => run("apply", send<Bench>(`${base}/apply`, "POST", body));
    if (!risky) return go();
    setQuestion({ title: "This change introduces a problem", action: "Apply anyway", run: go,
      body: `The checks say “${title}” would cause a new issue. The listing on the proposal shows what.` });
  };
  const field = (k: keyof Brief) => ({ value: brief[k] ?? "", onChange: (e: { target: { value: string } }) => setBrief({ ...brief, [k]: e.target.value }), onBlur: save });
  const d = bench.design;
  const pinsOf = (pid: string) => {
    const part = d.parts.find((x) => x.id === pid);
    const used = d.wires.flatMap((w) => [w.a, w.b]).filter((e) => e.part === pid).map((e) => e.pin);
    return part ? [...new Set(layout(part, used, 1).pins.map((x) => x.name))].map((n) => ({ value: n, label: n })) : [];
  };
  const archived = !!bench.project.archived;
  const file = (to: boolean) => send<Bench>(base, "PATCH", brief).then(() => send<Bench>(`${base}/archive`, "POST", { archived: to })).then(show).catch(fail);
  const reuse = () => send<Bench>(`${base}/duplicate`, "POST").then((b) => { location.hash = `/p/${b.project.id}`; }).catch(fail);
  const readStored = () => {
    const go = () => run("photo", send<Bench>(`${base}/read`, "POST"));
    setQuestion({ title: "Draw from these photos?", action: "Analyze photos", run: go,
      body: `The first ${Math.min(3, bench.photos.length)} photo(s) will be analyzed by CircuitSight to draw the wiring. ${d.parts.length ? "The new drawing replaces the current design; the old one stays in history." : ""}` });
  };
  const remove = () => setQuestion({ title: "Delete this project?", action: "Delete project",
    body: `“${bench.project.name}” and all its history, photos and notes will be removed. This cannot be undone.`,
    run: () => { send(base, "DELETE").then(() => { location.hash = "/"; }).catch(fail); } });
  const label = (e: End) => `${e.part}.${e.pin}`;
  const step = bench.steps.length ? bench.steps[skip % bench.steps.length] : null;
  const check = (wire: number, connected: boolean) => run("check", send<Bench>(`${base}/check`, "POST", { wire, connected }));
  const canvasTab = tab === "Diagram" || tab === "Build";
  const errors = bench.findings.filter((f) => f.severity === "error").length;
  const total = d.wires.filter((w) => w.status !== "rejected" && !w.alternative).length;
  const done = total - bench.steps.length;

  return (
    <>
      <div className="brief card">
        <label className="field"><span>Project</span><input className="title" {...field("name")} /></label>
        <label className="field grow"><span>Objective</span><input placeholder="What should this do?" {...field("objective")} /></label>
        <div className="field board-field"><span>Board</span><Select label="Board" placeholder="Arduino Uno R3" value={brief.board ?? ""}
          onChange={(board) => { const next = { ...brief, board }; setBrief(next); send<Bench>(base, "PATCH", next).then(setBench).catch(fail); }}
          options={Object.entries(library.boards).map(([v, b]) => ({ value: v, label: b.name, hint: `${b.logic} V logic` }))} /></div>
        <button className={`ghost${details ? " open" : ""}`} aria-expanded={details} onClick={() => setDetails(!details)}>
          <Icon name="sliders" />Details<Icon name="chevron" size={14} /></button>
        {archived ? <><button onClick={() => file(false)}><Icon name="wrench" />Reopen</button>
          <button onClick={reuse} title="Start a new build from this one"><Icon name="copy" />Reuse</button></>
          : <button onClick={() => file(true)} title="File this finished build in the archive"><Icon name="archive" />Archive</button>}
        {details && <div className="fields">
          <label className="field"><span>Constraints</span><textarea rows={3} placeholder="Budget, size, power, deadline" {...field("constraints")} /></label>
          <label className="field"><span>Parts you have</span><textarea rows={3} placeholder="Boards, sensors, resistors…" {...field("inventory")} /></label>
          <label className="field"><span>Experience</span><input placeholder="e.g. beginner" {...field("level")} /></label>
        </div>}
      </div>
      {archived && <div className="brief card record-strip">
        <label className="field"><span>Date built</span><input type="date" {...field("built")} /></label>
        <label className="field"><span>Tags</span><input placeholder="comma separated" {...field("tags")} /></label>
        <label className="field grow"><span>Notes</span><textarea rows={2} placeholder="What worked, what did not, where it lives now" {...field("notes")} /></label>
        <span className="small muted stamp"><Icon name="archive" size={13} />Archived {day(new Date(bench.project.archived! * 1000).toISOString().slice(0, 10))}</span>
      </div>}
      <div className="bench">
        <div>
          <section className="card">
            {preview && <div className="preview-bar">Preview: {preview.title}
              <button className="push primary sm" onClick={() => apply(preview, false)}><Icon name="check" />Apply</button><button className="sm" onClick={() => setPreview(null)}><Icon name="close" />Close</button></div>}
            <div className="toolbar">
              <div className="tabs" role="tablist">{TABS.map(([t, icon]) =>
                <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>
                  <Icon name={icon} />{t}{t === "Build" && bench.steps.length > 0 && <i>{bench.steps.length}</i>}</button>)}</div>
              <span className="push"><Menu label="Export" icon="download" items={EXPORTS.map(([f, label, hint]) => ({ label, hint, href: `/api/bench/${id}/export/${f}` }))} /></span>
            </div>
            {tab === "Build" && (step ? <div className="stepcard">
              <div className="progress"><span style={{ width: `${total ? (100 * done) / total : 0}%` }} /></div>
              <p className="label-tape">{done} of {total} done · unplug power while wiring</p>
              <p className="step">{step.text}</p>
              <div className="row">
                <button className="primary" disabled={saving} onClick={() => check(step.wire, true)}><Icon name="check" />Mark connected</button>
                <button onClick={() => setSkip(skip + 1)}>Skip for now<Icon name="right" /></button>
              </div>
            </div> : <p className="muted">{total ? "Every connection is ticked off. Nice work." : "Nothing to build yet."}</p>)}
            {canvasTab && <div className="stage">
              <Canvas design={ghost?.design ?? d} storageKey={`cs.layout.${id}`} analysis={ghost ? undefined : bench.analysis} power={power && !ghost}
                fresh={ghost?.changed} focus={tab === "Build" && !ghost ? step?.wire ?? null : null}
                onConnect={ghost ? undefined : (a, b) => run("check", send<Bench>(`${base}/wires`, "POST", { a, b }))}
                onCheck={ghost ? undefined : check}
                onValue={(part, value) => run("check", send<Bench>(`${base}/parts/${part}`, "PATCH", { value }))}
                onRemove={ghost ? undefined : (part) => run("check", send<Bench>(`${base}/parts/${part}`, "DELETE"))} />
              {!ghost && <div className="mat-actions"><PartPicker add={(type) => run("check", send<Bench>(`${base}/parts`, "POST", { type }))} />
              {d.parts.length > 0 && <button className={`power${power ? " live" : ""}`} onClick={() => setPower(!power)}
                title="Show simulated current. This is a calculation, not a measurement."><Icon name="power" />{power ? "Power on" : "Power"}</button>}</div>}
              <div className={`health ${errors ? "bad" : bench.findings.length ? "warn" : "ok"}`}>
                {errors ? `${errors} problem${errors > 1 ? "s" : ""}` : bench.findings.length ? `${bench.findings.length} to look at` : d.parts.length ? "No rule violations" : "Empty"}</div>
            </div>}
            {canvasTab && d.parts.length > 0 && <p className="muted small">Click two pins to connect them. Click a wire to confirm or remove it.</p>}
            {tab === "Numbers" && <>
              {bench.analysis.rows.length ? <table><thead><tr><th>When</th><th>Through</th><th>Current</th><th>Heat</th></tr></thead><tbody>
                {bench.analysis.rows.map((r, i) => <tr key={i}><td>{r.when}</td><td>{r.part}</td><td>{r.mA} mA</td><td>{r.mW == null ? "" : `${r.mW} mW`}</td></tr>)}</tbody></table>
                : <p className="muted">No current paths to compute yet.</p>}
              <p className="muted small">{bench.analysis.note}</p></>}
            {tab === "Photo" && <div className="photos">
              <div className="row">
                <label className="button primary"><Icon name="plus" />{busy === "store" ? "Saving…" : "Add photos"}
                  <input type="file" accept="image/*" multiple hidden disabled={!!busy} onChange={(e) => { if (e.target.files?.length) run("store", upload<Bench>(`${base}/photos?read=false`, e.target.files)); e.target.value = ""; }} /></label>
                <button disabled={!!busy || !bench.photos.length} onClick={readStored}><Icon name="camera" />Draw diagram from photos</button>
              </div>
              <p className="muted small">Drawing a diagram analyzes the first three photos.</p>
              {busy === "photo" && <p className="muted"><span className="working" />Reading the photos. About a minute.</p>}
              {bench.photos.length > 0 && <div className="gallery">{bench.photos.map((n) => <figure key={n}><img src={`/api/bench/${id}/photos/${n}?v=${stamp}`} alt={`build photo ${n + 1}`} />
                <button className="icon-button" aria-label="Remove photo" title="Remove photo" onClick={() => setQuestion({ title: "Remove this photo?", action: "Remove", body: "The photo file is deleted. The wiring drawing is not changed.",
                  run: () => run("check", send<Bench>(`${base}/photos/${n}`, "DELETE")) })}><Icon name="trash" size={14} /></button></figure>)}</div>}
              {d.summary && <p>{d.summary}</p>}
              {!!d.could_not_see?.length && <><h3>Could not see</h3><ul>{d.could_not_see.map((s) => <li key={s}>{s}</li>)}</ul></>}
              {!!d.photo_advice?.length && <><h3>Photos that would help</h3><ul>{d.photo_advice.map((s) => <li key={s}>{s}</li>)}</ul></>}
            </div>}
            {tab === "Parts" && <table><thead><tr><th>Qty</th><th>Part</th><th>Value</th><th>Marks</th></tr></thead><tbody>
              {bench.bom.map((r) => <tr key={r.refs.join()}><td>{r.qty}</td><td>{r.part}</td><td>{r.value}</td><td className="muted">{r.refs.join(", ")}</td></tr>)}</tbody></table>}
            {tab === "Connections" && <>
              <table><thead><tr><th>Between</th><th>Status</th><th className="right">On the board</th></tr></thead><tbody>
                {d.wires.map((w, i) => <tr key={i} title={w.evidence}>
                  <td className="mono">{label(w.a)} <span className="muted">to</span> {label(w.b)}{w.alternative && w.status === "disputed" && <span className="muted"> (alternative, not drawn)</span>}</td>
                  <td><span className={`pill ${w.status}`}>{STATUS[w.status] ?? w.status}</span></td>
                  <td className="right"><button className="icon-button yes" aria-label="It is there" title="It is there" onClick={() => check(i, true)}><Icon name="check" /></button>
                    <button className="icon-button no" aria-label="It is not there" title="It is not there" onClick={() => check(i, false)}><Icon name="close" /></button></td></tr>)}
              </tbody></table>
              <h3>Add a connection you found</h3>
              <div className="connect">
                {(["a", "b"] as const).map((e, k) => <div key={e} className="row">
                  {k === 1 && <span className="muted">to</span>}
                  <Select label="Part" placeholder="Part" value={wire[`${e}Part`]} onChange={(v) => setWire({ ...wire, [`${e}Part`]: v, [`${e}Pin`]: "" })}
                    options={d.parts.map((p) => ({ value: p.id, label: `${p.id}  ${p.name ?? p.type}` }))} />
                  <div className="narrow"><Select label="Pin" placeholder="Pin" disabled={!wire[`${e}Part`]} value={wire[`${e}Pin`]}
                    onChange={(v) => setWire({ ...wire, [`${e}Pin`]: v })} options={pinsOf(wire[`${e}Part`])} /></div></div>)}
                <button className="primary" disabled={!wire.aPart || !wire.aPin || !wire.bPart || !wire.bPin} onClick={() => run("check", send<Bench>(`${base}/wires`, "POST",
                  { a: { part: wire.aPart, pin: wire.aPin }, b: { part: wire.bPart, pin: wire.bPin } }))}><Icon name="plus" />Add</button>
              </div></>}
            {bench.findings.map((f, i) => <p key={i} className={`issue ${f.severity}`}>{f.message}</p>)}
            {!!bench.questions.length && <><h3>Verify with a meter, power off</h3>
              <ul>{bench.questions.slice(0, 3).map((q) => <li key={q.wire}>{q.question}{" "}
                <button className="sm" onClick={() => check(q.wire, true)}><Icon name="check" />Yes</button>{" "}
                <button className="sm" onClick={() => check(q.wire, false)}><Icon name="close" />No</button></li>)}</ul></>}
          </section>
          <section className="card">
            <div className="card-head"><h2><Icon name="clock" />History</h2>
              <button className="ghost danger sm push" onClick={remove}><Icon name="trash" />Delete project</button></div>
            <ul className="timeline">{bench.history.map((h) => <li key={h.n}>
              <span>r{h.n}</span><span>{h.note}</span>
              {h.n === bench.head ? <em className="push pill confirmed">current</em>
                : <button className="push ghost sm" onClick={() => run("restore", send<Bench>(`${base}/restore/${h.n}`, "POST"))}><Icon name="reset" />Restore</button>}
            </li>)}</ul>
          </section>
        </div>
        <Workshop agents={agents} advice={bench.advice} busy={busy && agents[busy] ? busy : null} head={bench.head}
          consult={consult} preview={(p) => { setPreview(p); setTab("Diagram"); }} apply={apply} />
        <Confirm question={question} close={() => setQuestion(null)} />
      </div>
    </>
  );
}
