import { useEffect, useState } from "react";
import { Icon, Select } from "../ui";
import { Advice, Verdict } from "./types";

export interface Preview { advice: string; proposal?: number; decision?: number; option?: number; title: string }
const HINTS: Record<string, string> = { draft: "Design from your objective", review: "Safety and reliability", simplify: "Fewer parts and wires",
  tradeoffs: "Compare options", plan: "Steps, parts list, firmware" };

const Note = ({ ok, children }: { ok?: boolean; children: React.ReactNode }) =>
  <div className={`note ${ok ? "fix" : "break"}`}><Icon name={ok ? "check" : "alert"} size={14} /><span>{children}</span></div>;

function Effects({ verdict }: { verdict: Verdict }) {
  if (!verdict.applicable) return <p className="small break">Cannot be applied as written: {verdict.reason}</p>;
  return <>
    <ul>{verdict.steps.map((s, i) => <li key={i}>{s}</li>)}</ul>
    {verdict.fixes?.map((m) => <Note key={m} ok>Resolves: {m}</Note>)}
    {verdict.introduces?.map((f) => <Note key={f.message}>Would cause: {f.message}</Note>)}
  </>;
}

export default function Workshop({ agents, advice, busy, head, consult, preview, apply }: {
  agents: Record<string, string>; advice: Advice[]; busy: string | null; head: number;
  consult: (kind: string, question?: string) => void; preview: (p: Preview) => void; apply: (p: Preview, risky: boolean) => void;
}) {
  const [question, setQuestion] = useState("");
  const [shown, setShown] = useState<string | null>(null);
  useEffect(() => setShown(null), [advice[0]?.id]);
  const current = advice.find((a) => a.id === shown) ?? advice[0];
  const r = current?.result;
  const actions = (p: Preview, v: Verdict) => v.applicable && v.steps.length > 0 && <div className="row">
    <button className="sm" onClick={() => preview(p)}><Icon name="image" />Preview</button>
    <button className="primary sm" onClick={() => apply(p, !!v.introduces?.length)}><Icon name="check" />Apply</button></div>;
  const ask = () => { if (question.trim()) { consult("ask", question); setQuestion(""); } };
  return (
    <section className="card">
      <div className="card-head"><h2><Icon name="wrench" />Assistant</h2></div>
      <div className="rack">{Object.entries(agents).filter(([k]) => k !== "ask").map(([kind, label]) => (
        <button key={kind} disabled={!!busy} className={busy === kind ? "busy" : ""} onClick={() => consult(kind)}>
          <span className="tile"><Icon name={kind} size={18} /></span>
          <span><b>{label}</b><small>{HINTS[kind]}</small></span>
          {busy === kind ? <span className="working" /> : <Icon name="right" size={14} />}</button>))}</div>
      <div className="ask"><input aria-label="Ask about this build" placeholder="Ask about this build…" value={question} onChange={(e) => setQuestion(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ask()} />
        <button className="icon-button" aria-label="Ask" title="Ask" disabled={!!busy || !question.trim()} onClick={ask}><Icon name="send" /></button></div>
      {busy && <p className="muted small">{agents[busy]} is running. This can take a minute or two.</p>}
      {advice.length > 1 && <><h3>Previous answers</h3><Select label="Previous answers" value={current?.id ?? ""} onChange={setShown}
        options={advice.map((a) => ({ value: a.id, icon: a.kind === "ask" ? "send" : a.kind, label: `${agents[a.kind]} · revision ${a.revision}`, hint: a.result.headline }))} /></>}
      {current && r && <div key={current.id}>
        <h3>{agents[current.kind]}{current.revision !== head ? ` · written for rev ${current.revision}` : ""}</h3>
        {current.question && <p className="muted">“{current.question}”</p>}
        <p><b>{r.headline}</b></p>
        {!!r.corrected?.length && <div title={r.corrected.join("\n")}><Note ok>The first answer failed {r.corrected.length} automatic check{r.corrected.length > 1 ? "s" : ""}; this is the corrected one.</Note></div>}
        {r.answer && <p style={{ whiteSpace: "pre-wrap" }}>{r.answer}</p>}
        {r.cautions?.map((c) => <p key={c} className="issue">{c}</p>)}
        {r.proposals?.map((p, i) => <article key={i} className="proposal">
          <header><b>{p.title}</b><span className={`chip ${p.priority}`}>{p.priority}</span></header>
          <div>{p.why}</div>
          <div className="small"><span className="fix">Gain:</span> {p.gain} <span className="should">Cost:</span> {p.cost}</div>
          <Effects verdict={p.verdict} />{actions({ advice: current.id, proposal: i, title: p.title }, p.verdict)}
        </article>)}
        {r.decisions?.map((d, i) => <div key={i}>
          <h3>{d.decision}</h3><p>{d.recommendation}</p>
          {d.options.map((o, k) => <article key={k} className="proposal">
            <header><b>{o.name}</b><span className="muted small">{o.cost} · {o.effort}</span></header>
            {o.pros.map((x) => <div key={x} className="note fix"><Icon name="plus" size={13} /><span>{x}</span></div>)}
            {o.cons.map((x) => <div key={x} className="note break"><Icon name="minus" size={13} /><span>{x}</span></div>)}
            {o.verdict && <><Effects verdict={o.verdict} />{actions({ advice: current.id, decision: i, option: k, title: o.name }, o.verdict)}</>}
          </article>)}
        </div>)}
        {!!r.steps?.length && <ol>{r.steps.map((s, i) => <li key={i}><b>{s.title}.</b> {s.do}<div className="small muted">Check: {s.check}</div></li>)}</ol>}
        {!!r.shopping?.length && <><h3>To buy</h3><ul>{r.shopping.map((s) => <li key={s}>{s}</li>)}</ul></>}
        {r.code && <><div className="row"><h3>Starter firmware {r.code_language && `(${r.code_language})`}</h3>
          <button className="push ghost sm" onClick={() => navigator.clipboard.writeText(r.code!)}><Icon name="copy" />Copy</button></div>
          {r.firmware_problems && (r.firmware_problems.length
            ? r.firmware_problems.map((m) => <Note key={m}>{m}</Note>)
            : <Note ok>Pins in this code match the wiring it was written for (not compiled).</Note>)}<pre>{r.code}</pre></>}
        {!!r.questions?.length && <><h3>Open questions</h3><ul>{r.questions.map((q) => <li key={q}>{q}</li>)}</ul></>}
      </div>}
      {!current && !busy && <p className="muted">Proposed changes are only made when you apply them.</p>}
    </section>
  );
}
