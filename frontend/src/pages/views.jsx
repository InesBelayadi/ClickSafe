import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, post } from "../api.js";
import { Advocate, Analysis, Findings, NextSteps, Tiles } from "../components/report.jsx";
import { day, EmailForm, Icon, LEVELS, Notice, Tags, time } from "../components/ui.jsx";
import { EMPTY } from "../samples.js";

const levelOf = (p) => (p.prediction === "PHISH" ? "high" : p.risk >= 30 ? "medium" : "low");

export function Analyze({ fail, refresh }) {
  const [email, setEmail] = useState(EMPTY);
  const [state, setState] = useState({});
  const out = useRef(null);
  async function submit(body) {
    setState({ busy: true });
    try { setState({ data: await post("/predict", body), email: body, key: Date.now() }); refresh(); } catch (error) { setState({ error: fail(error) }); }
    if (matchMedia("(max-width: 1100px)").matches) out.current?.scrollIntoView();
  }
  return (
    <><h1>Analyze an email</h1><p className="lead">Paste a suspicious email to get a score and the reasons behind it.</p>
      <div className="bench">
        <EmailForm value={email} onChange={setEmail} onSubmit={submit} busy={state.busy} replyTo>
          <button type="button" className="btn ghost" onClick={() => { setEmail(EMPTY); setState({}); }}>Clear</button>
        </EmailForm>
        <div ref={out} className="out" aria-live="polite">
          {state.data ? <Analysis key={state.key} data={state.data} email={state.email} /> : state.error ? <Notice kind="error">{state.error}</Notice>
            : <div className={`waiting ${state.busy ? "busy" : ""}`}><p>{state.busy ? "Weighing the evidence" : "Choose an example or paste an email. The result will appear here."}</p></div>}
        </div>
      </div></>
  );
}

function SourcePicker({ source, setSource, gmail, disabled }) {
  const option = (id, name, off) => <label><input type="radio" name="source" checked={source === id} disabled={off || disabled} onChange={() => setSource(id)} />{name}</label>;
  return <fieldset className="pick"><legend>Inbox</legend>{option("sample", "Sample inbox")}{option("gmail", "My Gmail", !gmail.connected)}</fieldset>;
}

/** Totals for one scan: the score of every email, and the signals behind the flagged ones. */
function ScanSummary({ scan }) {
  const scored = scan.emails.filter((e) => e.scored);
  if (!scored.length) return null;
  const count = (level) => scored.filter((e) => e.risk_level === level).length;
  const average = Math.round(scored.reduce((s, e) => s + e.risk_score, 0) / scored.length);
  const signals = {};
  for (const e of scored.filter((x) => x.flagged)) for (const r of e.top_reasons) if (r.direction === "phishing") signals[r.label] = (signals[r.label] ?? 0) + 1;
  const common = Object.entries(signals).sort((a, b) => b[1] - a[1]).slice(0, 5);
  const part = (n) => `${Math.round((n / scored.length) * 100)}% of scored emails`;
  return (
    <section className="panel summary">
      <Tiles items={[["Phishing", count("high"), part(count("high")), "high"], ["Be careful", count("medium"), part(count("medium")), "medium"], ["Looks safe", count("low"), part(count("low")), "low"], ["Average score", average, `Highest: ${Math.max(...scored.map((e) => e.risk_score))}`]]} />
      <div className="columns">
        <div><h3>Score of each email</h3><div className="skyline" role="img" aria-label={`Scores: ${scored.map((e) => e.risk_score).join(", ")}`}>{scored.map((e) => <i key={e.id} className={e.risk_level} style={{ height: `${Math.max(3, e.risk_score)}%` }} title={`${e.subject}: ${e.risk_score}`} />)}</div><p className="hint">The dashed line is the phishing threshold, 75.</p></div>
        {common.length > 0 && <div><h3>What gave phishing away</h3><ul className="signals con">{common.map(([name, n]) => <li key={name}><span>{name}</span><i><i style={{ width: `${(n / scan.flagged_count) * 100}%` }} /></i><output>{n} of {scan.flagged_count}</output></li>)}</ul></div>}
      </div>
    </section>
  );
}

const FILTERS = [["all", "All", () => true], ["flagged", "Phishing", (e) => e.flagged], ["safe", "Not flagged", (e) => e.scored && !e.flagged], ["skipped", "Not scored", (e) => !e.scored]];

function EmailRow({ email: e, onQuarantine }) {
  const [open, setOpen] = useState(false);
  const level = e.risk_level ?? "none";
  const head = <><span className={`score ${level}`}>{e.scored ? e.risk_score : "–"}</span>
    <span className="mail"><b>{e.subject || "(no subject)"}</b><span>{e.sender} · {day(e.date)}</span>{e.scored && e.top_reasons[0] && <span className="main-reason">Main signal: {e.top_reasons[0].reason}</span>}</span>
    <span className="state"><Tags of={e} /><span className={`level ${level}`}>{e.scored ? LEVELS[level] : "Not scored"}</span></span></>;
  if (!e.scored) return <li><div className="row">{head}</div><p className="hint">{e.skip_reason}.</p></li>;
  return (
    <li><button className="row" aria-expanded={open} onClick={() => setOpen(!open)}>{head}</button>
      {open && <div className="why"><p className="snippet">{e.snippet}</p><Advocate sections={e.sections} /><h4 className="sub">Strongest signals</h4><Findings reasons={e.top_reasons} open={1} /><NextSteps level={level} />
        {e.flagged && !e.quarantined && <button className="btn ghost" onClick={() => onQuarantine(e.id)}>Move to spam</button>}</div>}</li>
  );
}

export function Inbox({ account, gmail, setGmail, source, setSource, scan, setScan, fail, refresh, toast }) {
  const [count, setCount] = useState(10);
  const [move, setMove] = useState(false);
  const [filter, setFilter] = useState("all");
  const [order, setOrder] = useState("inbox");
  const [state, setState] = useState({});
  const guard = (task) => async () => { try { await task(); } catch (error) { toast(fail(error), true); } };
  const max = account.limits.scan_max;

  async function run(event) {
    event.preventDefault();
    setState({ busy: true });
    try {
      setScan(await post(`/gmail/scan?source=${source}&max_results=${Math.min(count, max)}&auto_quarantine=${move}`));
      setFilter("all");
      setState({});
      refresh();
    } catch (error) { setState({ error: fail(error) }); }
  }
  const connect = guard(async () => { location.href = (await api("/gmail/connect")).auth_url; });
  const disconnect = guard(async () => { await post("/gmail/disconnect"); setGmail({ connected: false, address: "" }); setSource("sample"); toast("Gmail disconnected. The stored access has been deleted."); });
  const restore = guard(async () => { await post("/gmail/sample/reset"); setScan(null); toast("Sample inbox restored."); });
  const quarantine = (id) => guard(async () => {
    await post(`/gmail/quarantine/${encodeURIComponent(id)}?source=${scan.source}`);
    setScan({ ...scan, quarantined: scan.quarantined + 1, emails: scan.emails.map((e) => (e.id === id ? { ...e, quarantined: true } : e)) });
    toast("Moved to spam.");
  })();

  const shown = scan?.emails.filter(FILTERS.find(([id]) => id === filter)[2]);
  if (order === "risk") shown?.sort((a, b) => (b.risk_score ?? -1) - (a.risk_score ?? -1));
  return (
    <><h1>Inbox scanner</h1><p className="lead">Score recent emails and see why each one was flagged or cleared.</p>
      <form className="panel bar" onSubmit={run}>
        <SourcePicker {...{ source, setSource, gmail }} />
        <div><label htmlFor="count">Emails to scan</label><select id="count" value={Math.min(count, max)} onChange={(e) => setCount(Number(e.target.value))}>{[5, 10, 20, 50].map((n) => <option key={n} disabled={n > max}>{n}</option>)}</select></div>
        <label className="check"><input type="checkbox" checked={move} onChange={(e) => setMove(e.target.checked)} />Move phishing to spam</label>
        <button className="btn" disabled={state.busy}>{state.busy ? "Scanning" : "Scan inbox"}</button>
        <div className="gmail"><span>{gmail.connected ? `Connected to ${gmail.address}` : account.is_demo ? "Guests use the sample inbox." : "Gmail is not connected."}</span>
          {!gmail.connected && !account.is_demo && <button type="button" className="link" onClick={connect}>Connect Gmail</button>}
          {gmail.connected && <button type="button" className="link" onClick={disconnect}>Disconnect</button>}
          {source === "sample" && <button type="button" className="link" onClick={restore}>Restore sample inbox</button>}</div>
      </form>
      <div aria-live="polite">
        {state.error && <Notice kind="error">{state.error}</Notice>}
        {!scan && !state.error && <div className={`waiting ${state.busy ? "busy" : ""}`}><p>{state.busy ? "Reading the inbox" : "Scan the inbox to see which emails need your attention."}</p></div>}
        {scan && <>
          <div className="tally"><p><b>{scan.flagged_count}</b> of {scan.analyzed} emails look like phishing{scan.quarantined ? `, ${scan.quarantined} moved to spam` : ""}.</p></div>
          <ScanSummary scan={scan} />
          {scan.source === "sample" && <Notice>Sample inbox: the emails are fictional, the scores are live model output.</Notice>}
          {scan.quota_reached && <Notice kind="warn">The scan stopped because your plan's monthly limit is reached.</Notice>}
          <div className="listbar"><div className="chips" role="group" aria-label="Filter emails">{FILTERS.map(([id, name, test]) => <button key={id} className="chip" aria-pressed={id === filter} onClick={() => setFilter(id)}>{name} {scan.emails.filter(test).length}</button>)}</div>
            <label>Sort by <select value={order} onChange={(e) => setOrder(e.target.value)}><option value="inbox">Inbox order</option><option value="risk">Highest risk</option></select></label></div>
          {shown.length ? <ul className="emails">{shown.map((e) => <EmailRow key={e.id} email={e} onQuarantine={quarantine} />)}</ul> : <p className="hint">No emails here.</p>}
        </>}
      </div></>
  );
}

export function AutoScan({ account, gmail, source, setSource, fail, refresh, toast }) {
  const [status, setStatus] = useState(null);
  const [every, setEvery] = useState("5");
  const [move, setMove] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(() => api("/gmail/auto-scan/status").then((s) => { setStatus(s); setError(""); return s; }).catch((e) => setError(fail(e))), [fail]);
  useEffect(() => { load(); const timer = setInterval(load, 4000); return () => clearInterval(timer); }, [load]);
  const checked = status?.checked;
  useEffect(() => { if (checked) refresh(); }, [checked, refresh]);

  const call = async (path) => { try { setStatus(await post(path)); setTimeout(load, 1200); } catch (e) { toast(fail(e), true); } };
  const allowed = account.limits.auto_scan, on = Boolean(status?.active);
  return (
    <><h1>Auto-scan</h1><p className="lead">Checks for new emails in the background, for as long as the server runs.</p>
      {!allowed && <Notice kind="warn">Auto-scan is part of the Startup and Enterprise plans. <Link to="/tool/plan">Change plan</Link></Notice>}
      <form className="panel bar" onSubmit={(e) => { e.preventDefault(); call(`/gmail/auto-scan/start?source=${source}&interval_minutes=${every}&auto_quarantine=${move}`); }}>
        <SourcePicker {...{ source, setSource, gmail }} disabled={on} />
        <div><label htmlFor="every">Check every</label><select id="every" value={every} disabled={on} onChange={(e) => setEvery(e.target.value)}><option value="1">1 minute</option><option value="5">5 minutes</option><option value="15">15 minutes</option><option value="60">1 hour</option></select></div>
        <label className="check"><input type="checkbox" checked={move} disabled={on} onChange={(e) => setMove(e.target.checked)} />Move phishing to spam</label>
        {on ? <button type="button" className="btn ghost" onClick={() => call("/gmail/auto-scan/stop")}>Stop</button> : <button className="btn" disabled={!allowed || !status}>Start auto-scan</button>}
      </form>
      {error && <Notice kind="error">{error}</Notice>}
      {status && <section className="panel watch">
        <div className={`beacon ${on ? "on" : ""}`}><Icon name="autoscan" /></div>
        <div><h2>{on ? "Running" : "Not running"}</h2><p className="hint">{on ? `${status.message}. Last check: ${time(status.last_run)}. Each email is looked at once.` : "Start it to watch the inbox in the background."}</p>
          </div>
        <div className="wide"><Tiles items={[["Emails checked", status.checked, `In ${status.runs} ${status.runs === 1 ? "check" : "checks"}`], ["Phishing found", status.flagged, status.checked ? `${Math.round((status.flagged / status.checked) * 100)}% of checked emails` : "Nothing checked yet", status.flagged ? "high" : ""], ["Moved to spam", status.quarantined, status.auto_quarantine ? "Moving is on" : "Reports only"], ["Next check", on && status.last_run ? time(new Date(new Date(status.last_run).getTime() + status.interval_minutes * 60000)) : "–", on ? `${status.source === "gmail" ? "My Gmail" : "Sample inbox"}, every ${status.interval_minutes} min` : "Auto-scan is off"]]} /></div>
        {status.events.length > 0 && <div className="wide"><h3>Detections</h3><ul className="emails">{status.events.map((e, i) => <li key={`${e.time}${i}`}><div className="row"><span className="score high">{e.risk_score}</span>
          <span className="mail"><b>{e.subject || "(no subject)"}</b><span>{e.sender}</span></span><span className="state"><span className="tag">{e.quarantined ? "Moved to spam" : "Reported only"}</span>{time(e.time)}</span></div></li>)}</ul></div>}
      </section>}</>
  );
}

function RiskChart({ points, chronological }) {
  const W = 720, H = 260, L = 34, R = 14, T = 14, B = 28;
  const x = (i) => L + (points.length > 1 ? (i / (points.length - 1)) * (W - L - R) : (W - L - R) / 2);
  const y = (v) => T + (1 - v / 100) * (H - T - B);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Risk score of each email">
      <rect className="zone" x={L} y={y(100)} width={W - L - R} height={y(75) - y(100)} />
      {[0, 25, 50, 75, 100].map((v) => <g key={v}><line className={v === 75 ? "cut" : "grid"} x1={L} x2={W - R} y1={y(v)} y2={y(v)} /><text x={L - 8} y={y(v) + 4} textAnchor="end">{v}</text></g>)}
      <text x={L + 8} y={y(75) - 8}>Phishing threshold</text>
      {chronological && <motion.polyline points={points.map((p, i) => `${x(i)},${y(p.risk)}`).join(" ")} initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.1 }} />}
      {points.map((p, i) => <circle key={i} className={levelOf(p)} cx={x(i)} cy={y(p.risk)} r="6"><title>{`${p.subject}: ${p.risk}`}</title></circle>)}
      <text x={L} y={H - 6}>{chronological ? "Oldest" : "Emails, in no particular order"}</text>{chronological && <text x={W - R} y={H - 6} textAnchor="end">Newest</text>}
    </svg>
  );
}

/** Address form with example buttons, shared by history and profile. */
function Lookup({ button, examples, path, extra, fail, children }) {
  const [address, setAddress] = useState("");
  const [state, setState] = useState({});
  const load = async (url) => { setState({ busy: true }); try { setState({ data: await api(url) }); } catch (error) { setState({ error: fail(error) }); } };
  const open = (sender) => { setAddress(sender); load(path + encodeURIComponent(sender.trim())); };
  return (
    <><form className="panel bar" onSubmit={(e) => { e.preventDefault(); open(address); }}>
      <div className="grow"><label htmlFor="address">Sender address</label><input id="address" value={address} onChange={(e) => setAddress(e.target.value)} required maxLength={300} placeholder="address@example.com" /></div>
      <button className="btn" disabled={state.busy}>{state.busy ? "Loading" : button}</button>
      <div className="chips">{extra?.(load)}{examples.map((s) => <button type="button" className="chip" key={s} onClick={() => open(s)}>{s}</button>)}</div></form>
      <div aria-live="polite">{state.error && <Notice kind="error">{state.error}</Notice>}{state.data && children(state.data)}</div></>
  );
}

function HistoryFacts({ data: d }) {
  const risks = d.timeline.map((t) => t.risk);
  const jumps = d.chronological ? risks.slice(1).map((r, i) => r - risks[i]) : [];
  const biggest = jumps.length ? Math.max(...jumps) : 0, where = jumps.indexOf(biggest) + 1;
  return (
    <>
      <Tiles items={[["Emails", d.emails, `${d.phishing_count} scored as phishing`], ["Average score", Math.round(d.avg_risk), `Lowest ${Math.min(...risks)}, highest ${d.max_risk}`],
        d.chronological ? ["First to latest", `${risks[0]} → ${risks.at(-1)}`, "Score of the oldest and newest email", risks.at(-1) >= 75 ? "high" : ""] : ["Phishing share", `${Math.round((d.phishing_count / d.emails) * 100)}%`, "Of the emails shown", d.phishing_count ? "high" : "low"],
        d.escalation !== null && ["Trend", `${d.escalation > 0 ? "+" : ""}${d.escalation.toFixed(1)}`, "Points per email, on average", d.escalating ? "high" : ""]]} />
      {biggest > 0 && <p className="insight">The biggest jump, +{biggest} points, came with email {where + 1}: <b>{d.timeline[where].subject || "(no subject)"}</b>.</p>}
    </>
  );
}

export function History({ fail }) {
  return (
    <><h1>Sender history</h1><p className="lead">See whether a sender's emails become riskier over time.</p>
      <Lookup fail={fail} button="Show history" path="/temporal/" examples={["codewizard@approject.com", "hoauf@python.org"]}
        extra={(load) => <button type="button" className="chip strong" onClick={() => load("/temporal/demo")}>Slow-burn attack example</button>}>
        {(d) => <article className="panel">
          <header className={d.warning ? "high" : "low"}><h2>{d.escalating ? "Risk is climbing" : d.phishing_count ? "This sender has sent phishing" : "No sign of phishing"}</h2><p>{d.sender}</p></header>
          <Notice>{d.note}</Notice>
          <HistoryFacts data={d} />
          <RiskChart points={d.timeline} chronological={d.chronological} />
          <ol className="emails">{d.timeline.map((t, i) => <li key={i}><div className="row"><span className={`score ${levelOf(t)}`}>{t.risk}</span><span className="mail"><b>{t.subject || "(no subject)"}</b><span>{[day(t.date), LEVELS[levelOf(t)]].filter(Boolean).join(" · ")}</span></span>{d.chronological && i > 0 && <span className={`change ${t.risk > d.timeline[i - 1].risk ? "high" : "low"}`}>{t.risk === d.timeline[i - 1].risk ? "No change" : `${t.risk > d.timeline[i - 1].risk ? "+" : ""}${t.risk - d.timeline[i - 1].risk}`}</span>}</div></li>)}</ol>
        </article>}
      </Lookup></>
  );
}

export function Profile({ fail }) {
  const rows = (p) => [
    ["Average length", `${p.avg_word_count} words`, `Give or take ${p.std_word_count} words.`, p.avg_word_count / 5],
    ["Average subject", `${p.avg_subject_len} characters`, "Title length across all emails.", p.avg_subject_len],
    ["Average word", `${p.avg_word_len} characters`, "Links count as words, so many links raise this.", p.avg_word_len * 8],
    ["Urgency pattern", `${Math.round(p.avg_urgency * 100)}%`, "The model's urgency feature, from 0 to 50% in the data.", p.avg_urgency * 200],
    ["Generic writing style", `${Math.round(p.avg_ai_likeness * 100)}%`, "Similarity to the average of all emails in the dataset, safe and phishing together.", p.avg_ai_likeness * 100],
  ];
  return (
    <><h1>Sender profile</h1><p className="lead">The writing habits ClickSafe learned for senders in the public dataset.</p>
      <Lookup fail={fail} button="Show profile" path="/sender-profile/" examples={["hoauf@python.org", "codewizard@approject.com"]}>
        {(p) => <article className="panel"><header><h2>{p.sender}</h2><p>Built from {p.email_count} emails in the public dataset</p></header>
          <Tiles items={[["Emails studied", p.email_count, "From the public dataset"], ["Usual length", `${Math.max(0, Math.round(p.avg_word_count - p.std_word_count))} to ${Math.round(p.avg_word_count + p.std_word_count)}`, "Words, one standard deviation"], ["Length varies", p.std_word_count > p.avg_word_count * 0.8 ? "A lot" : p.std_word_count > p.avg_word_count * 0.4 ? "Somewhat" : "Little", p.std_word_count > p.avg_word_count * 0.8 ? "Length says little for this sender" : "An unusual length stands out"]]} />
          <div className="habits">{rows(p).map(([name, value, text, width]) => <div key={name}><b>{name}</b><output>{value}</output><div className="meter"><i style={{ width: `${Math.min(100, width)}%` }} /></div><span>{text}</span></div>)}</div>
          <Notice>When you analyze an email from this sender, ClickSafe compares it with these habits. The difference makes up 30% of the combined score and never changes the verdict.</Notice></article>}
      </Lookup></>
  );
}
