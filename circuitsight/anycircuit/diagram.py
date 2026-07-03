"""Deterministic wiring diagram (SVG): the same design always draws the same picture."""
from __future__ import annotations

from .boards import BOARDS

from xml.sax.saxutils import escape

from .design import LIBRARY, nets

WEAK = ("disputed", "guessed", "single", "proposed")
THEMES = {
    # Drawn on a cutting mat: cream part cards, bright wires.
    "mat": {"bg": "#20443b", "grid": "#2c554a", "card": "#f4f7fb", "edge": "#10261f", "ink": "#141a22",
            "muted": "#a9c4b9", "gnd": "#0d0d0d", "power": "#ff6b4a", "new": "#ffd23f",
            "wires": ["#7cc4ff", "#ffb454", "#8be28b", "#d5a6ff", "#ff9ecb", "#63e0d6", "#e6e67a", "#f2f2f2"]},
    "paper": {"bg": "#ffffff", "grid": "#ffffff", "card": "#f8fafc", "edge": "#334155", "ink": "#111827",
              "muted": "#64748b", "gnd": "#111827", "power": "#dc2626", "new": "#d97706",
              "wires": ["#2563eb", "#d97706", "#059669", "#7c3aed", "#db2777", "#0891b2", "#65a30d", "#ea580c"]},
}


def svg(design: dict, theme: str = "mat", highlight: set | None = None) -> str:
    t_ = THEMES.get(theme, THEMES["mat"])
    highlight = highlight or set()
    parts = {p["id"]: p for p in design["parts"]}
    groups = nets(design)
    used: dict[str, list] = {}
    for g in groups:
        for pid, pin in g:
            used.setdefault(pid, []).append(pin)
    weak = {(w[e]["part"], w[e]["pin"]) for w in design["wires"] if w["status"] in WEAK for e in ("a", "b")}
    hubs = [p for p in parts if parts[p]["type"] in BOARDS] or \
           sorted(parts, key=lambda p: -len(used.get(p, [])))[:1]
    others = [p for p in parts if p not in hubs]

    def pins(pid):
        info = LIBRARY[parts[pid]["type"]]
        listed = [p for p in info["pins"] if p in used.get(pid, [])]
        listed += [p for p in info.get("power", ()) if p not in listed]
        listed += sorted(set(used.get(pid, [])) - set(listed))
        return listed or info["pins"][:2]

    lane_x0, lane_gap, box_w, row = 330, 22, 230, 22
    right_x = lane_x0 + max(len(groups), 1) * lane_gap + 70
    where: dict = {}
    boxes = []
    for ids, x, side in ((hubs, 40, 1), (others, right_x, -1)):
        # Pin rows of the two columns sit half a row apart, so their wires never run together.
        y = 22 if side == 1 else 33
        for pid in ids:
            names = pins(pid)
            h = 44 + row * len(names)
            boxes.append((pid, x, y, h, names, side))
            for i, pin in enumerate(names):
                where[pid, pin] = (x + box_w if side == 1 else x, y + 34 + row * i + 4, side)
            y += h + 22
    height = max([y + h for _, _, y, h, _, _ in boxes] + [120]) + 40
    width = right_x + box_w + 40
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           'font-family="ui-sans-serif,system-ui,sans-serif" font-size="12">',
           f'<defs><pattern id="g" width="22" height="22" patternUnits="userSpaceOnUse">'
           f'<path d="M22 0H0V22" fill="none" stroke="{t_["grid"]}"/></pattern></defs>'
           f'<rect width="{width}" height="{height}" fill="{t_["bg"]}"/><rect width="{width}" height="{height}" fill="url(#g)"/>']
    color_index = 0
    for n, group in enumerate(groups):
        labels = {pin for _, pin in group}
        if "GND" in labels:
            color = t_["gnd"]
        elif labels & {"5V", "3V3", "VCC", "VIN"}:
            color = t_["power"]
        else:
            color = t_["wires"][color_index % len(t_["wires"])]
            color_index += 1
        lane = lane_x0 + n * lane_gap
        ys = [where[t][1] for t in group]
        out.append(f'<line x1="{lane}" x2="{lane}" y1="{min(ys)}" y2="{max(ys)}" stroke="{color}" stroke-width="2"/>')
        for t in group:
            x, y, _ = where[t]
            dash = ' stroke-dasharray="6 4"' if t in weak else ""
            if t in highlight:
                out.append(f'<line x1="{x}" x2="{lane}" y1="{y}" y2="{y}" stroke="{t_["new"]}" stroke-width="8" opacity="0.55"/>')
            out.append(f'<line x1="{x}" x2="{lane}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="2"{dash}/>'
                       f'<circle cx="{lane}" cy="{y}" r="3.5" fill="{color}"/>')
    for pid, x, y, h, names, side in boxes:
        p = parts[pid]
        label = f"{pid}  {p.get('name') or p['type']}"
        value = str(p.get("value") or "")
        out.append(f'<rect x="{x}" y="{y}" width="{box_w}" height="{h}" rx="6" fill="{t_["card"]}" stroke="{t_["edge"]}"/>'
                   f'<text x="{x + 8}" y="{y + 18}" font-weight="600" fill="{t_["ink"]}">{escape(label[:30])}</text>'
                   + (f'<text x="{x + box_w - 8}" y="{y + h - 8}" text-anchor="end" fill="#3b5b8c" font-family="ui-monospace,monospace">'
                      f'{escape(value[:14])}</text>' if value else ""))
        for pin in names:
            px, py, _ = where[pid, pin]
            anchor, tx = ("end", px - 8) if side == 1 else ("start", px + 8)
            fill = t_["ink"] if pin in used.get(pid, []) else "#b91c1c"
            out.append(f'<text x="{tx}" y="{py + 4}" text-anchor="{anchor}" fill="{fill}">{escape(pin)}</text>'
                       f'<circle cx="{px}" cy="{py}" r="2.5" fill="{t_["edge"]}"/>')
    out.append(f'<text x="40" y="{height - 14}" fill="{t_["muted"]}">Dashed: not yet built, agreed or confirmed. '
               'Red pin name: needs a connection.</text></svg>')
    return "".join(out)
