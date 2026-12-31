import { Check, LoaderCircle, TriangleAlert, Wrench } from "lucide-react";
import type { ToolCall } from "../api/types";
import { useTexts } from "../i18n/language";
import { ApprovalCard } from "./ApprovalCard";
import { Diff } from "./Diff";

export function ToolCallView({
  call,
  running,
}: {
  call: ToolCall;
  running: boolean;
}) {
  const t = useTexts();
  const labels: Record<string, string> = t.tools;
  const waiting = call.output === null;
  const path = findPath(call.input);
  if (running && call.approval_id && call.preview !== null) {
    return (
      <ApprovalCard
        key={call.approval_id}
        id={call.approval_id}
        preview={call.preview}
      />
    );
  }
  return (
    <details className="tool">
      <summary>
        <Wrench size={14} aria-hidden />
        <span>{labels[call.name] ?? call.name}</span>
        {path && <span className="tool-path">{path}</span>}
        {waiting && running ? (
          <LoaderCircle
            size={14}
            className="spin"
            aria-label={t.tool.running}
          />
        ) : waiting || call.is_error ? (
          <TriangleAlert
            size={14}
            className="tool-failed"
            aria-label={waiting ? t.tool.interrupted : t.tool.failed}
          />
        ) : (
          <Check size={14} className="tool-done" aria-label={t.tool.done} />
        )}
      </summary>
      <dl>
        {call.preview === null ? (
          <>
            <dt>{t.tool.input}</dt>
            <dd>
              <pre>{JSON.stringify(call.input, null, 2)}</pre>
            </dd>
          </>
        ) : (
          <>
            <dt>{t.tool.change}</dt>
            <dd>
              <Diff text={call.preview} />
            </dd>
          </>
        )}
        {call.output !== null && (
          <>
            <dt>{t.tool.output}</dt>
            <dd>
              <pre>{call.output}</pre>
            </dd>
          </>
        )}
      </dl>
    </details>
  );
}

/** Вход пишет модель, поэтому там может быть что угодно. */
function findPath(input: unknown): string | undefined {
  if (typeof input !== "object" || input === null) return undefined;
  const path = "path" in input ? input.path : undefined;
  return typeof path === "string" && path !== "." ? path : undefined;
}
