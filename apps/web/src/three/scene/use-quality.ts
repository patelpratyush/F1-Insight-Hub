"use client";

import { createContext, useCallback, useContext, useMemo, useState, useSyncExternalStore } from "react";
import { deviceHints, guessTier, nextTierDown, probeWebGL, QUALITY, readChoice, subscribeChoice, type QualityChoice, type QualitySettings } from "./quality";

let gpu: string | null | undefined;
/** The probe makes a WebGL context, so it runs once per page load. */
export const gpuName = () => (gpu === undefined ? (gpu = probeWebGL()) : gpu);

export interface QualityState {
  /** null while unknown (server render), false when this browser can't draw WebGL2. */
  supported: boolean | null;
  choice: QualityChoice;
  settings: QualitySettings;
  /** Resolution multiplier the frame watch has settled on. */
  scale: number;
  slowDown: () => void;
}

const never = () => () => {};

export function useQualityState(): QualityState {
  const supported = useSyncExternalStore<boolean | null>(never, () => gpuName() !== null, () => null);
  const choice = useSyncExternalStore(subscribeChoice, readChoice, () => "auto" as const);
  const [auto, setAuto] = useState<{ tier: QualitySettings["tier"] | null; scale: number }>({ tier: null, scale: 1 });
  const guessed = useSyncExternalStore(never, () => guessTier(deviceHints(gpuName() ?? "")), () => "medium" as const);
  const tier = choice === "auto" ? (auto.tier ?? guessed) : choice;
  const slowDown = useCallback(() => {
    if (choice !== "auto") return; // the viewer picked this; leave it alone
    // Resolution first: it is the cheapest thing to lose and needs no reload.
    setAuto((now) => (now.scale > 0.7 ? { ...now, scale: now.scale - 0.2 } : { tier: nextTierDown(now.tier ?? guessed), scale: 1 }));
  }, [choice, guessed]);
  return useMemo(
    () => ({ supported, choice, settings: QUALITY[tier], scale: choice === "auto" ? auto.scale : 1, slowDown }),
    [supported, choice, tier, auto.scale, slowDown],
  );
}

export const QualityContext = createContext<QualitySettings>(QUALITY.medium);
export const useQuality = () => useContext(QualityContext);
