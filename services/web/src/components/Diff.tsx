/** Изменение файла в формате unified diff. */
export function Diff({ text }: { text: string }) {
  const lines = text.replace(/\n$/, "").split("\n");
  // Заголовок – только до первого @@: дальше «---» может быть текстом файла.
  const start = lines.findIndex((line) => line.startsWith("@@"));
  return (
    <pre className="diff">
      {lines.map((line, index) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: строки не переставляются
        <span key={index} className={classOf(line, index <= start)}>
          {line || " "}
        </span>
      ))}
    </pre>
  );
}

function classOf(line: string, header: boolean): string | undefined {
  if (header || line.startsWith("@@")) return "diff-note";
  if (line.startsWith("+")) return "diff-added";
  if (line.startsWith("-")) return "diff-removed";
  return undefined;
}
