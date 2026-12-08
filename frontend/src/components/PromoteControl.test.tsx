// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { PromoteControl } from "./PromoteControl";

describe("PromoteControl", () => {
  it("promotes at once when the gate says ship", async () => {
    const onPromote = vi.fn(() => Promise.resolve());
    render(<PromoteControl candidate="q8_0" decision="ship" onPromote={onPromote} />);
    await userEvent.click(screen.getByRole("button", { name: "Promote q8_0" }));
    expect(onPromote).toHaveBeenCalledWith(undefined);
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("asks for a reason when the gate says hold, and sends it", async () => {
    const onPromote = vi.fn(() => Promise.resolve());
    render(<PromoteControl candidate="q4_k_m" decision="hold" onPromote={onPromote} />);
    await userEvent.click(screen.getByRole("button", { name: /against the gate/ }));
    const reason = screen.getByLabelText(/Why should q4_k_m be promoted anyway/);
    expect(reason).toHaveFocus();
    await userEvent.type(reason, "  Memory matters more here.  ");
    await userEvent.click(screen.getByRole("button", { name: "Promote q4_k_m with this reason" }));
    expect(onPromote).toHaveBeenCalledWith("Memory matters more here.");
  });

  it("refuses an empty reason without calling the server", async () => {
    const onPromote = vi.fn(() => Promise.resolve());
    render(<PromoteControl candidate="q5_k_m" decision="cannot tell" onPromote={onPromote} />);
    await userEvent.click(screen.getByRole("button", { name: /against the gate/ }));
    expect(screen.getByLabelText(/The gate says “cannot tell”/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /with this reason/ }));
    expect(onPromote).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Write down why");
  });

  it("can be cancelled from the keyboard", async () => {
    const onPromote = vi.fn(() => Promise.resolve());
    render(<PromoteControl candidate="q4_k_m" decision="hold" onPromote={onPromote} />);
    await userEvent.tab();
    await userEvent.keyboard("{Enter}");
    await userEvent.tab();
    await userEvent.tab();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(onPromote).not.toHaveBeenCalled();
  });

  it("shows the server's refusal", async () => {
    const onPromote = vi.fn(() => Promise.reject(new Error('the gate says "hold" for q4_k_m')));
    render(<PromoteControl candidate="q4_k_m" decision="hold" onPromote={onPromote} />);
    await userEvent.click(screen.getByRole("button", { name: /against the gate/ }));
    await userEvent.type(screen.getByRole("textbox"), "because");
    await userEvent.click(screen.getByRole("button", { name: /with this reason/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent('the gate says "hold"');
  });
});
