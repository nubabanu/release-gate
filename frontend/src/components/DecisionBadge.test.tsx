// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { render, screen } from "@testing-library/react";
import { DecisionBadge, GateDecision } from "./DecisionBadge";
import type { Decision } from "../types";

describe("DecisionBadge", () => {
  it.each<[Decision, string]>([
    ["ship", "badge-ship"],
    ["hold", "badge-hold"],
    ["cannot tell", "badge-unknown"],
  ])("shows %s as a word, not only as a colour", (decision, className) => {
    render(<DecisionBadge decision={decision} />);
    const badge = screen.getByText(decision);
    expect(badge).toHaveClass("badge", className);
  });
});

describe("GateDecision", () => {
  it("lists every reason", () => {
    render(<GateDecision decision="hold" reasons={["It loses 33 questions.", "It is fast enough."]} />);
    expect(screen.getByText("hold")).toBeInTheDocument();
    const items = screen.getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toEqual(["It loses 33 questions.", "It is fast enough."]);
  });
});
