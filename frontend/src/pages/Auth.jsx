import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { Logo, Notice } from "../components/ui.jsx";
import { endGuest, firebase, restoredUser, startGuest } from "../session.js";

const MISMATCH = "That email and password do not match.";
const MESSAGES = {
  "auth/invalid-credential": MISMATCH, "auth/wrong-password": MISMATCH, "auth/user-not-found": MISMATCH,
  "auth/invalid-email": "Enter a valid email address.",
  "auth/email-already-in-use": "This email already has an account. Log in instead.",
  "auth/weak-password": "Choose a stronger password.",
  "auth/too-many-requests": "Too many attempts. Wait a few minutes and try again.",
  "auth/user-disabled": "This account has been disabled.",
  "auth/network-request-failed": "No connection to the login service. Check your internet.",
  "auth/popup-blocked": "Your browser blocked the Google window. Allow pop-ups and try again.",
  "auth/unauthorized-domain": "This web address is not allowed in the Firebase project settings.",
  "auth/operation-not-allowed": "This sign-in method is not enabled in the Firebase project.",
};
const CANCELLED = ["auth/popup-closed-by-user", "auth/cancelled-popup-request"];

async function service() {
  const fb = await firebase().catch(() => null);
  if (!fb) throw new Error("Login is unavailable: the login service is not configured or could not be loaded.");
  return fb;
}
const sendLink = (fb, user) => fb.sendEmailVerification(user, { url: `${location.origin}/app/login` });

function Secret({ id, name, autoComplete, children }) {
  const [shown, setShown] = useState(false);
  return (
    <><label htmlFor={id}>{children}</label>
      <div className="secret"><input id={id} name={name} type={shown ? "text" : "password"} autoComplete={autoComplete} required />
        <button type="button" className="link" aria-label={`${shown ? "Hide" : "Show"} ${children.toLowerCase()}`} onClick={() => setShown(!shown)}>{shown ? "Hide" : "Show"}</button></div></>
  );
}
const Email = () => <><label htmlFor="email">Email</label><input id="email" name="email" type="email" autoComplete="email" required /></>;

export default function Auth({ start }) {
  const navigate = useNavigate();
  const [view, setView] = useState(start);
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState("");
  const [address, setAddress] = useState("");
  const [guests, setGuests] = useState(false);

  const show = (next) => { setMessage(null); setView(next); };
  const enter = () => { endGuest(); navigate("/tool"); };
  const askToVerify = (user) => { setAddress(user.email); show("verify"); };

  useEffect(() => {
    api("/config", { auth: false }).then((c) => setGuests(c.demo_mode)).catch((e) => setMessage({ text: e.message }));
    restoredUser().then((user) => user && (user.emailVerified ? enter() : askToVerify(user))).catch(() => {});
  }, []);

  /** Run an action, turning any failure into a readable message. */
  async function attempt(name, task) {
    setMessage(null);
    setBusy(name);
    try { await task(); } catch (error) {
      if (!CANCELLED.includes(error.code)) setMessage({ text: MESSAGES[error.code] || error.message });
    }
    setBusy("");
  }
  const submit = (task) => (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    attempt("form", () => task(data));
  };

  const login = submit(async ({ email, password }) => {
    const fb = await service();
    const { user } = await fb.signInWithEmailAndPassword(fb.auth, email.trim(), password);
    user.emailVerified ? enter() : askToVerify(user);
  });
  const signup = submit(async ({ name, email, password, confirm }) => {
    if (password.length < 8 || !/[A-Z]/.test(password) || !/[a-z]/.test(password) || !/\d/.test(password)) {
      throw new Error("Use at least 8 characters with an uppercase letter, a lowercase letter and a number.");
    }
    if (password !== confirm) throw new Error("The two passwords are different.");
    const fb = await service();
    const { user } = await fb.createUserWithEmailAndPassword(fb.auth, email.trim(), password);
    await fb.updateProfile(user, { displayName: name.trim() });
    askToVerify(user);
    await sendLink(fb, user);
  });
  const reset = submit(async ({ email }) => {
    const fb = await service();
    await fb.sendPasswordResetEmail(fb.auth, email.trim());
    setMessage({ ok: true, text: "If an account exists for that address, a reset link is on its way." });
  });
  const resend = () => attempt("resend", async () => {
    const fb = await service();
    if (!fb.auth.currentUser) throw new Error("Log in again to get a new link.");
    await sendLink(fb, fb.auth.currentUser);
    setMessage({ ok: true, text: "A new link has been sent." });
  });
  const verified = () => attempt("verified", async () => {
    const user = await restoredUser();
    await user?.reload();
    if (!user?.emailVerified) throw new Error("Not verified yet. Open the link in the email first.");
    await user.getIdToken(true);
    enter();
  });
  const google = () => attempt("google", async () => {
    const fb = await service();
    await fb.signInWithPopup(fb.auth, new fb.GoogleAuthProvider());
    enter();
  });
  const guest = () => attempt("guest", async () => {
    startGuest((await api("/demo/session", { method: "POST", auth: false })).token);
    navigate("/tool");
  });

  const go = (name) => (busy === "form" ? "One moment" : name);
  const link = (to, name) => <button type="button" className="link" onClick={() => show(to)}>{name}</button>;
  return (
    <div className="auth">
      <aside><Link to="/" aria-label="ClickSafe home"><Logo /></Link><p>See the case against an email, <span>and the case for it</span></p></aside>
      <main>
        <div className="card">
          {message && <Notice kind={message.ok ? "info" : "error"}>{message.text}</Notice>}
          {view === "login" && <form key="login" onSubmit={login}><h1>Log in</h1><Email /><Secret id="password" name="password" autoComplete="current-password">Password</Secret>
            <button className="btn" disabled={busy}>{go("Log in")}</button><p>{link("reset", "Forgot your password?")}</p><p>New here? {link("signup", "Create an account")}</p></form>}
          {view === "signup" && <form key="signup" onSubmit={signup}><h1>Create an account</h1><label htmlFor="name">Full name</label><input id="name" name="name" autoComplete="name" minLength={2} required /><Email />
            <Secret id="password" name="password" autoComplete="new-password">Password</Secret><p className="hint">At least 8 characters, with upper and lower case letters and a number.</p>
            <Secret id="confirm" name="confirm" autoComplete="new-password">Repeat password</Secret>
            <button className="btn" disabled={busy}>{go("Create account")}</button><p>Already registered? {link("login", "Log in")}</p></form>}
          {view === "reset" && <form key="reset" onSubmit={reset}><h1>Reset your password</h1><Email /><button className="btn" disabled={busy}>{go("Send reset link")}</button><p>{link("login", "Back to login")}</p></form>}
          {view === "verify" && <section><h1>Check your email</h1><p>We sent a confirmation link to <b>{address}</b>. Open it, then come back here. Look in spam if you cannot find it.</p>
            <button className="btn" onClick={verified} disabled={busy}>I have confirmed my email</button><button className="btn ghost" onClick={resend} disabled={busy}>Send the link again</button><p>{link("login", "Use another account")}</p></section>}
          {(view === "login" || view === "signup") && <button className="btn ghost" onClick={google} disabled={busy}>{busy === "google" ? "Waiting for Google" : "Continue with Google"}</button>}
          {guests && <div className="guest"><p>Just looking? Open the full tool with a sample inbox, no account needed.</p><button className="btn ghost" id="guest" onClick={guest} disabled={busy}>Continue as guest</button></div>}
        </div>
      </main>
    </div>
  );
}
