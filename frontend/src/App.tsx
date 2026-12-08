// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { useCallback, useEffect, useRef, useState } from "react";
import { api as defaultApi, type Api } from "./api";
import { CandidateTable } from "./components/CandidateTable";
import { GateDecision } from "./components/DecisionBadge";
import { LostQuestions } from "./components/LostQuestions";
import { PolicyPanel } from "./components/PolicyPanel";
import { PromoteControl } from "./components/PromoteControl";
import { ReleasePanel } from "./components/ReleasePanel";
import type { Candidate, Comparison, GateResult, Policy, Releases } from "./types";

export const DEFAULT_POLICY: Policy = {
  max_accuracy_loss_points: 1,
  min_speedup: 1.2,
  max_peak_memory_gb: 4,
  significance_level: 0.05,
};

function message(failure: unknown): string {
  return failure instanceof Error ? failure.message : String(failure);
}

export function App({ client = defaultApi }: { client?: Api }) {
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [releases, setReleases] = useState<Releases | null>(null);
  const [policy, setPolicy] = useState<Policy>(DEFAULT_POLICY);
  const [comparisons, setComparisons] = useState<Record<string, Comparison>>({});
  const [gates, setGates] = useState<Record<string, GateResult>>({});
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const lostHeading = useRef<HTMLHeadingElement>(null);

  // After a promotion or rollback the clicked control is gone; put the focus on the release it led to.
  const focusRelease = useRef(false);
  useEffect(() => {
    if (focusRelease.current) {
      focusRelease.current = false;
      document.getElementById("release-title")?.focus();
    }
  }, [releases]);

  // Move the keyboard focus to the lost questions when a candidate is chosen.
  useEffect(() => {
    if (selected) lostHeading.current?.focus();
  }, [selected]);

  useEffect(() => {
    Promise.all([client.candidates(), client.releases()])
      .then(([loadedCandidates, loadedReleases]) => {
        setCandidates(loadedCandidates);
        setReleases(loadedReleases);
      })
      .catch((failure: unknown) => setError(message(failure)));
  }, [client]);

  const current = releases?.current.variant ?? null;

  useEffect(() => {
    if (candidates === null || current === null) return;
    let stale = false;
    const others = candidates.filter((c) => c.name !== current);
    Promise.all(
      others.map((c) =>
        Promise.all([
          client.compare(current, c.name, policy.significance_level),
          client.gate(current, c.name, policy),
        ]),
      ),
    )
      .then((answers) => {
        if (stale) return;
        setComparisons(Object.fromEntries(answers.map(([comparison]) => [comparison.candidate, comparison])));
        setGates(Object.fromEntries(answers.map(([, gate]) => [gate.candidate, gate])));
        setError(null);
      })
      .catch((failure: unknown) => {
        if (!stale) setError(message(failure));
      });
    return () => {
      stale = true;
    };
  }, [client, candidates, current, policy]);

  const promote = useCallback(
    async (variant: string, overrideReason?: string) => {
      const next = await client.promote(variant, policy, overrideReason);
      focusRelease.current = true;
      setReleases(next);
      setSelected(null);
    },
    [client, policy],
  );

  const rollback = useCallback(async () => {
    const next = await client.rollback();
    focusRelease.current = true;
    setReleases(next);
    setSelected(null);
  }, [client]);

  if (error && (candidates === null || releases === null)) {
    return (
      <main>
        <h1>release-gate</h1>
        <p role="alert" className="error">
          Could not load the data: {error}
        </p>
      </main>
    );
  }
  if (candidates === null || releases === null || current === null) {
    return (
      <main>
        <h1>release-gate</h1>
        <p aria-live="polite">Loading…</p>
      </main>
    );
  }

  const baseline = candidates.find((c) => c.name === current);
  const others = candidates.filter((c) => c.name !== current);
  const selectedComparison = selected ? comparisons[selected] : undefined;

  return (
    <main>
      <h1>release-gate</h1>
      <p className="lead">May a candidate replace the current release, and if not, why?</p>

      <ReleasePanel releases={releases} onRollback={rollback} />

      <section aria-labelledby="candidates-title">
        <h2 id="candidates-title">Candidates</h2>
        {baseline && (
          <div className="table-scroll">
            <CandidateTable
              baseline={baseline}
              candidates={others}
              comparisons={comparisons}
              gates={gates}
              selected={selected}
              onSelect={setSelected}
            />
          </div>
        )}
        <p className="source">
          Size, memory and speed: one run with {baseline?.speed_run_questions ?? "?"} questions on one machine.
          Accuracy and lost / gained: all {baseline?.total ?? "?"} questions. Lost / gained count questions that
          change outcome against {current}; p is the exact two-sided sign test on them.
        </p>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </section>

      <PolicyPanel policy={policy} onApply={setPolicy} />

      <section aria-labelledby="decisions-title">
        <h2 id="decisions-title">Decisions</h2>
        {others.map((candidate) => {
          const gate = gates[candidate.name];
          return (
            <article key={candidate.name} className="decision" aria-labelledby={`decision-${candidate.name}`}>
              <h3 id={`decision-${candidate.name}`}>
                {candidate.name} instead of {current}
              </h3>
              {gate ? (
                <>
                  <GateDecision decision={gate.decision} reasons={gate.reasons} />
                  <div className="actions">
                    <button type="button" onClick={() => setSelected(candidate.name)}>
                      Show the questions {candidate.name} lost
                    </button>
                    <PromoteControl
                      candidate={candidate.name}
                      decision={gate.decision}
                      onPromote={(reason) => promote(candidate.name, reason)}
                    />
                  </div>
                </>
              ) : (
                <p>Waiting for the gate…</p>
              )}
            </article>
          );
        })}
      </section>

      {selected && selectedComparison && (
        <section aria-labelledby="lost-title" className="lost-section">
          <h2 id="lost-title" tabIndex={-1} ref={lostHeading}>
            Questions {selected} lost against {current}
          </h2>
          <LostQuestions comparison={selectedComparison} />
        </section>
      )}
    </main>
  );
}
