/** The workshop's shared controls: line icons, dropdown, menu and confirm dialog. */
import { KeyboardEvent, ReactNode, useEffect, useId, useRef, useState } from "react";

const PATHS: Record<string, string> = {
  archive: "M3 5h18v4H3zM5 9v10h14V9M10 13h4",
  search: "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM20 20l-4.8-4.8",
  logo: "M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3M7 6h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zM10 10h4v4h-4z",
  draft: "M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4zM13.5 6.5l4 4",
  review: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4M8.5 11l2 2 3.5-4",
  simplify: "M6 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM6 15a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM8.6 7.6 20 18M8.6 16.4 20 6",
  tradeoffs: "M12 4v16M7 20h10M5 7h14M5 7l-3 7a3 3 0 0 0 6 0L5 7zM19 7l-3 7a3 3 0 0 0 6 0l-3-7z",
  plan: "M9 4h6v3H9zM9 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-3M8.5 12h7M8.5 16h5",
  send: "M4 12 20 4l-6 16-3-7-7-1z",
  check: "M5 12.5 10 17 19 7",
  close: "M6 6l12 12M18 6 6 18",
  chevron: "M6 9l6 6 6-6",
  right: "M9 6l6 6-6 6",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  fit: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
  reset: "M4 5v5h5M4.5 10a8 8 0 1 1-.2 4",
  power: "M12 3v9M7 6.5a8 8 0 1 0 10 0",
  download: "M12 4v11M7 11l5 5 5-5M5 20h14",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  alert: "M12 4 2.5 20h19L12 4zM12 10v4.5M12 17.2v.1",
  camera: "M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  board: "M3 6h18v12H3zM7 10h.01M11 10h.01M15 10h.01M7 14h.01M11 14h.01M15 14h.01",
  wrench: "M15 4a5 5 0 0 0-5 6.5L3.5 17a2.1 2.1 0 0 0 3 3l6.5-6.5A5 5 0 0 0 19.5 7L16 10.5 13.5 8 17 4.5A5 5 0 0 0 15 4z",
  list: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
  gauge: "M4 18a8 8 0 1 1 16 0M12 18l4-5",
  link: "M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-5.700-5.700l-1.500 1.500M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 5.700 5.700l1.500-1.500",
  image: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9h.01",
  sliders: "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4",
  clock: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4.5l3 2",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
};

export function Icon({ name, size = 16 }: { name: string; size?: number }) {
  return <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>;
}

/** Closes a popover on outside click or Escape. */
function usePopover() {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  return { open, setOpen, box };
}

export interface Option { value: string; label: string; hint?: string; icon?: string }

export function Select({ value, options, onChange, placeholder = "Choose…", label, disabled }: {
  value: string; options: Option[]; onChange: (value: string) => void; placeholder?: string; label: string; disabled?: boolean;
}) {
  const { open, setOpen, box } = usePopover();
  const [active, setActive] = useState(0);
  const list = useRef<HTMLUListElement>(null);
  const id = useId();
  const current = options.find((o) => o.value === value);
  const show = () => { setActive(Math.max(0, options.findIndex((o) => o.value === value))); setOpen(true); };
  const choose = (o?: Option) => { if (o) onChange(o.value); setOpen(false); };
  useEffect(() => { list.current?.children[active]?.scrollIntoView({ block: "nearest" }); }, [active, open]);
  const keys = (e: KeyboardEvent) => {
    if (!open) { if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); show(); } return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(0, Math.min(options.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(options[active]); }
    else if (e.key === "Escape") { e.preventDefault(); setOpen(false); }
    else if (e.key === "Tab") setOpen(false);
  };
  return (
    <div className="select" ref={box}>
      <button type="button" className="select-button" aria-haspopup="listbox" aria-expanded={open} aria-label={label} aria-controls={id}
        disabled={disabled} onClick={() => (open ? setOpen(false) : show())} onKeyDown={keys}>
        {current?.icon && <Icon name={current.icon} />}
        <span className={current ? "" : "placeholder"}>{current?.label ?? placeholder}</span>
        <Icon name="chevron" size={14} />
      </button>
      {open && <ul className="popover" role="listbox" id={id} ref={list}>
        {options.length === 0 && <li className="empty">Nothing to choose yet</li>}
        {options.map((o, i) => <li key={o.value} role="option" aria-selected={o.value === value} className={i === active ? "active" : ""}
          onPointerEnter={() => setActive(i)} onClick={() => choose(o)}>
          {o.icon && <Icon name={o.icon} />}
          <span><b>{o.label}</b>{o.hint && <small>{o.hint}</small>}</span>
          {o.value === value && <Icon name="check" size={14} />}
        </li>)}
      </ul>}
    </div>
  );
}

export function Menu({ label, icon, items }: { label: string; icon: string; items: { label: string; hint: string; href: string }[] }) {
  const { open, setOpen, box } = usePopover();
  return (
    <div className="select menu" ref={box} onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <button type="button" className="sm" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name={icon} />{label}<Icon name="chevron" size={14} /></button>
      {open && <ul className="popover right" role="menu">{items.map((i) => <li key={i.href} role="none">
        <a role="menuitem" href={i.href} onClick={() => setOpen(false)}><span><b>{i.label}</b><small>{i.hint}</small></span></a></li>)}</ul>}
    </div>
  );
}

export interface Question { title: string; body: ReactNode; action: string; run: () => void }

export function Confirm({ question, close }: { question: Question | null; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (question) dialog.current?.showModal(); else dialog.current?.close(); }, [question]);
  return (
    <dialog ref={dialog} className="confirm" onClose={close}>
      {question && <>
        <h2><Icon name="alert" size={18} />{question.title}</h2>
        <p>{question.body}</p>
        <div className="row end"><button autoFocus onClick={close}>Cancel</button>
          <button className="danger solid" onClick={() => { question.run(); close(); }}>{question.action}</button></div>
      </>}
    </dialog>
  );
}
