import { useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

const LINES = ["See why an email", "is suspicious"];
const FAKES = [[1, 7, "1"], [0, 13, "4"], [1, 3, "5"], [0, 1, "3"], [1, 10, "0"]]; // line, letter, lookalike
const SWEEP = 1900, PAUSE = 2600;

/** The headline. A lookalike character slips in, then a passing light finds it and puts the real one back. */
export function CaughtTitle() {
  const title = useRef(null), still = useReducedMotion();
  const [fake, setFake] = useState(null);
  useEffect(() => {
    if (still) return;
    let round = 0, timers = [];
    const later = (run, ms) => timers.push(setTimeout(run, ms));
    function play() {
      timers = [];
      if (document.hidden) return later(play, PAUSE);
      const [line, letter, char] = FAKES[round++ % FAKES.length], key = `${line}-${letter}`;
      const box = title.current.getBoundingClientRect(), at = title.current.querySelector(`[data-key="${key}"]`).getBoundingClientRect();
      const found = SWEEP * ((at.left + at.width / 2 - box.left) / box.width);
      setFake({ key, char, round });
      later(() => setFake((f) => ({ ...f, caught: true })), found);
      later(() => setFake((f) => ({ ...f, fixed: true })), found + 750);
      later(() => setFake(null), Math.max(SWEEP, found + 750) + 450);
      later(play, SWEEP + PAUSE);
    }
    later(play, 1400);
    return () => timers.forEach(clearTimeout);
  }, [still]);

  const words = (line) => {
    let n = -1;
    return LINES[line].split(" ").map((word, w) => {
      n += 1; // the space before this word; the first word starts at 0
      const start = w ? n : (n = 0);
      n = start + word.length;
      return [w > 0 && " ", <b key={w}>{[...word].map((c, i) => {
        const key = `${line}-${start + i}`, mine = fake?.key === key;
        return <i key={i} data-key={key} data-fake={mine ? fake.char : undefined} className={mine ? `fake${fake.caught ? " caught" : ""}${fake.fixed ? " fixed" : ""}` : undefined}><i>{c}</i></i>;
      })}</b>];
    });
  };
  return (
    <h1 ref={title} aria-label={LINES.join(" ")}>
      <em aria-hidden="true">{words(0)}</em><span aria-hidden="true">{words(1)}</span>
      {fake && <u key={fake.round} className="sweep" style={{ animationDuration: `${SWEEP}ms` }} aria-hidden="true" />}
    </h1>
  );
}
