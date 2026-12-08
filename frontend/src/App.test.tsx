// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { App } from "./App";
import type { Api } from "./api";
import type { Releases } from "./types";
import { CANDIDATES, comparison, gate, releases } from "./test/fixtures";

function fakeClient(start: Releases = releases("f16", null)) {
  const client = {
    candidates: vi.fn(() => Promise.resolve(CANDIDATES)),
    releases: vi.fn(() => Promise.resolve(start)),
    compare: vi.fn((_: string, candidate: string) =>
      Promise.resolve(candidate === "q8_0" ? comparison("q8_0", 6, 5, 1) : comparison("q4_k_m", 59, 26, 0.000447)),
    ),
    gate: vi.fn((_: string, candidate: string) =>
      Promise.resolve(candidate === "q8_0" ? gate("q8_0", "ship") : gate("q4_k_m", "hold")),
    ),
    promote: vi.fn(() => Promise.resolve(releases("q8_0", "f16"))),
    rollback: vi.fn(() => Promise.resolve(releases("f16", null))),
  } satisfies Api;
  return client;
}

describe("App", () => {
  it("shows every candidate against the current release with its decision and reasons", async () => {
    render(<App client={fakeClient()} />);
    const table = await screen.findByRole("table", { name: /against the current release, f16/ });
    const q4 = within(table).getByRole("row", { name: /q4_k_m/ });
    expect(await within(q4).findByText("hold")).toBeInTheDocument();
    expect(within(q4).getByText("59 / 26", { exact: false })).toBeInTheDocument();
    expect(within(q4).getByText("0.00045")).toBeInTheDocument();
    const decision = screen.getByRole("article", { name: "q4_k_m instead of f16" });
    expect(within(decision).getByText("accuracy reason for q4_k_m")).toBeInTheDocument();
  });

  it("opens the lost questions of a candidate and moves the focus there", async () => {
    render(<App client={fakeClient()} />);
    await screen.findAllByText("hold");
    await userEvent.click(screen.getByRole("button", { name: "q4_k_m" }));
    const heading = screen.getByRole("heading", { name: "Questions q4_k_m lost against f16" });
    expect(heading).toHaveFocus();
    expect(screen.getByText("SELECT count(name) FROM concert")).toBeInTheDocument();
  });

  it("sends the new policy to the gate", async () => {
    const client = fakeClient();
    render(<App client={client} />);
    await screen.findAllByText("hold");
    const loss = screen.getByLabelText("Largest accepted accuracy loss (points)");
    await userEvent.clear(loss);
    await userEvent.type(loss, "5");
    await userEvent.click(screen.getByRole("button", { name: "Apply policy" }));
    await waitFor(() =>
      expect(client.gate).toHaveBeenLastCalledWith(
        "f16",
        expect.any(String),
        expect.objectContaining({ max_accuracy_loss_points: 5 }),
      ),
    );
  });

  it("promotes a shipping candidate and then offers a rollback", async () => {
    const client = fakeClient();
    render(<App client={client} />);
    await userEvent.click(await screen.findByRole("button", { name: "Promote q8_0" }));
    expect(client.promote).toHaveBeenCalledWith("q8_0", expect.any(Object), undefined);
    expect(await screen.findByRole("heading", { name: "Current release" })).toHaveFocus();
    await userEvent.click(await screen.findByRole("button", { name: "Roll back to f16" }));
    expect(client.rollback).toHaveBeenCalled();
    expect(await screen.findByText("There is no previous release to roll back to.")).toBeInTheDocument();
  });

  it("says what went wrong when the API cannot be reached", async () => {
    const client = fakeClient();
    client.candidates.mockImplementation(() => Promise.reject(new Error("network down")));
    render(<App client={client} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("network down");
  });
});
