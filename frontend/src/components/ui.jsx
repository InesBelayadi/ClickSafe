import { animate, motion, useReducedMotion } from "motion/react";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { PLANS, SAMPLES } from "../samples.js";

export const LEVELS = { high: "Phishing", medium: "Be careful", low: "Looks safe" };
export const day = (iso) =>
  iso ? new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
export const time = (iso) => (iso ? new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "never");

const ToastContext = createContext(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }) {
  const [toast, setToast] = useState(null);
  const timer = useRef();
  const show = useCallback((message, isError = false) => {
    clearTimeout(timer.current);
    setToast({ message, isError });
    timer.current = setTimeout(() => setToast(null), 5000);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div role="status" className={`toast ${toast ? "show" : ""} ${toast?.isError ? "error" : ""}`}>{toast?.message}</div>
    </ToastContext.Provider>
  );
}

export const Notice = ({ kind = "info", children }) => <p className={`notice ${kind}`} role={kind === "error" ? "alert" : undefined}>{children}</p>;

export const Logo = () => <span className="logo">ClickSafe</span>;

/** The glossy highlight behind the active tab. It slides between tabs that share a group. */
export const Gloss = ({ group }) => <motion.i className="gloss" layoutId={group} transition={{ type: "spring", stiffness: 420, damping: 36 }} aria-hidden="true" />;

const ICONS = {
  analyze: "M10 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12M14.5 14.5 20 20",
  inbox: "M4 13V6h16v7M4 13v5h16v-5h-5l-1.5 2.5h-3L9 13z",
  autoscan: "M12 4a8 8 0 1 0 8 8M12 8a4 4 0 1 0 4 4M12 12l7-7",
  history: "M4 18l5-5 4 3 7-10M15 6h5v5",
  profile: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8M5 20c1-4 4-5.5 7-5.5s6 1.5 7 5.5",
  plan: "M4 7h16v11H4zM4 11h16",
};
export const Icon = ({ name }) => <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[name]} /></svg>;

/** Counts up to a number. The final value is always what assistive technology reads. */
export function Count({ value }) {
  const still = useReducedMotion();
  const [shown, setShown] = useState(still ? value : 0);
  useEffect(() => {
    if (still) return setShown(value);
    const run = animate(0, value, { duration: 0.9, ease: "easeOut", onUpdate: (v) => setShown(Math.round(v)) });
    return () => run.stop();
  }, [value, still]);
  return shown;
}

export function Tags({ of }) {
  const list = [of.trusted && "Verified sender domain", of.is_promotional && "Promotional", of.quarantined && "Moved to spam"].filter(Boolean);
  return list.map((t) => <span className="tag" key={t}>{t}</span>);
}

/** The email form, shared by the public demo and the tool. */
export function EmailForm({ value, onChange, onSubmit, busy, replyTo, children }) {
  const field = (name) => ({ id: `f-${name}`, name, value: value[name], onChange: (e) => onChange({ ...value, [name]: e.target.value }), autoComplete: "off" });
  const words = value.body.trim() ? value.body.trim().split(/\s+/).length : 0;
  const send = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) e.currentTarget.form.requestSubmit(); };
  return (
    <form className="panel email-form" onSubmit={(e) => { e.preventDefault(); onSubmit(value); }}>
      <div className="chips" role="group" aria-label="Load an example">
        {SAMPLES.map(({ name, ...email }) => (
          <button type="button" className="chip" key={name} aria-pressed={value.body === email.body} onClick={() => onChange(email)}>{name}</button>
        ))}
      </div>
      <label htmlFor="f-sender">Sender</label><input {...field("sender")} maxLength={500} placeholder="Name <address@example.com>" />
      {replyTo && <><label htmlFor="f-reply_to">Reply-To, if different</label><input {...field("reply_to")} maxLength={500} /></>}
      <label htmlFor="f-subject">Subject</label><input {...field("subject")} maxLength={1000} />
      <label htmlFor="f-body">Email text</label><textarea {...field("body")} onKeyDown={send} aria-describedby="f-count" rows={9} maxLength={100000} required placeholder="Paste the full email, at least 15 words" />
      <p className="hint count" id="f-count">{words === 0 ? matchMedia("(hover: hover)").matches ? "Ctrl + Enter also starts the analysis." : "At least 15 words." : words < 15 ? `${words} of at least 15 words` : `${words} words`}</p>
      <div className="actions"><button className="btn" type="submit" disabled={busy}>{busy ? "Analyzing" : "Analyze"}</button>{children}</div>
    </form>
  );
}

/** Plan cards. `action(plan)` renders the button of each card. */
export function Plans({ action }) {
  return (
    <div className="plans">
      {PLANS.map((plan) => (
        <article className={`plan panel ${plan.id}`} key={plan.id}>
          <h3>{plan.name}</h3>
          <p className="price"><b>{plan.price}</b> {plan.per}</p>
          <ul>{plan.points.map((p) => <li key={p}>{p}</li>)}</ul>
          {action(plan)}
        </article>
      ))}
    </div>
  );
}
