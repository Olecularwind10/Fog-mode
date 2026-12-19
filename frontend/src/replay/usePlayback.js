import { useEffect, useMemo, useState } from "react";

export function usePlayback(pollCount) {
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1200);

  useEffect(() => setCursor(0), [pollCount]);
  useEffect(() => {
    if (!playing || pollCount < 2) return undefined;
    const timer = window.setInterval(() => {
      setCursor((current) => {
        if (current >= pollCount - 1) {
          setPlaying(false);
          return current;
        }
        return current + 1;
      });
    }, speed);
    return () => window.clearInterval(timer);
  }, [playing, pollCount, speed]);

  const actions = useMemo(() => ({
    play: () => setPlaying(true),
    pause: () => setPlaying(false),
    stepBack: () => setCursor((value) => Math.max(0, value - 1)),
    stepForward: () => setCursor((value) => Math.min(pollCount - 1, value + 1)),
    reset: () => setCursor(0),
  }), [pollCount]);

  return { cursor, setCursor, playing, speed, setSpeed, ...actions };
}
