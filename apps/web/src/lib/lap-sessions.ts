import { getApi, PUBLIC } from "@/lib/api";
import { isSwitchedOff } from "@/lib/saved-data";

/** OpenF1 has car data from this season on. */
export const FIRST_TELEMETRY_SEASON = 2023;

/** The sessions whose laps can be opened. With no season asked for it is this year's, or last year's until this one has
 * run something: in January there would be nothing to see. */
export async function lapSessions(asked: string | undefined, now: Date) {
  const thisYear = now.getUTCFullYear();
  const seasons = Array.from({ length: thisYear - FIRST_TELEMETRY_SEASON + 1 }, (_, i) => thisYear - i);
  const get = (season: number) =>
    getApi().GET("/v1/telemetry/sessions", { params: { query: { season } }, ...PUBLIC }).catch(() => ({ data: undefined, response: null }));
  const chosen = seasons.find((s) => s === Number(asked));
  let season = chosen ?? thisYear;
  let answer = await get(season);
  const off = () => answer.response !== null && isSwitchedOff(answer.response);
  if (chosen === undefined && !answer.data?.length && !off()) {
    const before = await get(thisYear - 1);
    if (before.data?.length) [season, answer] = [thisYear - 1, before];
  }
  return { season, seasons, data: answer.data, disabled: off() };
}
