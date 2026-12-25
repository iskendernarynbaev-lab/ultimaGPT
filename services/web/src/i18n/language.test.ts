import { beforeEach, expect, test, vi } from "vitest";
import { detect, setLanguage } from "./language";

beforeEach(() => localStorage.clear());

test.each([
  [["ru-RU", "en"], "ru"],
  [["de-DE", "en-GB", "ru"], "en"],
  [["de-DE", "fr"], "en"],
])("browser languages %j give %s", (languages, expected) => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(languages);

  expect(detect()).toBe(expected);
});

test("chosen language wins over the browser", () => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(["en"]);

  setLanguage("ru");

  expect(detect()).toBe("ru");
});
