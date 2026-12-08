// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

// The shape of every answer of the API. They mirror the Pydantic models in release_gate/api.py.

export type Decision = "ship" | "hold" | "cannot tell";

export interface Candidate {
  name: string;
  file_size_bytes: number;
  peak_memory_bytes: number;
  tokens_per_second: number;
  seconds_per_question: number;
  speed_run_questions: number;
  correct: number;
  total: number;
  accuracy: number;
  accuracy_low: number;
  accuracy_high: number;
}

export interface Answer {
  sql: string;
  correct: boolean;
  note: string;
}

export interface LostQuestion {
  index: number;
  db_id: string;
  baseline: Answer;
  candidate: Answer;
}

export interface Comparison {
  baseline: string;
  candidate: string;
  total: number;
  lost: number;
  gained: number;
  net_change_points: number;
  p_value: number;
  significance_level: number;
  detectable_net_loss: number | null;
  detectable_net_loss_points: number | null;
  lost_questions: LostQuestion[];
}

export interface Policy {
  max_accuracy_loss_points: number;
  min_speedup: number;
  max_peak_memory_gb: number;
  significance_level: number;
}

export interface Check {
  name: "accuracy" | "speed" | "memory";
  decision: Decision;
  reason: string;
}

export interface GateResult {
  baseline: string;
  candidate: string;
  decision: Decision;
  /** Additional exact decision. It does not replace `decision`. */
  non_inferiority?: "non-inferior" | "inferior" | "inconclusive";
  reasons: string[];
  checks: Check[];
}

export interface Release {
  id: number;
  action: "initial" | "promote" | "rollback";
  variant: string;
  at: string;
  promoted_by: string;
  decision: string | null;
  baseline: string | null;
  reasons: string[];
  override_reason: string | null;
}

export interface Releases {
  current: Release;
  previous: Release | null;
  history: Release[];
}

export interface ErrorAnswer {
  detail: string;
}
