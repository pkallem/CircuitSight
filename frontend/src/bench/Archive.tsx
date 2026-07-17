import { DragEvent, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { Icon, Select } from "../ui";
import { Entry, send, Shelf, upload, Bench } from "./types";

export const tagsOf = (text: string) => [...new Set((text ?? "").split(",").map((t) => t.trim()).filter(Boolean))];
const when = (e: Entry) => e.built || new Date(e.created * 1000).toISOString().slice(0, 10);
export const day = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });

const SORTS: Record<string, (a: Entry, b: Entry) => number> = {
  built: (a, b) => when(b).localeCompare(when(a)),
  added: (a, b) => b.created - a.created,
  name: (a, b) => a.name.localeCompare(b.name),
};

function Record({ fail, done }: { fail: (e: unknown) => void; done: () => void }) {
  const [entry, setEntry] = useState({ name: "", objective: "", built: "", tags: "", notes: "" });
  const [files, setFiles] = useState<File[]>([]);
  const [draw, setDraw] = useState(false);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState("");
  const previews = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files]);
  useEffect(() => () => previews.forEach(URL.revokeObjectURL), [previews]);
  const field = (k: keyof typeof entry) => ({ value: entry[k], onChange: (e: { target: { value: string } }) => setEntry({ ...entry, [k]: e.target.value }) });
  const take = (list: FileList | null) => setFiles((f) => [...f, ...Array.from(list ?? []).filter((x) => x.type.startsWith("image/"))].slice(0, 12));
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files); };

  const save = async () => {
    let id = "";
    try {
      setBusy("Saving…");
      id = (await send<Bench>("", "POST", entry)).project.id;
      await send(`/${id}/archive`, "POST", { archived: true });
      if (files.length) await upload(`/${id}/photos?read=false`, files);
      if (draw && files.length) { setBusy("Reading the photos, about a minute…"); await send(`/${id}/read`, "POST"); }
    } catch (e) { fail(e); }
    finally { setBusy(""); if (id) done(); }  // once the record exists, never make a second one
  };

  return (
    <form className="card record" onSubmit={(e) => { e.preventDefault(); if (entry.name.trim()) save(); }}>
      <div className="record-grid">
        <label className="field"><span>Name</span><input autoFocus placeholder="e.g. Desk lamp dimmer" {...field("name")} /></label>
        <label className="field"><span>Date built</span><input type="date" {...field("built")} /></label>
        <label className="field"><span>Tags</span><input placeholder="sensor, arduino, school" {...field("tags")} /></label>
        <label className="field full"><span>What it does</span><input placeholder="One line" {...field("objective")} /></label>
        <label className="field full"><span>Notes</span><textarea rows={3} placeholder="What worked, what did not, where it lives now" {...field("notes")} /></label>
      </div>
      <label className={`dropzone${over ? " over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
        <Icon name="camera" size={22} /><span><b>Add photos</b><small>Drop them here or click to choose. Up to 12.</small></span>
        <input type="file" accept="image/*" multiple hidden onChange={(e) => { take(e.target.files); e.target.value = ""; }} />
      </label>
      {files.length > 0 && <div className="strip">{files.map((f, i) => <figure key={`${f.name}${i}`}><img src={previews[i]} alt={f.name} />
        <button type="button" className="icon-button" aria-label={`Remove ${f.name}`} onClick={() => setFiles(files.filter((_, k) => k !== i))}><Icon name="close" size={13} /></button></figure>)}</div>}
      <label className="checkline"><input type="checkbox" checked={draw} disabled={!files.length} onChange={(e) => setDraw(e.target.checked)} />
        <span>Also draw a wiring diagram from the first three photos <small>CircuitSight analyzes those photos. Leave off to only store them.</small></span></label>
      <div className="row">
        <button className="primary" type="submit" disabled={!entry.name.trim() || !!busy}><Icon name="archive" />Save to archive</button>
        {busy && <span className="muted small"><span className="working" />{busy}</span>}
      </div>
    </form>
  );
}

export default function Archive({ fail }: { fail: (e: unknown) => void }) {
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [adding, setAdding] = useState(false);
  const [search, setSearch] = useState("");
  const [tag, setTag] = useState("");
  const [sort, setSort] = useState("built");
  const load = () => api<Shelf>("/bench").then((s) => setEntries(s.projects.filter((p) => p.archived))).catch(fail);
  useEffect(() => { load(); }, []);

  const tags = [...new Set((entries ?? []).flatMap((e) => tagsOf(e.tags)))].sort();
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = (entries ?? []).filter((e) => {
    const hay = [e.name, e.objective, e.notes, e.tags, ...e.parts.flatMap((p) => [p.name, p.type.replace(/_/g, " ")])].join(" ").toLowerCase();
    return words.every((w) => hay.includes(w)) && (!tag || tagsOf(e.tags).includes(tag));
  }).sort(SORTS[sort]);

  return (
    <div className="page">
      <div className="page-head">
        <div><h2>Archive</h2></div>
        <button className={`push${adding ? "" : " primary"}`} onClick={() => setAdding(!adding)}><Icon name={adding ? "close" : "plus"} />{adding ? "Cancel" : "Add a past build"}</button>
      </div>
      {adding && <Record fail={fail} done={() => { setAdding(false); load(); }} />}
      {!!entries?.length && <div className="filters">
        <label className="search"><Icon name="search" /><input aria-label="Search the archive" placeholder="Search names, notes, tags or parts" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
        {tags.map((t) => <button key={t} className={`chipbutton${tag === t ? " on" : ""}`} aria-pressed={tag === t} onClick={() => setTag(tag === t ? "" : t)}>{t}</button>)}
        <div className="push sorter"><Select label="Sort by" value={sort} onChange={setSort}
          options={[{ value: "built", label: "Date built" }, { value: "added", label: "Recently added" }, { value: "name", label: "Name" }]} /></div>
      </div>}
      {entries && !entries.length && !adding && <div className="card blank"><Icon name="archive" size={30} />
        <b>Nothing archived yet</b><span className="muted">Add a past build, or archive a finished project.</span></div>}
      {!!entries?.length && !shown.length && <p className="muted">Nothing matches.</p>}
      <div className="tags">{shown.map((e) => (
        <button key={e.id} className="card entry" onClick={() => { location.hash = `/p/${e.id}`; }}>
          <div className="thumb">{e.photos.length ? <img className="cover" src={`/api/bench/${e.id}/photos/${e.photos[0]}?v=${e.updated}`} alt="" loading="lazy" />
            : e.parts.length ? <img src={`/api/bench/${e.id}/diagram.svg?v=${e.updated}`} alt="" loading="lazy" /> : <Icon name="image" size={28} />}</div>
          <b>{e.name}</b>
          {e.objective && <span className="muted clamp">{e.objective}</span>}
          {!!tagsOf(e.tags).length && <span className="row taglist">{tagsOf(e.tags).map((t) => <em key={t} className="pill">{t}</em>)}</span>}
          <span className="small muted meta"><Icon name="clock" size={13} />{day(when(e))}{e.parts.length > 0 && ` · ${e.parts.length} parts`}{e.photos.length > 0 && ` · ${e.photos.length} photo${e.photos.length > 1 ? "s" : ""}`}</span>
        </button>))}</div>
    </div>
  );
}
