import { useEffect, useRef, useState } from "react";
import { Icon } from "../ui";
import { getLibrary } from "./parts";

const ORDER = ["board", "basic", "passive", "sensor", "input", "display", "actuator", "driver", "ic", "communication", "power"];
const LABEL: Record<string, string> = { board: "Boards", basic: "Basics", passive: "Passives", sensor: "Sensors", input: "Inputs", display: "Displays and lights",
  actuator: "Motors and sound", driver: "Drivers", ic: "Chips", communication: "Wireless and clocks", power: "Power" };

export default function PartPicker({ add }: { add: (type: string) => void }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  const library = getLibrary();
  const all = [...Object.entries(library.boards).map(([id, b]) => ({ id, name: b.name, category: "board" })),
    ...Object.entries(library.parts).map(([id, p]) => ({ id, name: p.name, category: p.category }))];
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const found = all.filter((p) => p.id !== "other" && words.every((w) => `${p.name} ${p.id} ${LABEL[p.category]}`.toLowerCase().includes(w)));
  return (
    <div className="picker" ref={box} onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <button className="matbutton" aria-expanded={open} onClick={() => { setOpen(!open); setSearch(""); }}><Icon name="plus" />Add part</button>
      {open && <div className="popover picker-panel">
        <label className="search"><Icon name="search" /><input autoFocus aria-label="Search parts" placeholder={`Search ${all.length - 1} boards and parts`} value={search} onChange={(e) => setSearch(e.target.value)} /></label>
        <div className="picker-list">
          {ORDER.filter((c) => found.some((p) => p.category === c)).map((c) => <div key={c}><h3>{LABEL[c]}</h3>
            {found.filter((p) => p.category === c).map((p) => <button key={p.id} className="ghost" onClick={() => { add(p.id); setOpen(false); }}>{p.name}</button>)}</div>)}
          {!found.length && <p className="muted">Nothing matches.</p>}
        </div>
      </div>}
    </div>
  );
}
