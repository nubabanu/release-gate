// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { useState, type FormEvent } from "react";
import type { Policy } from "../types";

interface Field {
  key: keyof Policy;
  label: string;
  hint: string;
  min: string;
  max?: string;
}

const FIELDS: Field[] = [
  {
    key: "max_accuracy_loss_points",
    label: "Largest accepted accuracy loss (points)",
    hint: "1 means one percentage point of execution accuracy.",
    min: "0",
    max: "100",
  },
  {
    key: "min_speedup",
    label: "Smallest accepted speed-up (times)",
    hint: "Tokens per second of the candidate divided by those of the current release.",
    min: "0.1",
  },
  {
    key: "max_peak_memory_gb",
    label: "Largest accepted peak memory (GB)",
    hint: "Peak memory of the candidate.",
    min: "0.1",
  },
  {
    key: "significance_level",
    label: "Significance level",
    hint: "A sign test p-value below this counts as a shown difference.",
    min: "0.001",
    max: "0.5",
  },
];

/** The release policy. Changes take effect when the form is submitted. */
export function PolicyPanel({ policy, onApply }: { policy: Policy; onApply: (policy: Policy) => void }) {
  const [draft, setDraft] = useState<Record<keyof Policy, string>>({
    max_accuracy_loss_points: String(policy.max_accuracy_loss_points),
    min_speedup: String(policy.min_speedup),
    max_peak_memory_gb: String(policy.max_peak_memory_gb),
    significance_level: String(policy.significance_level),
  });
  const [error, setError] = useState<string | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    const values = Object.fromEntries(FIELDS.map((f) => [f.key, Number(draft[f.key])])) as Record<
      keyof Policy,
      number
    >;
    const bad = FIELDS.find((f) => draft[f.key].trim() === "" || !Number.isFinite(values[f.key]));
    if (bad) {
      setError(`${bad.label} must be a number.`);
      return;
    }
    setError(null);
    onApply(values);
  }

  return (
    <form className="policy" onSubmit={submit} aria-labelledby="policy-title">
      <h2 id="policy-title">Release policy</h2>
      <div className="fields">
        {FIELDS.map((field) => (
          <div key={field.key} className="field">
            <label htmlFor={field.key}>{field.label}</label>
            <input
              id={field.key}
              type="number"
              inputMode="decimal"
              step="any"
              min={field.min}
              max={field.max}
              value={draft[field.key]}
              aria-describedby={`${field.key}-hint`}
              onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
            />
            <small id={`${field.key}-hint`}>{field.hint}</small>
          </div>
        ))}
      </div>
      <button type="submit">Apply policy</button>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </form>
  );
}
