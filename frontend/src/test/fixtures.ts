// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

// Small, made-up answers in the shapes of ./types, close to the real data.
import type { Candidate, Comparison, GateResult, Policy, Releases } from "../types";

export function candidate(name: string, correct: number, tokensPerSecond: number): Candidate {
  return {
    name,
    file_size_bytes: 1_000_000_000,
    peak_memory_bytes: 2_000_000_000,
    tokens_per_second: tokensPerSecond,
    seconds_per_question: 3,
    speed_run_questions: 200,
    correct,
    total: 1034,
    accuracy: correct / 1034,
    accuracy_low: correct / 1034 - 0.03,
    accuracy_high: correct / 1034 + 0.03,
  };
}

export const CANDIDATES: Candidate[] = [
  candidate("f16", 647, 7.9),
  candidate("q8_0", 646, 12.6),
  candidate("q4_k_m", 614, 20.4),
];

export function comparison(name: string, lost: number, gained: number, p: number): Comparison {
  return {
    baseline: "f16",
    candidate: name,
    total: 1034,
    lost,
    gained,
    net_change_points: (100 * (gained - lost)) / 1034,
    p_value: p,
    significance_level: 0.05,
    detectable_net_loss: 9,
    detectable_net_loss_points: 0.87,
    lost_questions: [
      {
        index: 17,
        db_id: "concert_singer",
        baseline: { sql: "SELECT count(*) FROM singer", correct: true, note: "" },
        candidate: { sql: "SELECT count(name) FROM concert", correct: false, note: "returned other rows" },
      },
    ],
  };
}

export function gate(name: string, decision: GateResult["decision"]): GateResult {
  return {
    baseline: "f16",
    candidate: name,
    decision,
    reasons: [`accuracy reason for ${name}`, `speed reason for ${name}`, `memory reason for ${name}`],
    checks: [],
  };
}

export function releases(current: string, previous: string | null): Releases {
  const first = {
    id: 1,
    action: "initial" as const,
    variant: previous ?? current,
    at: "2026-11-25T10:00:00+00:00",
    promoted_by: "initial release",
    decision: null,
    baseline: null,
    reasons: [],
    override_reason: null,
  };
  if (previous === null) return { current: first, previous: null, history: [first] };
  const second = {
    ...first,
    id: 2,
    action: "promote" as const,
    variant: current,
    promoted_by: "gate",
    decision: "ship",
    baseline: previous,
  };
  return { current: second, previous: first, history: [second, first] };
}

export const POLICY: Policy = {
  max_accuracy_loss_points: 1,
  min_speedup: 1.2,
  max_peak_memory_gb: 4,
  significance_level: 0.05,
};
