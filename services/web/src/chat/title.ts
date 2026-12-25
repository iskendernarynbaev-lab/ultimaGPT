const TITLE_LENGTH = 60;

/** Название нового диалога: начало первой непустой строки сообщения. */
export function toTitle(content: string): string {
  const line = content.trim().split("\n")[0]?.trim() ?? "";
  // По символам, а не по кодам: иначе эмодзи на границе разрежется пополам.
  const symbols = [...line];
  if (symbols.length <= TITLE_LENGTH) return line;
  return `${symbols
    .slice(0, TITLE_LENGTH - 1)
    .join("")
    .trimEnd()}…`;
}
