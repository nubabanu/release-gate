// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import type { Decision } from "../types";

const CLASS: Record<Decision, string> = {
  ship: "badge badge-ship",
  hold: "badge badge-hold",
  "cannot tell": "badge badge-unknown",
};

/** The decision as a word. Colour only repeats what the word says. */
export function DecisionBadge({ decision }: { decision: Decision }) {
  return <span className={CLASS[decision]}>{decision}</span>;
}

export function GateDecision({ decision, reasons }: { decision: Decision; reasons: string[] }) {
  return (
    <div className="gate-decision">
      <p>
        Gate decision: <DecisionBadge decision={decision} />
      </p>
      <ul aria-label="Reasons">
        {reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </div>
  );
}
