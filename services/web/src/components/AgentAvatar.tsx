import type { CSSProperties } from "react";
import { AGENT_COLORS, type AgentColor } from "../agents/colors";

/** Маленький портрет: рисовать шерсть на каждый значок было бы дорого. */
export function AgentAvatar({ color }: { color: AgentColor }) {
  return (
    <span
      className="agent-avatar"
      style={{ "--agent": AGENT_COLORS[color] } as CSSProperties}
      aria-hidden
    >
      <span />
      <span />
    </span>
  );
}
