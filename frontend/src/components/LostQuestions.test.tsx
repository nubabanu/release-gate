// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { render, screen, within } from "@testing-library/react";
import { LostQuestions } from "./LostQuestions";
import { comparison } from "../test/fixtures";

describe("LostQuestions", () => {
  it("shows both answers side by side", () => {
    render(<LostQuestions comparison={comparison("q4_k_m", 59, 26, 0.000447)} />);
    const table = screen.getByRole("table", { name: /questions f16 answered correctly and q4_k_m did not/ });
    expect(within(table).getByRole("columnheader", { name: "f16 (correct)" })).toBeInTheDocument();
    expect(within(table).getByRole("columnheader", { name: "q4_k_m (wrong)" })).toBeInTheDocument();
    const row = within(table).getByRole("row", { name: /17/ });
    const cells = within(row).getAllByRole("cell");
    expect(cells.map((cell) => cell.textContent)).toEqual([
      "concert_singer",
      "SELECT count(*) FROM singer",
      "SELECT count(name) FROM concertreturned other rows",
    ]);
  });

  it("says so when nothing was lost", () => {
    render(<LostQuestions comparison={{ ...comparison("q8_0", 0, 3, 0.25), lost: 0, lost_questions: [] }} />);
    expect(screen.getByText("q8_0 lost no question that f16 answered correctly.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
