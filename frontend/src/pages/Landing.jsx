import { AnimatePresence, motion, useScroll, useSpring } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import CASES from "../cases.json";
import { CaughtTitle } from "../components/CaughtTitle.jsx";
import { Analysis, Findings } from "../components/report.jsx";
import { EmailForm, Gloss, Icon, Logo, Notice, Plans } from "../components/ui.jsx";
import { EMPTY, SAMPLES } from "../samples.js";
import { useCurrentSection, useRoomy, useSteps } from "../scroll.js";
import { rememberPlan, startGuest } from "../session.js";

const NAV = [["demo", "Demo"], ["trial", "How it works"], ["features", "Features"], ["learn", "Learn"], ["about", "About"], ["pricing", "Pricing"]];
const SECTIONS = NAV.map(([id]) => id);

/** Fades content in as it enters the screen. */
const Reveal = ({ delay = 0, ...props }) => <motion.div initial={{ opacity: 0, y: 32 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.15 }} transition={{ duration: 0.6, delay, ease: [0.2, 0.7, 0.2, 1] }} {...props} />;

const Heading = ({ top, bottom, children, split }) => (
  <Reveal className={`heading ${split ? "apart" : ""}`}><h2>{top} <span>{bottom}</span></h2>{children && <p className="lead">{children}</p>}</Reveal>
);

/** Opens the tool as a guest in one click. Falls back to the login page when guests are not allowed. */
function useTool() {
  const navigate = useNavigate();
  const [opening, setOpening] = useState(false);
  const open = async () => {
    setOpening(true);
    try { startGuest((await api("/demo/session", { method: "POST", auth: false })).token); navigate("/tool"); } catch { navigate("/login"); }
  };
  return { opening, open };
}

function Header() {
  const [open, setOpen] = useState(false);
  const current = useCurrentSection(SECTIONS);
  const { scrollYProgress } = useScroll();
  const progress = useSpring(scrollYProgress, { stiffness: 200, damping: 40 });
  useEffect(() => {
    const close = (e) => e.key === "Escape" && setOpen(false);
    addEventListener("keydown", close);
    return () => removeEventListener("keydown", close);
  }, []);
  return (
    <header className="top">
      <a className="brand" href="#main"><Logo /></a>
      <button className="btn ghost menu" aria-expanded={open} aria-controls="site-nav" onClick={() => setOpen(!open)}>{open ? "Close" : "Menu"}</button>
      <nav id="site-nav" aria-label="Main" className={open ? "open" : ""} onClick={() => setOpen(false)}>
        <motion.div className="glassbar" layoutRoot>{NAV.map(([id, name]) => <a key={id} href={`#${id}`} aria-current={current === id ? "true" : undefined}>{current === id && <Gloss group="site" />}<span>{name}</span></a>)}</motion.div>
        <Link className="btn white" to="/login">Log in</Link>
      </nav>
      <motion.i className="progress" style={{ scaleX: progress }} />
    </header>
  );
}

function Hero({ tool }) {
  return (
    <section className="hero">
      <div className="pitch">
        <CaughtTitle />
        <p>ClickSafe scores an email for phishing and shows you the evidence, both against it and in its favour.</p>
        <p className="actions"><a className="btn" href="#demo">Check an email</a><button className="btn ghost" onClick={tool.open} disabled={tool.opening}>{tool.opening ? "Opening" : "Try the full tool"}</button></p>
        <p className="hint">No account needed to try it.</p>
      </div>
    </section>
  );
}

const BUILT_ON = ["MiniLM", "XGBoost", "SHAP", "FastAPI", "Gmail API", "Firebase", "React"];
const BuiltOn = () => <section className="built"><p>Built on open and proven technology</p><ul>{BUILT_ON.map((name) => <li key={name}>{name}</li>)}</ul></section>;

function Demo() {
  const [email, setEmail] = useState(EMPTY);
  const [state, setState] = useState({});
  const [left, setLeft] = useState(null);
  const out = useRef(null);
  useEffect(() => { api("/demo/trials", { auth: false }).then((d) => setLeft(d.trials_left)).catch(() => setLeft(-1)); }, []);

  async function submit(body) {
    setState({ busy: true });
    try {
      const data = await api("/demo/analyze", { method: "POST", auth: false, body });
      setLeft(data.trials_left);
      setState({ data, email: body, key: Date.now() });
    } catch (error) { setState({ error }); }
    if (matchMedia("(max-width: 900px)").matches) out.current.scrollIntoView();
  }
  return (
    <section className="band" id="demo">
      <Heading top="Check an email" bottom="right now">Load an example or paste your own. Nothing you paste is stored.</Heading>
      <div className="bench">
        <EmailForm value={email} onChange={setEmail} onSubmit={submit} busy={state.busy}>
          <span className="hint" id="demo-left" aria-live="polite">{left === null ? "" : left < 0 ? "Server offline" : `${left} free ${left === 1 ? "analysis" : "analyses"} left`}</span>
        </EmailForm>
        <div ref={out} aria-live="polite" className="out">
          {state.data ? <Analysis key={state.key} data={state.data} email={state.email} />
            : state.error ? <><Notice kind="error">{state.error.message}</Notice>{state.error.status === 429 && <Link className="btn" to="/signup">Create an account</Link>}</>
            : <Waiting busy={state.busy}>The score and both sides of the argument will appear here.</Waiting>}
        </div>
      </div>
    </section>
  );
}

function Waiting({ busy, children }) {
  return (
    <div className={`waiting ${busy ? "busy" : ""}`}>
      <Icon name="inbox" />
      <p>{busy ? "Weighing the evidence" : children}</p>
    </div>
  );
}

// Real output of the model for the "PayPal alert" example, in order of influence.
const EVIDENCE = [
  ["The wording and topic resemble phishing", 6.58], ["Its links do not look randomly generated", -1.25], ["It contains links", 0.82],
  ["Its length is typical of phishing", 0.43], ["Its links look unusual in structure", 0.33],
];
const UNIT = 14; // % of the track for one point
const STEPS = [
  ["Read", "17 measurements are taken from the email, such as its links, length and urgency."],
  ["Understand", "A compact language model, MiniLM, turns the text into 384 numbers that capture its meaning."],
  ["Score", "An XGBoost model weighs all 401 values. At 75% or more, the email is classified as phishing."],
  ["Explain", "SHAP measures how far each signal pushed the score, and in which direction."],
];

/** An email stays in place while scrolling adds one piece of evidence at a time. */
function Trial() {
  const roomy = useRoomy();
  const { ref, step } = useSteps(EVIDENCE.length + 1, roomy);
  const shown = roomy ? step : EVIDENCE.length;
  let total = 0;
  const rows = EVIDENCE.map(([text, value]) => {
    const from = total;
    total += value;
    return { text, value, left: Math.min(from, total) * UNIT, width: Math.abs(value) * UNIT };
  });
  const on = (from) => (shown >= from ? "on" : "");
  const { sender, subject } = SAMPLES[0];
  return (
    <section id="trial" className="trial">
      <div className="pin" ref={ref} style={{ "--steps": 5 }}>
        <div className="pinned">
          <Heading top="Watch the evidence" bottom="add up">Pink pushes towards phishing, violet pushes back. These are the model's five strongest signals for this email.</Heading>
          <div className="case">
            <article className="paper high">
              <p className="from">{sender}</p><h3>{subject}</h3>
              <p>We have detected <mark className={on(1)}>unusual activity</mark> on your account. Your account has been limited until we <mark className={on(1)}>verify your information</mark>.</p>
              <p>Verify immediately: <mark className={on(2)}>http://paypal-secure-verify.xyz/confirm</mark></p>
              <p>Failure to verify within 24 hours will result in <mark className={on(1)}>permanent account suspension</mark>.</p>
              <p className="hint">Highlights added by us.</p>
              <div className={`stamp ${on(EVIDENCE.length)}`}><b>97</b><span>Phishing</span></div>
            </article>
            <ol className="evidence">
              {rows.map(({ text, value, left, width }, i) => (
                <li key={text} className={`${value > 0 ? "con" : "pro"} ${on(i + 1)}`}>
                  <span>{text}</span><output>{value > 0 ? "+" : ""}{value.toFixed(2)}</output>
                  <div className="track"><i style={{ left: `${left}%`, width: `${width}%`, transformOrigin: value > 0 ? "left" : "right" }} /></div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
      <div className="band how">
        <Heading top="From inbox" bottom="to verdict" split>Four steps, all on the ClickSafe server. The email is scored in memory and not saved.</Heading>
        <ol className="cards">{STEPS.map(([name, text], i) => <li key={name}><Reveal delay={i * 0.08}><h3>{name}</h3><p>{text}</p></Reveal></li>)}</ol>
      </div>
    </section>
  );
}

const SLOW = [20, 0, 12, 39, 95, 95]; // live scores of the slow-burn example
const INBOX = [[97, "high", "Your PayPal account has been limited"], [0, "low", "Notes from this morning's planning meeting"], [97, "high", "Password expires in 2 hours"], [0, "low", "Re: thesis chapter 3 comments"]];
const HABITS = [["Average length", "262.8 words", 53], ["Average subject", "54.5 characters", 55], ["Urgency pattern", "18%", 36]]; // hoauf@python.org

function SlowBurn() {
  const y = (v) => 210 - v * 1.75, x = (i) => 24 + i * 90;
  return (
    <svg className="slow" viewBox="0 0 500 236" role="img" aria-label="Six emails from one sender, scoring 20, 0, 12, 39, 95 and 95">
      <line x1="24" x2="474" y1={y(75)} y2={y(75)} className="cut" /><text x="24" y={y(75) - 10}>Phishing threshold, 75</text>
      <motion.polyline points={SLOW.map((v, i) => `${x(i)},${y(v)}`).join(" ")} initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.1 }} />
      {SLOW.map((v, i) => <g key={i}><circle cx={x(i)} cy={y(v)} r="8" className={v >= 75 ? "high" : v >= 30 ? "medium" : "low"} /><text x={x(i)} y={y(v) - 16} textAnchor="middle" className="n">{v}</text></g>)}
    </svg>
  );
}

const FEATURES = [
  { icon: "analyze", name: "Question one email", text: "Paste any message and see what was found, how much each signal counted, and why it matters.",
    view: <Findings reasons={CASES[0].top_shap.slice(0, 5)} open={1} /> },
  { icon: "inbox", name: "Scan an inbox", text: "Connect Gmail or use the sample inbox. Every email gets a score, a reason and a one-click move to spam.",
    view: <ul className="mini">{INBOX.map(([score, level, subject]) => <li key={subject}><span className={`score ${level}`}>{score}</span>{subject}</li>)}</ul> },
  { icon: "autoscan", name: "Watch in the background", text: "Auto-scan checks for new mail every 1, 5, 15 or 60 minutes. It only reports, unless you allow it to move phishing.",
    view: <div className="orbit" aria-hidden="true"><i /><i /><b><Icon name="inbox" /></b><span><Icon name="analyze" /></span><span><Icon name="history" /></span><span><Icon name="profile" /></span></div> },
  { icon: "history", name: "Catch slow-burn attacks", text: "Some attackers write friendly emails for weeks before asking for a password. Sender history shows the risk of each message in order.", view: <SlowBurn /> },
  { icon: "profile", name: "Compare with habits", text: "For known senders, ClickSafe compares an email with their usual length, style and tone.",
    view: <div className="traits"><p>hoauf@python.org, from 295 public emails</p>{HABITS.map(([name, value, width]) => <div key={name}><span>{name}</span><b>{value}</b><div className="meter"><motion.i initial={{ width: 0 }} animate={{ width: `${width}%` }} transition={{ duration: 0.7 }} /></div></div>)}</div> },
];

/** Scrolling, or choosing a name, moves through the features. */
function Features({ tool }) {
  const roomy = useRoomy();
  const { ref, step, setStep, goTo } = useSteps(FEATURES.length, roomy);
  return (
    <section id="features" className="features">
      <div className="pin" ref={ref} style={{ "--steps": 4 }}>
        <div className="pinned">
          <Heading top="Explore" bottom="the tool">Five ways to inspect your mail.</Heading>
          <div className="explore">
            <ul>
              {FEATURES.map((f, i) => (
                <li key={f.name} className={i === step ? "on" : ""}>
                  <button aria-expanded={i === step} onClick={() => (roomy ? goTo(i) : setStep(i))}><Icon name={f.icon} />{f.name}</button>
                  <div className="more"><div><p>{f.text}</p><button className="btn small" tabIndex={i === step ? 0 : -1} onClick={tool.open} disabled={tool.opening}>Try it</button>{!roomy && i === step && <div className="screen">{f.view}</div>}</div></div>
                </li>
              ))}
            </ul>
            {roomy && <div className="screen"><AnimatePresence mode="wait" initial={false}><motion.div key={step} initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -16 }} transition={{ duration: 0.22 }}>{FEATURES[step].view}</motion.div></AnimatePresence></div>}
          </div>
        </div>
      </div>
    </section>
  );
}

function Dots({ marked, className, children }) {
  return (
    <figure className={`dots ${className}`}>
      <svg viewBox="0 0 250 80" aria-hidden="true">{Array.from({ length: 200 }, (_, i) => <circle key={i} cx={5 + (i % 25) * 10} cy={5 + Math.floor(i / 25) * 10} r="3.4" className={i < marked ? "hit" : ""} />)}</svg>
      <figcaption>{children}</figcaption>
    </figure>
  );
}

function Results() {
  return (
    <section className="band results" id="results">
      <Heading top="Measured" bottom="on unseen email">Tested on public English-language datasets. Modern inboxes are different, so expect more mistakes there.</Heading>
      <div className="proof">
        <Reveal className="glass"><p className="huge">98.4%</p><p>accuracy on 7,930 emails it had never seen</p></Reveal>
        <Reveal className="glass" delay={0.1}><Dots marked={5} className="con"><b>5 of 200</b> phishing emails slip through</Dots></Reveal>
        <Reveal className="glass" delay={0.2}><Dots marked={1} className="medium"><b>1 of 200</b> safe emails is wrongly flagged</Dots></Reveal>
      </div>
    </section>
  );
}

const SIGNS = {
  sender: "The address says paypa1, with the number 1. The display name can say anything, so read what comes after the @.",
  urgent: "Shouting and urgency are there to stop you thinking.",
  greeting: "A company that holds your account usually knows your name.",
  link: "The link does not go to paypal.com. Hover over a link to see its real domain before you click.",
  deadline: "A short deadline with a threat is pressure, not customer service.",
};
const LINKS = [
  ["https://phishingquiz.withgoogle.com", "Google phishing quiz", "Practise on realistic examples"],
  ["https://www.cisa.gov/secure-our-world/recognize-and-report-phishing", "CISA: recognize and report phishing", "Short official guide"],
  ["https://www.ncsc.gov.uk/collection/phishing-scams", "NCSC: phishing scams", "What to do if you already clicked"],
  ["https://apwg.org/trendsreports/", "APWG trends reports", "Quarterly phishing statistics"],
  ["https://www.ic3.gov/AnnualReport/Reports/2024_IC3Report.pdf", "FBI Internet Crime Report 2024", "Annual figures on online fraud"],
  ["https://www.europol.europa.eu/media-press/newsroom/news/international-investigation-disrupts-phishing-service-platform-labhost", "Europol: the LabHost takedown", "How a phishing service was shut down"],
  ["https://www.coursera.org/professional-certificates/google-cybersecurity", "Google Cybersecurity Certificate", "Beginner course on Coursera"],
];

function Learn() {
  const [found, setFound] = useState([]);
  const [last, setLast] = useState(null);
  const total = Object.keys(SIGNS).length;
  const pick = (id) => { setLast(id); setFound((f) => (f.includes(id) ? f : [...f, id])); };
  const sign = (id, text) => <button className={`sign ${found.includes(id) ? "found" : ""}`} aria-pressed={found.includes(id)} onClick={() => pick(id)}>{text}</button>;
  return (
    <section className="band learn" id="learn">
      <Heading top="Can you spot" bottom="the five signs?">Click the parts of this email that look wrong.</Heading>
      <div className="quiz">
        <div className="letter">
          <p><b>PayPal Service</b><br />{sign("sender", "security@paypa1-secure.com")}</p>
          <h3>{sign("urgent", "URGENT:")} Your account has been limited</h3>
          <p>{sign("greeting", "Dear PayPal User,")}</p>
          <p>We need you to confirm your information. Please use the page below:</p>
          <p>{sign("link", "http://paypal-secure-verify.xyz/confirm")}</p>
          <p>{sign("deadline", "Failure to verify within 24 hours will result in permanent suspension.")}</p>
        </div>
        <div className="coach" aria-live="polite">
          <p className="tally"><b>{found.length}</b> of {total} found</p>
          <p>{last ? SIGNS[last] : "Take your time. Phishing works best on people in a hurry."}</p>
          {found.length === total && <p className="done">You found them all. When in doubt, contact the company through its own website or phone number, and never share a password or code.</p>}
          {found.length < total && <button className="link" onClick={() => { setFound(Object.keys(SIGNS)); setLast("link"); }}>Show me the signs</button>}
        </div>
      </div>
      <h3 className="further">Go further</h3>
      <ul className="links">{LINKS.map(([href, name, text]) => <li key={href}><a href={href} target="_blank" rel="noopener noreferrer"><b>{name}</b><span>{text}</span></a></li>)}</ul>
    </section>
  );
}

export default function Landing() {
  const tool = useTool();
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <Header />
      <main id="main">
        <Hero tool={tool} /><BuiltOn /><Demo /><Trial /><Features tool={tool} /><Results /><Learn />
        <section className="band about" id="about">
          <Heading top="Built by students who wanted" bottom="a filter that teaches" />
          <Reveal>
            <p>ClickSafe comes from the National School of Cybersecurity (NSCS) in Algeria, in its 2025–2026 incubator program. Most filters hide their reasoning. If you can see why an email is suspicious, you will recognise the next one on your own.</p>
            <h3>What is stored</h3><p>Emails are scored in memory and not saved. The server keeps your account ID, your plan, a monthly count, and your Gmail access if you connect it. Disconnecting Gmail deletes that access from the server.</p>
            <h3>Limits to know</h3><p>English only. Trained on older public emails. A low score is not a guarantee, so confirm anything unexpected.</p>
          </Reveal>
        </section>
        <section className="band pricing" id="pricing">
          <Heading top="Choose" bottom="a plan">Planned prices. This is a demonstration: no payment is taken and you can switch plans freely.</Heading>
          <Plans action={(plan) => <Link className={`btn ${plan.id === "startup" ? "" : "ghost"}`} to="/signup" onClick={() => rememberPlan(plan.id)}>Choose {plan.name}</Link>} />
        </section>
      </main>
      <footer className="foot"><Logo /><nav aria-label="Footer"><a href="#demo">Demo</a><a href="#learn">Learn</a><a href="#about">About and privacy</a><a href="#main">Back to top</a></nav><p>2026 ClickSafe, NSCS Algeria</p></footer>
    </>
  );
}
