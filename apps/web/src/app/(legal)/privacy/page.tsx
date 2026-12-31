import type { Metadata } from "next";
import { CONTACT_EMAIL, LegalPage } from "../legal";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy">
      <p>
        F1 Insight Hub is an unofficial, non-commercial portfolio project run by one person. This page explains what we collect, why,
        who processes it and how long we keep it. You can use everything except favorites, fantasy and notifications without an account.
        Accounts can be switched off for a while; signing in then says so, and no account data is collected.
      </p>

      <h2>Data we collect</h2>
      <ul>
        <li>Account: email address, name and a hashed password (handled by our sign-in system, Better Auth). We never store your password in plain text.</li>
        <li>Favorites: the drivers, teams and races you mark as favorites.</li>
        <li>Notification preferences: which topics and channels (email, push) you opted in to.</li>
        <li>Push subscriptions: the endpoint and keys your browser gives us when you enable push notifications.</li>
        <li>Fantasy: your fantasy teams, picks and the leagues you create or join.</li>
        <li>Sign-in sessions: the IP address and browser name of each device you are signed in on, and a count of recent attempts per IP address, to stop password guessing.</li>
        <li>Server logs: IP address and request details, kept by our hosting providers for security and debugging.</li>
      </ul>

      <h2>Why we use it</h2>
      <ul>
        <li>To run your account and sign you in.</li>
        <li>To show your favorites, fantasy teams and leagues.</li>
        <li>To send the notifications you asked for, and nothing else (no marketing).</li>
        <li>To keep the service secure, for example rate limiting and abuse prevention.</li>
      </ul>

      <h2>Processors</h2>
      <p>These providers process data on our behalf:</p>
      <ul>
        <li>Vercel: hosts the website and the API.</li>
        <li>Neon: hosts the database with accounts, favorites, notification settings and fantasy teams.</li>
        <li>Cloudflare R2: stores telemetry files, which hold no personal data, and database backups, which do.</li>
        <li>GitHub Actions: runs the scheduled jobs that update race data, send notifications and make the backups.</li>
      </ul>
      <p>
        These services run in, or are operated from, the United States. Until December 2026 Railway hosted the API and the database. A
        copy of the data may remain there until the move to the services above is finished.
      </p>
      <p>Only if the feature is enabled on this site:</p>
      <ul>
        <li>Resend, only when email notifications are enabled: sends those emails.</li>
        <li>Anthropic, only when AI explanations are enabled: writes strategy explanations from race data only (no personal data).</li>
        <li>Sentry, only when error reporting is enabled: receives error reports, which may include request details.</li>
      </ul>

      <h2>Retention</h2>
      <ul>
        <li>Your data is kept while your account exists.</li>
        <li>When you delete your account, your sign-in details, favorites and notification settings are removed at once and the rest within 30 days. Fantasy results stay in leaderboards without your name.</li>
        <li>Database backups are made daily and kept for 30 days. If the service is paused, the last ones are kept until it runs again.</li>
      </ul>

      <h2>Cookies and browser storage</h2>
      <p>
        We only set strictly necessary cookies that keep you signed in; without an account there are none. If you choose a 3D quality,
        your browser remembers it, and it is not sent to us. There are no analytics or advertising cookies, so there is no cookie banner.
      </p>

      <h2>Saved race data</h2>
      <p>
        The site carries a saved copy of public race data, so it keeps working when the data service can&apos;t be reached. It holds
        nothing about visitors or accounts.
      </p>

      <h2>Your rights</h2>
      <p>
        You can export your data and delete your account from Settings &gt; Account. You can turn notifications off at any time in
        Settings or with the unsubscribe link in every email. If accounts are unavailable, or for anything else, including access, correction or objection,
        contact us at <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
      </p>
    </LegalPage>
  );
}
