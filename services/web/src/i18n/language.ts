import { useSyncExternalStore } from "react";
import { en } from "./en";
import { ru, type Texts } from "./ru";

const STORAGE_KEY = "ultima.language";

export type Language = "ru" | "en";

const TEXTS: Record<Language, Texts> = { ru, en };

export const LANGUAGES: { code: Language; name: string }[] = [
  { code: "ru", name: "Русский" },
  { code: "en", name: "English" },
];

const listeners = new Set<() => void>();
let current = detect();
document.documentElement.lang = current;

// Язык, выбранный в другой вкладке.
window.addEventListener("storage", (event) => {
  if (event.key === STORAGE_KEY && isLanguage(event.newValue)) {
    apply(event.newValue);
  }
});

export function setLanguage(language: Language): void {
  localStorage.setItem(STORAGE_KEY, language);
  apply(language);
}

export function useLanguage(): Language {
  return useSyncExternalStore(subscribe, () => current);
}

/** Тексты на выбранном языке. Компонент обновится, когда язык сменят. */
export function useTexts(): Texts {
  return TEXTS[useLanguage()];
}

/** Сохранённый выбор, иначе первый подходящий язык браузера, иначе английский. */
export function detect(): Language {
  const stored = localStorage.getItem(STORAGE_KEY);
  if (isLanguage(stored)) return stored;
  const preferred = navigator.languages.map((tag) => tag.split("-")[0]);
  return preferred.find(isLanguage) ?? "en";
}

function isLanguage(value: string | null | undefined): value is Language {
  return LANGUAGES.some(({ code }) => code === value);
}

function apply(language: Language): void {
  current = language;
  // По этому атрибуту браузер выбирает голос диктора и предлагает перевод.
  document.documentElement.lang = language;
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
