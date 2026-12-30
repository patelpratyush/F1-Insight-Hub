"use client";

import { useFrame, useThree } from "@react-three/fiber";
import { use, useEffect, useMemo, type RefObject } from "react";
import type { CarDetail, CarState, Compound, Livery } from "../types";
import { restingState } from "../types";
import { ContactShadow } from "./contact-shadow";
import { CarInstance } from "./car-instance";
import { loadCar } from "./car-model";

export interface F1CarProps {
  livery: Livery;
  number?: string | number | null;
  code?: string | null;
  compound?: Compound | null;
  detail?: CarDetail;
  /** Read every frame. Mutate it; don't re-render to move the car. */
  state?: RefObject<CarState>;
  opacity?: number;
  display?: boolean;
  contactShadow?: boolean;
  onReady?: (car: CarInstance) => void;
}

/** The shared car. Suspends while its geometry downloads; wrap it in <Suspense>. */
export function F1Car({
  livery, number, code, compound = null, detail = "high", state, opacity = 1, display = false, contactShadow = true, onReady,
}: F1CarProps) {
  const template = use(loadCar(detail));
  const invalidate = useThree((s) => s.invalidate);
  const car = useMemo(
    // The compound is applied below, so changing tyres never rebuilds the car.
    () => new CarInstance(template, { livery, number: number == null ? "" : String(number), code: code ?? "", compound: null, opacity, display }),
    [template, livery, number, code, opacity, display],
  );
  useEffect(() => {
    onReady?.(car);
    if (!state) car.apply(restingState());
    invalidate();
  }, [car, onReady, state, invalidate]);
  useEffect(() => () => car.dispose(), [car]);
  useEffect(() => {
    car.setCompound(compound);
    invalidate();
  }, [car, compound, invalidate]);
  useFrame(() => {
    if (state) car.apply(state.current);
  });
  return (
    <>
      <primitive object={car.root} />
      {contactShadow && opacity >= 1 ? <ContactShadow /> : null}
    </>
  );
}
