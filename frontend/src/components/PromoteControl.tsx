// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { useState, type FormEvent } from "react";
import type { Decision } from "../types";

interface Props {
  candidate: string;
  decision: Decision;
  /** Resolves when the promotion is recorded; rejects with the server's explanation. */
  onPromote: (overrideReason?: string) => Promise<void>;
}

/**
 * Promote a candidate. When the gate says "ship" one click is enough. Otherwise the
 * button opens a form that asks for the reason to override the gate; the reason is
 * stored in the release history.
 */
export function PromoteControl({ candidate, decision, onPromote }: Props) {
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(overrideReason?: string) {
    setBusy(true);
    setError(null);
    try {
      await onPromote(overrideReason);
      setAsking(false);
      setReason("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setBusy(false);
    }
  }

  function submitOverride(event: FormEvent) {
    event.preventDefault();
    if (reason.trim() === "") {
      setError("Write down why you promote against the gate.");
      return;
    }
    void run(reason.trim());
  }

  return (
    <div className="promote">
      {decision === "ship" ? (
        <button type="button" onClick={() => void run()} disabled={busy}>
          Promote {candidate}
        </button>
      ) : asking ? (
        <form onSubmit={submitOverride} noValidate>
          <label htmlFor={`override-reason-${candidate}`}>
            The gate says “{decision}”. Why should {candidate} be promoted anyway?
          </label>
          <textarea
            id={`override-reason-${candidate}`}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            rows={3}
            required
            autoFocus
          />
          <div className="actions">
            <button type="submit" disabled={busy}>
              Promote {candidate} with this reason
            </button>
            <button
              type="button"
              onClick={() => {
                setAsking(false);
                setError(null);
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <button type="button" onClick={() => setAsking(true)}>
          Promote {candidate} against the gate…
        </button>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </div>
  );
}
