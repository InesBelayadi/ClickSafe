import { motion } from "motion/react";
import { Count, LEVELS, Tags } from "./ui.jsx";

// Why each signal matters, in general. What was found in this email comes from the server.
const WHY = {
  text_meaning: "Phishing repeats the same themes, such as locked accounts, payments and prizes. The model compares the meaning of the whole text with thousands of known examples.",
  urgency_score: "Pressure stops people from checking. This measures short, demanding sentences, threats and punctuation.",
  body_word_count: "Many phishing emails are short: just enough text to get a click. Length alone proves nothing.",
  subject_len: "Subject lines in phishing often follow a similar length. This is a weak signal.",
  body_len: "Works together with the word count to describe the size of the message. This is a weak signal.",
  avg_word_len: "Links count as words here, so a message made mostly of links has a high average.",
  has_url: "Most phishing needs you to open a page, so a link is a common ingredient. Most honest emails with links are fine.",
  ai_likeness_score: "Compares the style with the average email in the training data. It does not detect text written by AI.",
  url_count: "One link repeated many times, or many different links, can both be unusual.",
  has_ip_url: "Real companies use names, not raw numbers, in their links. A raw address hides who runs the site.",
  suspicious_tld: "Some link endings are cheap to register in bulk, so scammers use them often.",
  max_subdomains: "Extra parts in front of a domain can make a fake address look familiar.",
  has_at_in_url: "Everything before an @ in a link is ignored by the browser. It can hide the real destination.",
  max_url_entropy: "Addresses created automatically look random. Readable addresses are less suspicious, but can still be fake.",
  domain_mismatch: "A brand or login word inside another domain suggests an imitation of a site you trust.",
  has_https: "HTTPS protects the connection. It does not prove that the site is honest.",
  url_has_numbers: "Digits can replace letters, such as 1 for l, or reveal a raw address.",
  replyto_mismatch: "Your answer would go to someone other than the visible sender.",
};
const NEXT = {
  high: ["Do not open links or attachments, and do not reply.", "Go to the company's website by typing its address yourself.", "Report the message, then delete it.", "If you already entered a password, change it now and turn on two-step login."],
  medium: ["Check the full sender address, not just the name.", "Confirm the request through a phone number or website you already know.", "Do not enter a password from a link in this email."],
  low: ["No action is needed.", "Confirm any unexpected request for money or passwords through another channel."],
};
const capital = (text) => text[0].toUpperCase() + text.slice(1);
const strength = (value) => (value >= 2 ? "Very strong" : value >= 0.7 ? "Strong" : value >= 0.25 ? "Moderate" : "Slight");

export function Ring({ score, level }) {
  const at = (part, r) => { const a = 2 * Math.PI * part - Math.PI / 2; return [60 + r * Math.cos(a), 60 + r * Math.sin(a)]; };
  const [x1, y1] = at(0.75, 43), [x2, y2] = at(0.75, 59);
  return (
    <svg className={`ring ${level}`} viewBox="0 0 120 120" role="img" aria-label={`Risk score ${score} out of 100. Phishing starts at 75.`}>
      <circle className="track-line" cx="60" cy="60" r="51" />
      <motion.circle className="arc" cx="60" cy="60" r="51" transform="rotate(-90 60 60)" initial={{ pathLength: 0 }} animate={{ pathLength: score / 100 }} transition={{ duration: 0.9, ease: "easeOut" }} />
      <line x1={x1} y1={y1} x2={x2} y2={y2} /><text x="60" y="68"><Count value={score} /></text><text className="of" x="60" y="84">of 100</text>
    </svg>
  );
}

export const Tiles = ({ items }) => (
  <dl className="tiles">{items.filter(Boolean).map(([name, value, note, level]) => <div key={name} className={level}><dt>{name}</dt><dd>{value}</dd>{note && <dd className="note">{note}</dd>}</div>)}</dl>
);

/** What the server measured in the email. */
export function measures({ features: f, risk_score: score, threshold }) {
  const limit = Math.round(threshold * 100), gap = score - limit;
  const linkNote = !f.url_count ? "Nothing to open" : f.has_ip_url ? "Points to a raw IP address" : f.suspicious_tld ? "Often abused ending" : f.domain_mismatch ? "Borrows a brand or login word" : f.has_https ? "Uses HTTPS" : "Not encrypted";
  const badLink = f.has_ip_url || f.suspicious_tld || f.domain_mismatch || f.has_at_in_url;
  return [
    [gap >= 0 ? "Over the limit" : "Under the limit", `${gap >= 0 ? "+" : ""}${gap}`, gap >= 0 ? `Phishing starts at ${limit}` : `${-gap} points below ${limit}`, gap >= 0 ? "high" : "low"],
    ["Links", f.url_count, linkNote, badLink ? "high" : ""],
    ["Replies go to", f.replyto_mismatch ? "Someone else" : "The sender", f.replyto_mismatch ? "Different domain" : "No other domain found", f.replyto_mismatch ? "high" : ""],
    ["Length", `${f.body_word_count} words`, `${f.body_len.toLocaleString("en")} characters`],
  ];
}

/** All evidence on one line: how much pushed each way. */
export function Balance({ reasons }) {
  const sum = (side) => reasons.filter((r) => r.direction === side).reduce((s, r) => s + Math.abs(r.value), 0);
  const against = sum("phishing"), favour = sum("legitimate"), share = Math.round((against / (against + favour || 1)) * 100);
  return (
    <div className="balance"><p><span className="con">{share}% against</span><span className="pro">{100 - share}% in favour</span></p>
      <div aria-hidden="true"><motion.i className="con" initial={{ width: 0 }} animate={{ width: `${share}%` }} transition={{ duration: 0.7 }} /><i className="pro" /></div></div>
  );
}

/** Each finding: what was found, how much it counted, and why it matters. */
export function Findings({ reasons, open = 2 }) {
  const total = reasons.reduce((s, r) => s + Math.abs(r.value), 0) || 1;
  return (
    <div className="findings">
      {reasons.map((r, i) => {
        const size = Math.abs(r.value), share = (size / total) * 100;
        return (
          <details key={r.feature} open={i < open} className={r.direction === "phishing" ? "con" : "pro"}>
            <summary><b>{r.label}</b><span className="side">{r.direction === "phishing" ? "Against" : "In favour"}</span><output>{share < 1 ? "<1" : Math.round(share)}%</output><i className="weight"><motion.i initial={{ width: 0 }} animate={{ width: `${Math.max(1.5, share)}%` }} transition={{ duration: 0.6, delay: i * 0.05 }} /></i></summary>
            <div><p>{capital(r.reason)}.</p><p className="hint">{WHY[r.feature]}</p><p className="hint">{strength(size)} effect: {r.value > 0 ? "+" : ""}{r.value.toFixed(2)} on the model's scale.</p></div>
          </details>
        );
      })}
    </div>
  );
}

/** Warning signs that the model itself did not count against the email. */
export function Checks({ warnings }) {
  if (!warnings.length) return null;
  return <section className="checks"><h4>Extra warning signs</h4><p className="hint">Rule checks that sit beside the model. They do not change the score.</p><ul>{warnings.map((w) => <li key={w}>{w}</li>)}</ul></section>;
}

export const NextSteps = ({ level }) => <section className="next"><h4>What to do now</h4><ol>{NEXT[level].map((s) => <li key={s}>{s}</li>)}</ol></section>;

/** Splits "What raised the score: a; b; c. Also check: ..." into a list. Reworded text is shown as it is. */
function points(text) {
  const match = text.match(/^What (?:raised|lowered) the score: (.+?)\.(?: Also check: .*)?$/s);
  return match ? match[1].split("; ") : null;
}
export function Advocate({ sections }) {
  const side = (name, className, text) => {
    const list = points(text);
    return <section className={className}><h4>{name}</h4>{list ? <ul>{list.map((p) => <li key={p}>{capital(p)}</li>)}</ul> : <p>{text}</p>}</section>;
  };
  return <div className="advocate">{side("Prosecution", "against", sections.prosecution)}{side("Defense", "infavour", sections.defense)}{sections.verdict && <section className="verdict"><h4>Verdict</h4><p>{sections.verdict}</p></section>}</div>;
}

/** Real address behind each link in the text. Shown as text, never as a link. */
function linksIn(text = "") {
  const found = new Map();
  for (const [raw] of text.matchAll(/https?:\/\/[^\s<>"')]+/g)) {
    try { const url = new URL(raw); found.set(url.host, { host: url.host, path: url.pathname, secure: url.protocol === "https:" }); } catch { /* not a valid address */ }
  }
  return [...found.values()];
}

/** The full report for one email. */
export function Analysis({ data: a, email }) {
  const links = linksIn(email?.body);
  return (
    <article className="result panel">
      <header className={a.risk_level}>
        <Ring score={a.risk_score} level={a.risk_level} />
        <div><h3>{LEVELS[a.risk_level]}</h3><p>{a.sections.summary}</p><p className="hint">Model probability: {(a.raw_probability * 100).toFixed(1)}%. The displayed score never goes above 97, because no model is certain.</p><Tags of={a} /></div>
      </header>
      <Tiles items={measures(a)} />
      <Advocate sections={a.sections} />
      <Checks warnings={a.warnings} />
      {links.length > 0 && <section className="hosts"><h4>Where the links really go</h4><ul>{links.map((l) => <li key={l.host}><b>{l.host}</b><span>{l.path !== "/" && `${l.path} · `}{l.secure ? "HTTPS" : "Not encrypted"}</span></li>)}</ul></section>}
      <section><h4 className="sub">What drove the score</h4>
        <p className="hint">The {a.top_shap.length} strongest signals out of 18, with their share of the evidence shown. Open one for details.{a.explanation_source === "ollama" && " The arguments above were reworded by a local language model."}</p>
        <Balance reasons={a.top_shap} /><Findings reasons={a.top_shap} /></section>
      <NextSteps level={a.risk_level} />
      <p className="hint">
        {a.anomaly_score === null ? "No writing profile exists for this sender, so only the model score is used."
          : `Compared with this sender's usual style: ${a.anomaly_score}/100 unusual. Combined score: ${a.combined_score}/100.`}
        {a.known_domain && " The address uses a well-known domain, but a pasted email cannot prove who really sent it."}
      </p>
    </article>
  );
}
