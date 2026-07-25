import { FormEvent, useEffect, useState } from "react";
import { api, json } from "./api";
import { Icon } from "./ui";

export interface User { id: string; email: string; name: string }
const post = <T,>(path: string, body: unknown) => {
  const init = json("POST", body);
  return api<T>(`/auth/${path}`, { ...init, headers: { ...init.headers, "X-CircuitSight": "1" } });
};
export const signOut = () => post("logout", {});

export default function Auth({ done }: { done: (user: User) => void }) {
  const [creating, setCreating] = useState(false);
  const [signups, setSignups] = useState("open");
  const [form, setForm] = useState({ name: "", email: "", password: "", invite: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<{ signups: string }>("/auth/config").then((c) => setSignups(c.signups)).catch(() => {}); }, []);
  const field = (k: keyof typeof form) => ({ value: form[k], onChange: (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value }) });
  const submit = (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    post<User>(creating ? "signup" : "login", form).then(done).catch((x) => setError(x.message)).finally(() => setBusy(false));
  };
  return (
    <div className="auth">
      <div className="auth-mat">
        <h1><Icon name="logo" size={24} />Circuit<span>Sight</span></h1>
        <p>Design, check and record your electronics builds.</p>
        <ul>
          <li><Icon name="draft" size={18} />Start from an objective or a photo</li>
          <li><Icon name="gauge" size={18} />See currents and wiring faults before you power up</li>
          <li><Icon name="archive" size={18} />Keep a searchable archive of what you have made</li>
        </ul>
      </div>
      <form className="card auth-card" onSubmit={submit}>
        <h2>{creating ? "Create your account" : "Sign in"}</h2>
        {creating && <label className="field"><span>Name</span><input autoComplete="name" {...field("name")} /></label>}
        <label className="field"><span>Email</span><input type="email" required autoComplete="email" {...field("email")} /></label>
        <label className="field"><span>Password</span><input type="password" required minLength={creating ? 10 : 1}
          autoComplete={creating ? "new-password" : "current-password"} {...field("password")} />
          {creating && <small className="muted">At least 10 characters.</small>}</label>
        {creating && signups === "invite" && <label className="field"><span>Invite code</span><input required {...field("invite")} /></label>}
        {error && <p className="issue error" role="alert">{error}</p>}
        <button className="primary" type="submit" disabled={busy}>{creating ? "Create account" : "Sign in"}</button>
        {signups !== "closed" && <button type="button" className="ghost" onClick={() => { setCreating(!creating); setError(""); }}>
          {creating ? "I already have an account" : "Create an account"}</button>}
      </form>
    </div>
  );
}
