import type { Metadata } from "next";
import Link from "@/components/link";
import { CONTACT_EMAIL, LegalPage, REPOSITORY } from "../legal";

export const metadata: Metadata = { title: "About" };

const BY_NC_SA = { name: "CC BY-NC-SA 4.0", href: "https://creativecommons.org/licenses/by-nc-sa/4.0/" };
const SOURCES = [
  { name: "Jolpica", href: "https://github.com/jolpica/jolpica-f1", what: "Ergast-compatible API: calendar, results and standings.", licence: BY_NC_SA },
  { name: "OpenF1", href: "https://openf1.org", what: "Telemetry, laps, tyres and pit stops.", licence: BY_NC_SA },
  { name: "Open-Meteo", href: "https://open-meteo.com", what: "Weather forecasts for race weekends.", licence: { name: "CC BY 4.0", href: "https://creativecommons.org/licenses/by/4.0/" } },
];

const NEWS = [
  { name: "BBC Sport", href: "https://www.bbc.co.uk/sport/formula1" },
  { name: "Autosport", href: "https://www.autosport.com/f1/" },
  { name: "Motorsport.com", href: "https://www.motorsport.com/f1/" },
  { name: "RaceFans", href: "https://www.racefans.net" },
];

export default function AboutPage() {
  return (
    <LegalPage title="About">
      <p>
        F1 Insight Hub is an unofficial, non-commercial portfolio project: race results, lap telemetry you can replay in 3D, race
        predictions, a strategy simulator, news and fantasy. The code is on <a href={REPOSITORY} rel="noopener noreferrer">GitHub</a>.
      </p>
      <p>
        F1 Insight Hub is not associated with the Formula 1 companies. F1, FORMULA ONE, FORMULA 1 and related marks are trademarks
        of Formula One Licensing B.V.
      </p>

      <h2>Data sources</h2>
      <ul>
        {SOURCES.map((s) => (
          <li key={s.name}>
            <a href={s.href} rel="noopener noreferrer">{s.name}</a>: {s.what} Licence: <a href={s.licence.href} rel="noopener noreferrer">{s.licence.name}</a>.
          </li>
        ))}
      </ul>
      <p>The data has been selected, joined and resampled for this site, and is used here for non-commercial purposes only.</p>

      <h2>How up to date is it?</h2>
      <p>
        Results, standings and news are fetched on a schedule, not live. When the data service can&apos;t be reached, pages show a
        copy saved with the site, with a line at the top that gives its date. Saved copies are never shown as live results. Accounts,
        favorites, fantasy and news have no saved copy, so they are unavailable then.
      </p>

      <h2>What is real in 3D?</h2>
      <p>
        Speed, throttle, brakes, gears and positions in the replays are measured. The circuits are rebuilt from those positions, and the
        scenery beside them is drawn. All teams share one 2022-style car in our own colours, not their real cars or liveries.{" "}
        Predictions and strategies are this site&apos;s own estimates: <Link href="/methodology">how they work</Link>.
      </p>

      <h2>3D car</h2>
      <p>
        Based on <a href="https://sketchfab.com/3d-models/f1-2022-concept-car-47bd9f66d55141958e09b7c75edfdab4" rel="noopener noreferrer">F1 2022
        concept car</a> by The_3D_Dude, licence <a href="https://creativecommons.org/licenses/by/4.0/" rel="noopener noreferrer">CC BY 4.0</a>,
        changed for this site: divided into parts, simplified, and recoloured.
      </p>

      <h2>News</h2>
      <p>Headlines and short excerpts come from these publishers&apos; RSS feeds and always link to the original article:</p>
      <ul>
        {NEWS.map((s) => (
          <li key={s.name}>
            <a href={s.href} rel="noopener noreferrer">{s.name}</a>
          </li>
        ))}
      </ul>

      <h2>Contact</h2>
      <p>
        <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>
      </p>
    </LegalPage>
  );
}
