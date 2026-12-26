/** Те же ограничения, что в api/schemas/message.py. */
export const MAX_FILES = 10;
export const MAX_FILES_BYTES = 1024 * 1024;

/** Файл, который отправят вместе с вопросом. */
export interface TextFile {
  id: string;
  name: string;
  size: number;
  content: string;
}

export type FileProblem = "tooLarge" | "tooMany" | "notText" | "empty";

/** Прочитать файл как текст или назвать причину, по которой он не подходит. */
export async function readTextFile(
  file: File,
): Promise<TextFile | FileProblem> {
  // Размер – до чтения: гигабайтный файл не должен попасть в память.
  if (file.size > MAX_FILES_BYTES) return "tooLarge";
  let content: string;
  try {
    // fatal: картинка или архив дадут ошибку, а не набор случайных символов.
    const decoder = new TextDecoder("utf-8", { fatal: true });
    content = decoder.decode(await file.arrayBuffer());
  } catch {
    return "notText";
  }
  if (content.includes("\0")) return "notText";
  if (!content.trim()) return "empty";
  return { id: crypto.randomUUID(), name: file.name, size: file.size, content };
}

export function totalSize(files: { size: number }[]): number {
  return files.reduce((sum, file) => sum + file.size, 0);
}

// На больших файлах подсветка заметно подвешивает страницу.
const MAX_HIGHLIGHTED = 100_000;

/** Содержимое файла как блок кода Markdown, с языком по расширению. */
export function toCodeBlock(name: string, content: string): string {
  const extension = /\.([a-z0-9]+)$/i.exec(name)?.[1]?.toLowerCase() ?? "";
  const language = content.length > MAX_HIGHLIGHTED ? "" : extension;
  // Ограда длиннее любой внутри файла: иначе он закрыл бы блок раньше времени.
  const longest = (content.match(/`+/g) ?? []).reduce(
    (length, run) => Math.max(length, run.length),
    2,
  );
  const fence = "`".repeat(longest + 1);
  return `${fence}${language}\n${content.replace(/\n$/, "")}\n${fence}`;
}
