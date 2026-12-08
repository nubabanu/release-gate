// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

export const gigabytes = (bytes: number): string => `${(bytes / 1e9).toFixed(2)} GB`;

export const percent = (share: number): string => `${(share * 100).toFixed(1)} %`;

/** Three decimals, or two significant digits for small values, as in the benchmark's README. */
export const pValue = (p: number): string => (p >= 0.001 ? p.toFixed(3) : p.toPrecision(2));

export const points = (value: number): string => `${value > 0 ? "+" : ""}${value.toFixed(1)} points`;
