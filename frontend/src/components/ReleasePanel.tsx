// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { useState } from "react";
import type { Releases } from "../types";

function describe(release: Releases["current"]): string {
  if (release.action === "initial") return "the first release";
  if (release.promoted_by === "override") {
    return `promoted against the gate ("${release.decision ?? ""}"): ${release.override_reason ?? ""}`;
  }
  return `promoted because the gate said "${release.decision ?? ""}" against ${release.baseline ?? ""}`;
}

/** The current release, how it got there, and the rollback button. */
export function ReleasePanel({ releases, onRollback }: { releases: Releases; onRollback: () => Promise<void> }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { current, previous, history } = releases;

  async function rollback() {
    setBusy(true);
    setError(null);
    try {
      await onRollback();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="release" aria-labelledby="release-title">
      <h2 id="release-title" tabIndex={-1}>Current release</h2>
      <p>
        <strong className="variant">{current.variant}</strong>, {describe(current)}, at{" "}
        <time dateTime={current.at}>{current.at}</time>.
      </p>
      {previous ? (
        <button type="button" onClick={() => void rollback()} disabled={busy}>
          Roll back to {previous.variant}
        </button>
      ) : (
        <p>There is no previous release to roll back to.</p>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <details>
        <summary>History ({history.length} events)</summary>
        <ol reversed>
          {history.map((event) => (
            <li key={event.id}>
              <time dateTime={event.at}>{event.at}</time>: {event.action} {event.variant}
              {event.promoted_by === "override" && ` (override: ${event.override_reason ?? ""})`}
              {event.action === "rollback" && event.reasons[0] && ` (${event.reasons[0]})`}
            </li>
          ))}
        </ol>
      </details>
    </section>
  );
}
