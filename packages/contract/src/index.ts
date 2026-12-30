import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type { components, paths };
export type DriverStanding = components["schemas"]["DriverStandingOut"];
export type Freshness = components["schemas"]["FreshnessOut"];
export type LiveState = components["schemas"]["LiveStateOut"];
export type DriverTiming = components["schemas"]["DriverTimingOut"];
export type RaceSummary = components["schemas"]["RaceSummary"];
export type RaceDetail = components["schemas"]["RaceDetail"];
export type ResultRow = components["schemas"]["ResultRow"];
export type DriverProfile = components["schemas"]["DriverProfile"];
export type TeamProfile = components["schemas"]["TeamProfile"];
export type SearchHit = components["schemas"]["SearchHit"];
export type ConstructorStanding = components["schemas"]["ConstructorStandingOut"];
export type TelemetrySession = components["schemas"]["TelemetrySessionOut"];
export type TelemetryLap = components["schemas"]["LapOut"];
export type TelemetryCompare = components["schemas"]["CompareOut"];
export type TelemetryTrack = components["schemas"]["TrackOut"];
export type TelemetryCircuit = components["schemas"]["TrackLineOut"];
export type TelemetryPath = components["schemas"]["PathOut"];
export type TelemetryCorner = components["schemas"]["CornerCompareOut"];
export type RaceStrategy = components["schemas"]["RaceStrategy"];
export type DriverStrategy = components["schemas"]["DriverStrategy"];
export type Stint = components["schemas"]["StintOut"];
export type PitStop = components["schemas"]["PitStopOut"];

export interface ApiClientInit {
  headers?: Record<string, string>;
  fetch?: typeof fetch;
}

export function createApiClient(baseUrl: string, init: ApiClientInit = {}) {
  return createClient<paths>({ baseUrl, ...init });
}
