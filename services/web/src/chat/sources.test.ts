import { expect, test } from "vitest";
import type { Message, ToolCall } from "../api/types";
import { findSources } from "./sources";

const URL_1 = "https://team.atlassian.net/wiki/pages/1";
const page = (title: string, url: string) => ({ title, url, content: "…" });

function message(
  content: string,
  output: unknown,
  call: Partial<ToolCall> = {},
) {
  return {
    role: "assistant",
    content,
    tool_calls: [
      {
        id: "1",
        name: "search_documents",
        input: {},
        output: typeof output === "string" ? output : JSON.stringify(output),
        is_error: false,
        ...call,
      },
    ],
  } as unknown as Message;
}

const RESULTS = {
  results: [
    page("Отпуска", URL_1),
    page("Отпуска", URL_1),
    page("Дежурства", `${URL_1}2`),
  ],
};

test("cited pages are shown once", () => {
  const sources = findSources(
    message(`28 дней: [Отпуска](${URL_1}).`, RESULTS),
  );

  expect(sources?.cited).toBe(true);
  expect(sources?.pages.map(({ title }) => title)).toEqual(["Отпуска"]);
});

test("best pages are shown when none is cited", () => {
  const results = ["a", "b", "c", "d"].map((id) => page(id, `${URL_1}/${id}`));

  const sources = findSources(message("28 дней.", { results }));

  expect(sources?.cited).toBe(false);
  expect(sources?.pages.map(({ title }) => title)).toEqual(["a", "b", "c"]);
});

test("unsafe addresses and broken results give no links", () => {
  const unsafe = { results: [page("x", "javascript:alert(1)")] };

  expect(findSources(message("", unsafe))).toBeNull();
  expect(findSources(message("", "not json"))).toBeNull();
  expect(findSources(message("", { note: "Nothing found" }))).toBeNull();
  expect(findSources(message("", RESULTS, { is_error: true }))).toBeNull();
  expect(findSources(message("", RESULTS, { name: "other" }))).toBeNull();
});
