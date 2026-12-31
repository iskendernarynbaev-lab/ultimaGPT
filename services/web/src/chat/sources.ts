import type { Message } from "../api/types";

export interface SourcePage {
  title: string;
  url: string;
}

/** Результаты идут от лучших к худшим, дальние чаще всего не по теме. */
const MAX_UNCITED = 3;

/** Страницы, на которых основан ответ. */
export interface AnswerSources {
  /** false: модель не сослалась ни на одну, показаны лучшие из найденных. */
  cited: boolean;
  pages: SourcePage[];
}

/** Собрать ссылки из результатов поиска по документам. */
export function findSources(message: Message): AnswerSources | null {
  const pages = new Map<string, SourcePage>();
  for (const call of message.tool_calls) {
    if (call.name !== "search_documents" || !call.output || call.is_error) {
      continue;
    }
    for (const page of readPages(call.output)) pages.set(page.url, page);
  }
  if (pages.size === 0) return null;
  const found = [...pages.values()];
  const cited = found.filter(({ url }) => isCited(message.content, url));
  return cited.length > 0
    ? { cited: true, pages: cited }
    : { cited: false, pages: found.slice(0, MAX_UNCITED) };
}

/** Адрес целиком: «…/pages/1» не должен совпасть с «…/pages/12». */
function isCited(content: string, url: string): boolean {
  return content
    .split(url)
    .slice(1)
    .some((rest) => !/^[\w/-]/.test(rest));
}

function readPages(output: string): SourcePage[] {
  let parsed: unknown;
  try {
    parsed = JSON.parse(output);
  } catch {
    return [];
  }
  if (typeof parsed !== "object" || parsed === null) return [];
  if (!("results" in parsed) || !Array.isArray(parsed.results)) return [];
  return parsed.results.filter(isPage);
}

function isPage(value: unknown): value is SourcePage {
  if (typeof value !== "object" || value === null) return false;
  return (
    "title" in value &&
    typeof value.title === "string" &&
    "url" in value &&
    typeof value.url === "string" &&
    // Адрес пришёл извне: javascript: и подобное ссылкой не станет.
    value.url.startsWith("https://")
  );
}
