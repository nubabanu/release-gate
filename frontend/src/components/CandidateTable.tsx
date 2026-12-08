// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { gigabytes, percent, points, pValue } from "../format";
import type { Candidate, Comparison, GateResult } from "../types";
import { DecisionBadge } from "./DecisionBadge";

interface Props {
  baseline: Candidate;
  candidates: Candidate[];
  comparisons: Record<string, Comparison>;
  gates: Record<string, GateResult>;
  selected: string | null;
  onSelect: (name: string) => void;
}

function Measurements({ row }: { row: Candidate }) {
  return (
    <>
      <td>{gigabytes(row.file_size_bytes)}</td>
      <td>{gigabytes(row.peak_memory_bytes)}</td>
      <td>{row.tokens_per_second.toFixed(1)}</td>
      <td>
        {row.correct}/{row.total} = {percent(row.accuracy)}
        <br />
        <small>
          ({percent(row.accuracy_low)} to {percent(row.accuracy_high)})
        </small>
      </td>
    </>
  );
}

/** Every candidate against the current release. The variant name is a button that opens its details. */
export function CandidateTable({ baseline, candidates, comparisons, gates, selected, onSelect }: Props) {
  return (
    <table className="candidates">
      <caption>Candidates against the current release, {baseline.name}</caption>
      <thead>
        <tr>
          <th scope="col">Variant</th>
          <th scope="col">File size</th>
          <th scope="col">Peak memory</th>
          <th scope="col">Tokens per second</th>
          <th scope="col">Execution accuracy (95 % interval)</th>
          <th scope="col">Lost / gained</th>
          <th scope="col">Sign test p</th>
          <th scope="col">Gate</th>
        </tr>
      </thead>
      <tbody>
        <tr className="baseline-row">
          <th scope="row">{baseline.name} (current)</th>
          <Measurements row={baseline} />
          <td colSpan={3}>baseline</td>
        </tr>
        {candidates.map((row) => {
          const comparison = comparisons[row.name];
          const gate = gates[row.name];
          return (
            <tr key={row.name} className={selected === row.name ? "selected" : undefined}>
              <th scope="row">
                <button
                  type="button"
                  className="link"
                  aria-pressed={selected === row.name}
                  onClick={() => onSelect(row.name)}
                >
                  {row.name}
                </button>
              </th>
              <Measurements row={row} />
              <td>
                {comparison ? (
                  <>
                    {comparison.lost} / {comparison.gained}
                    <br />
                    <small>{points(comparison.net_change_points)}</small>
                  </>
                ) : (
                  "…"
                )}
              </td>
              <td>{comparison ? pValue(comparison.p_value) : "…"}</td>
              <td>{gate ? <DecisionBadge decision={gate.decision} /> : "…"}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
