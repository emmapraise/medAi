// Error reporting (Sentry) and product analytics (PostHog). Both are off unless their VITE_ key is set at build time.
// Health questions are private: never pass question or answer text here, only counts and flags.
import * as Sentry from "@sentry/browser";
import posthog from "posthog-js";

const SENTRY_DSN = import.meta.env.VITE_SENTRY_DSN;
const PH_KEY = import.meta.env.VITE_POSTHOG_KEY;

// /s/<token> is a read-only share link; the token must not reach a third party.
const scrub = (url) => (typeof url === "string" ? url.replace(/\/s\/[^/?#]+/, "/s/:token") : url);

if (SENTRY_DSN) {
  Sentry.init({
    dsn: SENTRY_DSN,
    sendDefaultPii: false,
    enableLogs: true,
    integrations: [Sentry.consoleLoggingIntegration({ levels: ["warn", "error"] })],
    beforeSend(event) {
      if (event.request?.url) event.request.url = scrub(event.request.url);
      return event;
    },
    beforeBreadcrumb(crumb) {
      if (crumb.category === "ui.input") return null; // never record what is typed
      if (crumb.data?.url) crumb.data.url = scrub(crumb.data.url);
      if (crumb.data?.to) crumb.data.to = scrub(crumb.data.to);
      if (crumb.data?.from) crumb.data.from = scrub(crumb.data.from);
      return crumb;
    },
  });
}

if (PH_KEY) {
  posthog.init(PH_KEY, {
    api_host: import.meta.env.VITE_POSTHOG_HOST || "https://eu.i.posthog.com",
    autocapture: false, // would capture button text and page content
    disable_session_recording: true,
    person_profiles: "identified_only",
    ip: false,
    loaded: (ph) => ph.register({ app: "mediqa" }), // lets one shared PostHog project be filtered per app
    respect_dnt: true,
    sanitize_properties: (props) => {
      for (const k of ["$current_url", "$referrer", "$pathname"]) if (props[k]) props[k] = scrub(props[k]);
      return props;
    },
  });
}

export const track = (name, props) => {
  if (SENTRY_DSN) Sentry.logger.info(name, props); // same flags-only events as PostHog, visible next to errors
  if (PH_KEY) posthog.capture(name, props);
};
