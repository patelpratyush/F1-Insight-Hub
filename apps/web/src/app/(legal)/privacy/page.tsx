import type { Metadata } from "next";
import { CONTACT_EMAIL, LegalPage } from "../legal";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy">
      <p>
        F1 Insight Hub is an unofficial fan project. This page explains what we collect, why, who processes it and how long we
        keep it. You can browse race data without an account.
      </p>

      <h2>Data we collect</h2>
      <ul>
        <li>Account: email address, name and a hashed password (handled by our sign-in system, Better Auth). We never store your password in plain text.</li>
        <li>Favorites: the drivers, teams and races you mark as favorites.</li>
        <li>Notification preferences: which topics and channels (email, push) you opted in to.</li>
        <li>Push subscriptions: the endpoint and keys your browser gives us when you enable push notifications.</li>
        <li>Fantasy: your fantasy teams, picks and the leagues you create or join.</li>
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
        <li>Railway: hosts the api, background worker, database and Redis cache.</li>
        <li>Vercel: hosts the website.</li>
        <li>Cloudflare R2: stores telemetry files and database backups.</li>
      </ul>
      <p>Only if the feature is enabled on this site:</p>
      <ul>
        <li>Resend, only when email notifications are enabled: sends those emails.</li>
        <li>Anthropic, only when AI explanations are enabled: writes strategy explanations from race data only (no personal data).</li>
        <li>Sentry, only when error reporting is enabled: receives error reports, which may include request details.</li>
      </ul>

      <h2>Retention</h2>
      <ul>
        <li>Your data is kept while your account exists.</li>
        <li>When you delete your account, your data is purged within 30 days.</li>
        <li>Database backups are kept for 30 days, then deleted.</li>
      </ul>

      <h2>Cookies</h2>
      <p>
        We only set strictly necessary cookies that keep you signed in. There are no analytics or advertising cookies, so there
        is no cookie banner.
      </p>

      <h2>Your rights</h2>
      <p>
        You can export your data and delete your account from Settings &gt; Account. You can turn notifications off at any time in
        Settings or with the unsubscribe link in every email. For anything else, including access, correction or objection,
        contact us at <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
      </p>
    </LegalPage>
  );
}
