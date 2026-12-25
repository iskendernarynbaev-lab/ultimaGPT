import { Check, LoaderCircle, TriangleAlert, Wrench } from "lucide-react";
import type { ToolCall } from "../api/types";
import { useTexts } from "../i18n/language";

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
  return (
    <details className="tool">
      <summary>
        <Wrench size={14} aria-hidden />
        <span>{labels[call.name] ?? call.name}</span>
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
        <dt>{t.tool.input}</dt>
        <dd>
          <pre>{JSON.stringify(call.input, null, 2)}</pre>
        </dd>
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
