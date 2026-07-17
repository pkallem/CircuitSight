import { PointerEvent as RPointerEvent, useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "../ui";
import { Body, getLibrary, isBoard, layout, ledColor } from "./parts";
import { Analysis, Design, End } from "./types";

type XY = { x: number; y: number };
const PALETTE = ["#ffc233", "#57b8ff", "#63d97c", "#c99bff", "#ff8fc4", "#4fdcd0", "#f2f2f2", "#ff9a4d"];
const title = (p: Design["parts"][number]) => {
  const name = (p.name || p.type).replace(/\s*\(.*$/, "");
  const short = name.length > 22 ? `${name.slice(0, 21)}…` : name;
  return `${p.id} · ${short}${p.value && /^\d/.test(p.value) && p.value.length < 12 ? ` · ${p.value}` : ""}`;
};
const key = (e: End) => `${e.part}\u0000${e.pin}`;
const live = (w: Design["wires"][number]) => w.status !== "rejected" && !(w.alternative && w.status !== "confirmed");

function netsOf(d: Design) {
  const parent = new Map<string, string>();
  const find = (x: string): string => { if (!parent.has(x)) parent.set(x, x); const p = parent.get(x)!; if (p === x) return x; const r = find(p); parent.set(x, r); return r; };
  d.wires.filter(live).forEach((w) => parent.set(find(key(w.a)), find(key(w.b))));
  const groups = new Map<string, string[]>();
  [...parent.keys()].forEach((k) => { const r = find(k); groups.set(r, [...(groups.get(r) ?? []), k]); });
  const color = new Map<string, string>(); let n = 0;
  groups.forEach((members) => {
    const pins = members.map((m) => m.split("\u0000")[1]);
    const c = pins.includes("GND") ? "#161616" : pins.some((p) => ["5V", "3V3", "VCC", "VIN"].includes(p)) ? "#ff5a3c" : PALETTE[n++ % PALETTE.length];
    members.forEach((m) => color.set(m, c));
  });
  return { find, color };
}

/** Controller in the middle; parts wired to its left-hand pins go left, the rest right. */
function autoPlace(d: Design): Record<string, XY> {
  const boards = d.parts.filter((p) => isBoard(p.type));
  const pos: Record<string, XY> = {};
  boards.forEach((b, i) => { pos[b.id] = { x: i * 640, y: 0 }; });
  const { find } = netsOf(d);
  const boardPins = new Map<string, string>();
  d.wires.filter(live).forEach((w) => [w.a, w.b].forEach((e) => { if (boards.some((b) => b.id === e.part)) boardPins.set(find(key(e)), e.pin); }));
  const columns: Record<string, number> = { left: 0, right: 0, far: 0 };
  d.parts.filter((p) => !isBoard(p.type)).forEach((p) => {
    const nets = d.wires.filter(live).flatMap((w) => [w.a, w.b]).filter((e) => e.part === p.id).map((e) => boardPins.get(find(key(e))));
    const signal = nets.find((n) => n && n !== "GND");
    const lefty = signal ? getLibrary().boards[boards[0]?.type]?.left.includes(signal) : nets.length === 0;
    const side = !boards.length ? "right" : signal ? (lefty ? "left" : "right") : columns.left <= columns.right ? "left" : "right";
    const { h } = layout(p, [], 1);
    pos[p.id] = { x: side === "left" ? -300 : 300, y: -170 + columns[side] + h / 2 };
    columns[side] += h + 46;
  });
  return pos;
}

export default function Canvas({ design, storageKey, analysis, power, focus, fresh, onConnect, onCheck, onValue, onRemove }: {
  design: Design; storageKey: string; analysis?: Analysis; power: boolean; focus?: number | null; fresh?: [string, string][];
  onConnect?: (a: End, b: End) => void; onCheck?: (wire: number, connected: boolean) => void;
  onValue?: (part: string, value: string) => void; onRemove?: (part: string) => void;
}) {
  const [moved, setMoved] = useState<Record<string, XY>>({});
  const [view, setView] = useState({ x: -520, y: -300, k: 1 });
  const [hover, setHover] = useState<string | null>(null);
  const [from, setFrom] = useState<End | null>(null);
  const [mouse, setMouse] = useState<XY>({ x: 0, y: 0 });
  const [picked, setPicked] = useState<number | null>(null);
  const [part, setPart] = useState<string | null>(null);
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ id: string | null; start: XY; origin: XY; moved: boolean } | null>(null);

  useEffect(() => { try { setMoved(JSON.parse(localStorage.getItem(storageKey) ?? "{}")); } catch { setMoved({}); } setPicked(null); setFrom(null); }, [storageKey]);
  useEffect(() => setPicked(null), [design.wires.map((w) => `${key(w.a)}${key(w.b)}${w.status}`).join()]);
  const auto = useMemo(() => autoPlace(design), [design]);
  const at = (id: string): XY => moved[id] ?? auto[id] ?? { x: 0, y: 0 };
  const { find, color } = netsOf(design);
  const boardX = design.parts.find((p) => isBoard(p.type));
  const shapes = new Map(design.parts.map((p) => {
    const used = design.wires.flatMap((w) => [w.a, w.b]).filter((e) => e.part === p.id).map((e) => e.pin);
    const facing: -1 | 1 = at(p.id).x < (boardX ? at(boardX.id).x : at(p.id).x + 1) ? 1 : -1;
    return [p.id, layout(p, [...new Set(used)], facing)];
  }));
  // Turn two-legged parts round when that stops their wires crossing over.
  const partnerX = (part: string, pin: string) => {
    const xs = design.wires.filter(live).flatMap((w) => w.a.part === part && w.a.pin === pin ? [w.b.part] : w.b.part === part && w.b.pin === pin ? [w.a.part] : []).map((id) => at(id).x);
    return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
  };
  design.parts.forEach((p) => {
    const s = shapes.get(p.id)!;
    if (s.pins.length !== 2 || isBoard(p.type) || s.pins[0].side === s.pins[1].side) return;
    const [a, b] = [partnerX(p.id, s.pins[0].name), partnerX(p.id, s.pins[1].name)];
    if (a !== null && b !== null && a > b) s.pins = [{ ...s.pins[0], x: s.pins[1].x, side: 1 }, { ...s.pins[1], x: s.pins[0].x, side: -1 }];
  });
  /** Where an end is. A board has several grounds: use the one facing the other end. */
  const pinAt = (e: End, toward?: End) => {
    const s = shapes.get(e.part);
    const same = s?.pins.filter((p) => p.name === e.pin) ?? [];
    const side = toward && at(toward.part).x > at(e.part).x ? 1 : -1;
    const pin = same.find((p) => p.side === side) ?? same[0] ?? s?.pins[0];
    return pin ? { x: at(e.part).x + pin.x, y: at(e.part).y + pin.y, side: pin.side } : null;
  };

  const fit = () => {
    const el = svg.current; if (!el || !design.parts.length) return;
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    design.parts.forEach((p) => { const s = shapes.get(p.id)!, c = at(p.id);
      const half = Math.max(s.w / 2, 100); x0 = Math.min(x0, c.x - half); x1 = Math.max(x1, c.x + half); y0 = Math.min(y0, c.y - s.h / 2); y1 = Math.max(y1, c.y + s.h / 2 + 24); });
    const { width, height } = el.getBoundingClientRect();
    const k = Math.min(1.4, (width - 80) / (x1 - x0), (height - 80) / (y1 - y0));
    setView({ k, x: (x0 + x1) / 2 - width / 2 / k, y: (y0 + y1) / 2 - height / 2 / k });
  };
  useEffect(() => { fit(); }, [design.parts.map((p) => p.id).join(), storageKey]);
  const fitNow = useRef(fit); fitNow.current = fit;
  useEffect(() => { const watch = new ResizeObserver(() => fitNow.current()); watch.observe(svg.current!); return () => watch.disconnect(); }, []);
  useEffect(() => {
    const el = svg.current; if (!el) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const box = el.getBoundingClientRect(), px = e.clientX - box.left, py = e.clientY - box.top;
      setView((v) => { const k = Math.max(0.3, Math.min(2.5, v.k * Math.exp(-e.deltaY * 0.0015))); return { k, x: v.x + px / v.k - px / k, y: v.y + py / v.k - py / k }; });
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, []);

  const world = (e: RPointerEvent) => { const b = svg.current!.getBoundingClientRect(); return { x: view.x + (e.clientX - b.left) / view.k, y: view.y + (e.clientY - b.top) / view.k }; };
  const down = (e: RPointerEvent, id: string | null) => {
    e.stopPropagation(); (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
    drag.current = { id, start: { x: e.clientX, y: e.clientY }, origin: id ? at(id) : { x: view.x, y: view.y }, moved: false };
  };
  const move = (e: RPointerEvent) => {
    if (from) setMouse(world(e));
    const d = drag.current; if (!d) return;
    const dx = (e.clientX - d.start.x) / view.k, dy = (e.clientY - d.start.y) / view.k;
    if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true;
    if (!d.moved) return;
    if (d.id) setMoved((m) => ({ ...m, [d.id!]: { x: d.origin.x + dx, y: d.origin.y + dy } }));
    else setView((v) => ({ ...v, x: d.origin.x - dx, y: d.origin.y - dy }));
  };
  const up = () => {
    const d = drag.current; drag.current = null;
    if (d?.id && !d.moved) { setPart(d.id); setPicked(null); }
    if (d?.id && d.moved) setMoved((m) => { localStorage.setItem(storageKey, JSON.stringify(m)); return m; });
    if (d && !d.moved && !d.id) { setFrom(null); setPicked(null); setPart(null); }
  };
  const tapPin = (end: End, e: RPointerEvent) => {
    e.stopPropagation(); if (!onConnect) return;
    if (from && key(from) !== key(end)) { onConnect(from, end); setFrom(null); }
    else { setFrom(from ? null : end); setMouse(world(e)); }
  };

  const current = new Map<string, number>();
  analysis?.rows.forEach((r) => current.set(r.part, Math.max(current.get(r.part) ?? 0, r.mA)));
  const flowing = new Set<string>();
  design.parts.forEach((p) => { if (current.has(p.id)) design.wires.filter(live).forEach((w) => { if (w.a.part === p.id || w.b.part === p.id) flowing.add(find(key(w.a))); }); });
  const freshSet = new Set((fresh ?? []).map(([part, pin]) => `${part}\u0000${pin}`));
  const hoverNet = hover ? find(hover) : null;
  const curve = (a: XY & { side: number }, b: XY & { side: number }) => {
    const bend = Math.max(36, Math.min(150, Math.hypot(b.x - a.x, b.y - a.y) / 2.4));
    return `M${a.x} ${a.y} C${a.x + a.side * bend} ${a.y} ${b.x + b.side * bend} ${b.y} ${b.x} ${b.y}`;
  };
  const wirePick = picked !== null ? design.wires[picked] : null;

  return (
    <div className="canvas">
      <svg ref={svg} onPointerDown={(e) => down(e, null)} onPointerMove={move} onPointerUp={up}>
        <defs><pattern id="mat" width={24} height={24} patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="#ffffff12" /></pattern></defs>
        <g transform={`scale(${view.k}) translate(${-view.x} ${-view.y})`}>
          <rect x={-4000} y={-4000} width={8000} height={8000} fill="url(#mat)" />
          {design.parts.map((p) => { const s = shapes.get(p.id)!, c = at(p.id);
            return <g key={p.id} transform={`translate(${c.x} ${c.y})`} className="node" onPointerDown={(e) => down(e, p.id)} onPointerMove={move} onPointerUp={up}>
              <rect x={-s.w / 2 + 3} y={-s.h / 2 + 6} width={s.w} height={s.h} rx={12} fill="#00000030" />
              <title>{p.name}{p.value ? ` (${p.value})` : ""}</title><Body part={p} w={s.w} h={s.h} glow={power && p.type === "led" ? Math.min(1, (current.get(p.id) ?? 0) / 12) : 0} />
            </g>; })}
          {design.wires.map((w, i) => {
            const a = pinAt(w.a, w.b), b = pinAt(w.b, w.a); if (!a || !b || !live(w)) return null;
            const net = find(key(w.a)), c = color.get(key(w.a)) ?? "#ddd", sure = w.status === "confirmed" || w.status === "agreed";
            const dim = (focus != null && focus !== i) || (hoverNet && hoverNet !== net);
            const lit = focus === i || picked === i || freshSet.has(key(w.a)) || freshSet.has(key(w.b));
            return <g key={i} opacity={dim ? 0.18 : 1} className="wire" onPointerEnter={() => setHover(key(w.a))} onPointerLeave={() => setHover(null)}
              onPointerDown={(e) => { e.stopPropagation(); setPicked(i); setPart(null); setMouse(world(e)); }}>
              <path d={curve(a, b)} stroke="transparent" strokeWidth={16} fill="none" />
              {lit && <path d={curve(a, b)} stroke="#ffe066" strokeWidth={13} fill="none" opacity={0.55} className="pulse" />}
              <path d={curve(a, b)} stroke="#0006" strokeWidth={7} fill="none" strokeLinecap="round" />
              <path d={curve(a, b)} stroke={c} strokeWidth={4.5} fill="none" strokeLinecap="round" strokeDasharray={sure ? undefined : "11 7"} />
              {power && flowing.has(net) && <path d={curve(a, b)} stroke="#fff" strokeWidth={2} fill="none" strokeDasharray="3 17" className="flow" />}
            </g>; })}
          {design.parts.map((p) => { const s = shapes.get(p.id)!, c = at(p.id);
            return <g key={p.id}>{s.pins.map((pin) => {
              const end = { part: p.id, pin: pin.name }, used = color.has(key(end));
              return <g key={pin.name} transform={`translate(${c.x + pin.x} ${c.y + pin.y})`} className={`pin${from && key(from) === key(end) ? " armed" : ""}`}
                onPointerDown={(e) => tapPin(end, e)} onPointerEnter={() => setHover(key(end))} onPointerLeave={() => setHover(null)}>
                <circle r={9} fill="transparent" /><circle r={used ? 4.5 : 3.5} className="dot" fill={used ? "#f4f0e4" : "#0b0b0b"} stroke="#d8c47a" strokeWidth={1.5} />
                <text x={-pin.side * 9} y={4} textAnchor={pin.side === 1 ? "end" : "start"} opacity={used || isBoard(p.type) || !/^(resistor|led)$/.test(p.type) ? 1 : 0.6}>{pin.name}</text>
              </g>; })}</g>; })}
          {design.parts.map((p) => { const s = shapes.get(p.id)!, c = at(p.id);  // names sit above the wires
            return <text key={p.id} x={c.x} y={c.y + (isBoard(p.type) ? s.h / 2 - 14 : s.h / 2 + 15)} textAnchor="middle" className="partname">{title(p)}</text>; })}
          {from && pinAt(from) && <path d={`M${pinAt(from)!.x} ${pinAt(from)!.y} L${mouse.x} ${mouse.y}`} stroke="#ffe066" strokeWidth={3} strokeDasharray="6 5" fill="none" pointerEvents="none" />}
        </g>
      </svg>
      <div className="canvas-tools">
        <button aria-label="Zoom in" title="Zoom in" onClick={() => setView((v) => ({ ...v, k: Math.min(2.5, v.k * 1.2) }))}><Icon name="plus" /></button>
        <button aria-label="Zoom out" title="Zoom out" onClick={() => setView((v) => ({ ...v, k: Math.max(0.3, v.k / 1.2) }))}><Icon name="minus" /></button>
        <button aria-label="Fit to view" title="Fit to view" onClick={fit}><Icon name="fit" /></button>
        <button aria-label="Reset layout" title="Reset layout" onClick={() => { localStorage.removeItem(storageKey); setMoved({}); setTimeout(fit, 0); }}><Icon name="reset" /></button></div>
      {from && <div className="canvas-hint">Now click the pin to connect to <b>{from.part}.{from.pin}</b></div>}
      {wirePick && <div className="wire-card">
        <b className="mono">{wirePick.a.part}.{wirePick.a.pin} to {wirePick.b.part}.{wirePick.b.pin}</b>
        <span className="muted">{({ agreed: "read twice in the photo", proposed: "to build", confirmed: "confirmed by you" } as Record<string, string>)[wirePick.status] ?? wirePick.status}</span>
        {onCheck && <div className="row"><button className="primary sm" onClick={() => { onCheck(picked!, true); setPicked(null); }}><Icon name="check" />It is there</button>
          <button className="sm danger" onClick={() => { onCheck(picked!, false); setPicked(null); }}><Icon name="trash" />Remove</button></div>}
      </div>}
      {part && onRemove && design.parts.some((p) => p.id === part) && (() => { const p = design.parts.find((x) => x.id === part)!;
        return <div className="wire-card" key={part}>
          <b>{p.id} · {p.name}</b>
          {!isBoard(p.type) && <label className="field"><span>Value</span><input defaultValue={p.value ?? ""} placeholder="e.g. 220 ohm, red, 10 uF"
            onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} onBlur={(e) => e.target.value !== (p.value ?? "") && onValue?.(p.id, e.target.value)} /></label>}
          <button className="sm danger" onClick={() => { onRemove(p.id); setPart(null); }}><Icon name="trash" />Remove part</button>
        </div>; })()}
      {!design.parts.length && <div className="canvas-empty"><span>No parts yet. Run <b>Draft</b> or add a photo.</span></div>}
    </div>
  );
}
export { ledColor };
