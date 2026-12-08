// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import type { Candidate, Comparison, GateResult, Policy, Releases } from "./types";

/** An answer of the API with a status other than 2xx. `message` is the API's own explanation. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailOf(body: unknown): string | null {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const { detail } = body as { detail: unknown };
    if (typeof detail === "string") return detail;
  }
  return null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", Accept: "application/json" },
  });
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, detailOf(body) ?? `request failed with status ${response.status}`);
  }
  // The server validates every answer against the same shapes as ./types.
  return body as T;
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method: "POST", body: body === undefined ? null : JSON.stringify(body) });
}

export const api = {
  candidates: () => request<Candidate[]>("/api/candidates"),
  compare: (baseline: string, candidate: string, level: number) =>
    request<Comparison>(
      `/api/compare?${new URLSearchParams({ baseline, candidate, level: String(level) }).toString()}`,
    ),
  gate: (baseline: string, candidate: string, policy: Policy) =>
    post<GateResult>("/api/gate", { baseline, candidate, policy }),
  releases: () => request<Releases>("/api/releases"),
  promote: (variant: string, policy: Policy, overrideReason?: string) =>
    post<Releases>("/api/releases/promote", {
      variant,
      policy,
      ...(overrideReason === undefined ? {} : { override_reason: overrideReason }),
    }),
  rollback: () => post<Releases>("/api/releases/rollback"),
};

export type Api = typeof api;
