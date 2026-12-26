import { motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, post } from "../api.js";
import { Tiles } from "../components/report.jsx";
import { Gloss, Icon, Logo, Notice, Plans, useToast } from "../components/ui.jsx";
import { guestToken, restoredUser, signOut, takePlan } from "../session.js";
import { Analyze, AutoScan, History, Inbox, Profile } from "./views.jsx";

const VIEWS = [["analyze", "Analyze", "Analyze email"], ["inbox", "Inbox", "Inbox scanner"], ["autoscan", "Auto-scan", "Auto-scan"], ["history", "History", "Sender history"], ["profile", "Profile", "Sender profile"], ["plan", "Plan", "Plan"]];
const NO_GMAIL = { connected: false, address: "" };

function Usage({ account: { used, remaining, limits } }) {
  const now = new Date(), reset = new Date(now.getFullYear(), now.getMonth() + 1, 1).toLocaleDateString("en-GB", { day: "numeric", month: "long" });
  const unlimited = limits.monthly === null;
  return <section className="panel usage"><Tiles items={[["Used this month", used, unlimited ? "No limit" : `${Math.round((used / limits.monthly) * 100)}% of ${limits.monthly}`], ["Left this month", unlimited ? "Unlimited" : remaining, `Counter restarts on ${reset}`], ["Emails per scan", limits.scan_max, "Largest inbox scan"], ["Auto-scan", limits.auto_scan ? "Included" : "Not included", limits.auto_scan ? "Background checks" : "Needs Startup or Enterprise"]]} /></section>;
}

export default function Tool() {
  const { view } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [query, setQuery] = useSearchParams();
  const [account, setAccount] = useState(null);
  const [gmail, setGmail] = useState(NO_GMAIL);
  const [source, setSource] = useState("sample");
  const [scan, setScan] = useState(null);
  const [failure, setFailure] = useState("");

  const leave = useCallback(async (to) => { await signOut().catch(() => {}); navigate(to, { replace: true }); }, [navigate]);

  /** Returns the message to show. An ended session goes back to the login page. */
  const fail = useCallback((error) => {
    if (error.status === 401) leave("/login");
    if (error.code === "gmail_not_connected") { setGmail(NO_GMAIL); setSource("sample"); }
    return error.message;
  }, [leave]);
  const refresh = useCallback(() => api("/account").then(setAccount).catch(() => {}), []);

  useEffect(() => {
    let live = true;
    (async () => {
      const message = query.get("gmail_error"), connected = query.has("gmail");
      if (!guestToken() && !(await restoredUser().catch(() => null))?.emailVerified) return live && navigate("/login", { replace: true });
      try {
        let mine = await api("/account");
        if (!mine.plan) mine = await post("/account/plan", { plan: takePlan() ?? "personal" });
        if (!live) return;
        setAccount(mine);
        if (message) toast(message, true);
        if (message || connected) setQuery({}, { replace: true });
        if (!mine.is_demo) {
          const status = await api("/gmail/status").catch(() => NO_GMAIL);
          if (!live) return;
          setGmail(status);
          if (connected && status.connected) { setSource("gmail"); toast("Gmail connected."); }
        }
      } catch (error) {
        if (!live) return;
        const text = fail(error);
        if (error.status !== 401) setFailure(text);
      }
    })();
    return () => { live = false; };
  }, []);

  if (failure) return <div className="boot"><Notice kind="error">{failure}</Notice><p className="actions"><button className="btn" onClick={() => location.reload()}>Try again</button><Link className="btn ghost" to="/">Back to the website</Link></p></div>;
  if (!account) return <p className="boot">Loading ClickSafe</p>;

  const { used, limits, plan } = account;
  const choose = async (id) => {
    try { setAccount(await post("/account/plan", { plan: id })); toast("Plan updated."); } catch (error) { toast(fail(error), true); }
  };
  const pickSource = (next) => { setSource(next); setScan(null); };
  const shared = { account, gmail, setGmail, source, setSource: pickSource, scan, setScan, fail, refresh, toast };
  return (
    <div className="tool">
      <aside>
        <Link to="/" aria-label="ClickSafe home"><Logo /></Link>
        <motion.nav aria-label="Tool" layoutRoot>{VIEWS.map(([id, short, full]) => <NavLink key={id} to={`/tool/${id}`}>{id === view && <Gloss group="tool" />}<Icon name={id} /><span className="short">{short}</span><span className="full">{full}</span></NavLink>)}</motion.nav>
        <div className="me">
          <b>{account.is_demo ? "Guest" : account.name}</b>
          <span>{limits.monthly === null ? `${used} analyses this month, unlimited` : `${used} of ${limits.monthly} analyses this month`}</span>
          <div className="meter"><i style={{ width: limits.monthly === null ? 0 : `${Math.min(100, (used / limits.monthly) * 100)}%` }} /></div>
          <button className="link" onClick={() => leave("/")}>Log out</button>
        </div>
      </aside>
      <main key={view}>
        {view === "inbox" ? <Inbox {...shared} /> : view === "autoscan" ? <AutoScan {...shared} /> : view === "history" ? <History {...shared} />
          : view === "profile" ? <Profile {...shared} /> : view === "plan" ? (
            <><h1>Your plan</h1><p className="lead">This is a demonstration: no payment is taken and you can switch at any time.</p>
              <Usage account={account} />
              <Plans action={(p) => <button className="btn" disabled={p.id === plan} onClick={() => choose(p.id)}>{p.id === plan ? "Current plan" : "Switch to this plan"}</button>} /></>
          ) : <Analyze {...shared} />}
      </main>
    </div>
  );
}
