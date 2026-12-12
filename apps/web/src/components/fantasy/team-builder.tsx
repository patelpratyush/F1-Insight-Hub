"use client";

import { useId, useMemo, useState } from "react";
import type { components } from "@f1/contract";
import { Button, Card } from "@f1/ui";
import { BudgetMeter } from "./budget-meter";
import { DriverCard } from "./driver-card";
import { LockCountdown } from "./lock-countdown";
import {
  CONSTRUCTOR_COUNT,
  DRIVER_COUNT,
  teamCost,
  validateTeamClient,
  type Selection,
} from "@/lib/fantasy-validate";

type State = components["schemas"]["FantasyTeamState"];
export type TeamInput = components["schemas"]["TeamIn"];
export type SaveResult =
  | { ok: true; state: State }
  | { ok: false; status: number; code: string | null; detail: string | null; locks_at: string | null };

interface Draft extends Selection {
  name: string;
}

function fromState(s: State): Draft {
  return {
    name: s.team?.name ?? "",
    driverRefs: s.team?.driver_refs ?? [],
    constructorRefs: s.team?.constructor_refs ?? [],
    captainRef: s.team?.captain_ref ?? null,
  };
}

const toggle = (list: string[], ref: string) => (list.includes(ref) ? list.filter((r) => r !== ref) : [...list, ref]);

export function TeamBuilder({
  state, serverDate, save,
}: {
  state: State;
  serverDate: string | null;
  save: (input: TeamInput) => Promise<SaveResult>;
}) {
  const [saved, setSaved] = useState<Draft>(() => fromState(state));
  const [draft, setDraft] = useState<Draft>(() => fromState(state));
  const [locked, setLocked] = useState(state.locked);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const issuesId = useId();
  const nameId = useId();

  const prices = state.prices;
  const names = useMemo(() => new Map(prices.drivers.map((d) => [d.ref, d.name])), [prices.drivers]);
  const issues = validateTeamClient(draft, prices, state.budget);
  const nameOk = draft.name.trim().length >= 3 && draft.name.trim().length <= 30;
  const blockers = [...issues.map((i) => i.message), ...(nameOk ? [] : ["Name your team (3 to 30 characters)."])];
  const readOnly = locked || saving;

  const pickDriver = (ref: string) =>
    setDraft((d) => {
      const driverRefs = toggle(d.driverRefs, ref);
      return { ...d, driverRefs, captainRef: d.captainRef && driverRefs.includes(d.captainRef) ? d.captainRef : null };
    });
  const pickConstructor = (ref: string) => setDraft((d) => ({ ...d, constructorRefs: toggle(d.constructorRefs, ref) }));

  async function onSave() {
    const previous = saved;
    setSaving(true);
    setStatus("");
    setError("");
    setSaved(draft); // optimistic; rolled back below on failure
    const result = await save({
      season: state.season,
      name: draft.name.trim(),
      driver_refs: draft.driverRefs,
      constructor_refs: draft.constructorRefs,
      captain_ref: draft.captainRef ?? "",
    });
    setSaving(false);
    if (result.ok) {
      setStatus("Team saved");
      return;
    }
    setSaved(previous);
    setDraft(previous);
    if (result.code === "LOCKED") {
      setLocked(true);
      setError("Picks are locked for this round. Your last saved team stands.");
    } else {
      setError(result.detail ?? "Could not save your team. Try again.");
    }
  }

  const fullDrivers = draft.driverRefs.length >= DRIVER_COUNT;
  const fullConstructors = draft.constructorRefs.length >= CONSTRUCTOR_COUNT;
  return (
    <div className="space-y-6">
      {locked ? (
        <p className="rounded-md border border-timing-yellow/50 bg-carbon-900 px-4 py-3 text-sm text-timing-yellow">
          Picks locked for round {state.round ?? "—"}. You can edit again after the race.
        </p>
      ) : (
        <LockCountdown locksAt={state.locks_at ?? null} serverDate={serverDate} />
      )}
      <div className="grid gap-6 md:grid-cols-[1fr_18rem]">
        <div className="space-y-6">
          <section aria-labelledby="drivers-h" className="space-y-2">
            <h2 id="drivers-h" className="font-semibold">Drivers ({draft.driverRefs.length}/{DRIVER_COUNT})</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              {prices.drivers.map((item) => {
                const selected = draft.driverRefs.includes(item.ref);
                const reason = locked ? "Picks are locked" : !selected && fullDrivers ? `${DRIVER_COUNT} drivers already picked` : null;
                return (
                  <DriverCard key={item.ref} item={item} selected={selected} disabled={readOnly || reason !== null}
                    disabledReason={reason} onToggle={pickDriver} />
                );
              })}
            </div>
          </section>
          <section aria-labelledby="constructors-h" className="space-y-2">
            <h2 id="constructors-h" className="font-semibold">Constructors ({draft.constructorRefs.length}/{CONSTRUCTOR_COUNT})</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              {prices.constructors.map((item) => {
                const selected = draft.constructorRefs.includes(item.ref);
                const reason = locked ? "Picks are locked" : !selected && fullConstructors ? `${CONSTRUCTOR_COUNT} constructors already picked` : null;
                return (
                  <DriverCard key={item.ref} item={item} selected={selected} disabled={readOnly || reason !== null}
                    disabledReason={reason} onToggle={pickConstructor} />
                );
              })}
            </div>
          </section>
        </div>
        <Card className="h-fit space-y-4 p-4">
          <BudgetMeter spent={teamCost(draft, prices)} budget={state.budget} />
          <div className="space-y-1">
            <label htmlFor={nameId} className="text-sm text-carbon-200">Team name</label>
            <input id={nameId} value={draft.name} readOnly={readOnly} maxLength={30}
              onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
              className="w-full rounded-md border border-carbon-700 bg-carbon-950 px-3 py-2 text-sm" />
          </div>
          <fieldset className="space-y-1">
            <legend className="text-sm text-carbon-200">Captain (double points)</legend>
            {draft.driverRefs.length === 0 ? <p className="text-sm text-carbon-500">Pick drivers first.</p> : null}
            {draft.driverRefs.map((ref) => (
              <label key={ref} className="flex items-center gap-2 text-sm">
                <input type="radio" name="captain" value={ref} checked={draft.captainRef === ref} disabled={readOnly}
                  aria-label={`Captain ${names.get(ref) ?? ref}`}
                  onChange={() => setDraft((d) => ({ ...d, captainRef: ref }))} />
                {names.get(ref) ?? ref}
              </label>
            ))}
          </fieldset>
          <Button type="button" className="w-full" onClick={onSave}
            disabled={readOnly || blockers.length > 0} aria-describedby={blockers.length ? issuesId : undefined}>
            Save team
          </Button>
          {blockers.length && !locked ? (
            <ul id={issuesId} className="list-disc space-y-1 pl-4 text-xs text-carbon-200">
              {blockers.map((b) => <li key={b}>{b}</li>)}
            </ul>
          ) : null}
          <p role="status" className="text-sm text-timing-green">{status}</p>
          {error ? <p role="alert" className="text-sm text-brand">{error}</p> : null}
        </Card>
      </div>
    </div>
  );
}
