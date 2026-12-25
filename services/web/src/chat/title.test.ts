import { expect, test } from "vitest";
import { toTitle } from "./title";

test.each([
  ["  Привет\nкак дела", "Привет"],
  ["а".repeat(60), "а".repeat(60)],
  ["а".repeat(61), `${"а".repeat(59)}…`],
  ["😀".repeat(61), `${"😀".repeat(59)}…`],
])("title of %j", (content, title) => {
  expect(toTitle(content)).toBe(title);
});
