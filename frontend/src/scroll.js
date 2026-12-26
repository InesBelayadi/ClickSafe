import { useMotionValueEvent, useScroll } from "motion/react";
import { useEffect, useRef, useState } from "react";

// Pinned sections need room. Smaller screens show the same content without pinning.
const ROOMY = "(min-width: 901px) and (min-height: 660px)";

export function useRoomy() {
  const [roomy, setRoomy] = useState(() => matchMedia(ROOMY).matches);
  useEffect(() => {
    const query = matchMedia(ROOMY);
    const update = () => setRoomy(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return roomy;
}

/** Turns the scroll position inside a tall section into a step from 0 to count - 1. When not pinned, only setStep changes it. */
export function useSteps(count, pinned) {
  const ref = useRef(null);
  const [step, setStep] = useState(0);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end end"] });
  useMotionValueEvent(scrollYProgress, "change", (p) => pinned && setStep(Math.max(0, Math.min(count - 1, Math.floor(p * count)))));
  const goTo = (i) => {
    const el = ref.current;
    const top = el.getBoundingClientRect().top + scrollY;
    scrollTo({ top: top + ((i + 0.5) / count) * (el.offsetHeight - innerHeight) });
  };
  return { ref, step, setStep, goTo };
}

/** The id of the section in the middle of the screen. */
export function useCurrentSection(ids) {
  const [current, setCurrent] = useState("");
  useEffect(() => {
    const watcher = new IntersectionObserver((entries) => {
      for (const e of entries) setCurrent((now) => (e.isIntersecting ? e.target.id : now === e.target.id ? "" : now));
    }, { rootMargin: "-45% 0px -54% 0px" });
    for (const id of ids) { const el = document.getElementById(id); if (el) watcher.observe(el); }
    return () => watcher.disconnect();
  }, [ids]);
  return current;
}
