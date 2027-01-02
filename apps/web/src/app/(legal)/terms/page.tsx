import type { Metadata } from "next";
import Link from "@/components/link";
import { CONTACT_EMAIL, LegalPage } from "../legal";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return (
    <LegalPage title="Terms of use">
      <p>By using F1 Insight Hub you agree to these terms.</p>

      <h2>Unofficial fan project</h2>
      <p>
        F1 Insight Hub is an unofficial, non-commercial portfolio project. It is not associated with the Formula 1 companies. See{" "}
        <Link href="/about">About</Link> for data sources and trademarks.
      </p>

      <h2>Availability</h2>
      <p>
        The site runs on free hosting, without any promise of uptime. Data is updated on a schedule and can be hours old. When the data
        service can&apos;t be reached you see saved race data with its date, and accounts, favorites, fantasy, news and notifications may be
        unavailable.
      </p>

      <h2>Using the data</h2>
      <p>
        Race data comes from sources licensed for non-commercial use with credit. If you reuse it, their licences on the{" "}
        <Link href="/about">About</Link> page apply to you too.
      </p>

      <h2>No warranty</h2>
      <p>
        The service is provided &quot;as is&quot;, without warranty of any kind. Data comes from third-party sources and may be late,
        incomplete or wrong. Predictions and strategy explanations are estimates, not advice. We may change or stop the service at any
        time, and we are not liable for any loss arising from its use, to the extent the law allows.
      </p>

      <h2>Acceptable use</h2>
      <ul>
        <li>Do not attack, overload or scrape the service beyond normal personal use, or try to bypass rate limits or access controls.</li>
        <li>Do not use other people&apos;s accounts or try to access their data.</li>
        <li>League and team names must not be offensive, unlawful or impersonate others.</li>
      </ul>
      <p>We may suspend accounts that break these rules.</p>

      <h2>Fantasy</h2>
      <p>Fantasy is free to play. There are no entry fees, no prizes and no gambling.</p>

      <h2>Contact</h2>
      <p>
        Questions: <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
      </p>
    </LegalPage>
  );
}
