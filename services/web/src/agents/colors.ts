import type { Color } from "./fur";

export const AGENT_COLORS = {
  violet: "#6a4cff",
  sky: "#2f9bff",
  mint: "#1fc99a",
  amber: "#ff9d2e",
  rose: "#ff4f86",
} as const;

export type AgentColor = keyof typeof AGENT_COLORS;

export const COLOR_NAMES = Object.keys(AGENT_COLORS) as AgentColor[];

/** Доли от 0 до 1: так цвет принимает видеокарта. */
export function toRgb(name: AgentColor): Color {
  const value = Number.parseInt(AGENT_COLORS[name].slice(1), 16);
  return [(value >> 16) / 255, ((value >> 8) & 255) / 255, (value & 255) / 255];
}
