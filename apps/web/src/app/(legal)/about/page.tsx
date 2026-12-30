import type { Metadata } from "next";
import { CONTACT_EMAIL, LegalPage } from "../legal";

export const metadata: Metadata = { title: "About" };

const BY_NC_SA = { name: "CC BY-NC-SA 4.0", href: "https://creativecommons.org/licenses/by-nc-sa/4.0/" };
const SOURCES = [
  { name: "Jolpica", href: "https://github.com/jolpica/jolpica-f1", what: "Ergast-compatible API: calendar, results and standings.", licence: BY_NC_SA },
  { name: "OpenF1", href: "https://openf1.org", what: "Telemetry, laps, tyres and live timing.", licence: BY_NC_SA },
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
      <p>F1 Insight Hub is an unofficial fan project for live timing, telemetry, predictions, news and fantasy.</p>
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
