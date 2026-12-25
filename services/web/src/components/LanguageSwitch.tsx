import {
  LANGUAGES,
  setLanguage,
  useLanguage,
  useTexts,
} from "../i18n/language";

export function LanguageSwitch() {
  const language = useLanguage();
  const t = useTexts();
  return (
    <fieldset className="language" aria-label={t.language}>
      {LANGUAGES.map(({ code, name }) => (
        <button
          key={code}
          type="button"
          title={name}
          lang={code}
          aria-pressed={code === language}
          onClick={() => setLanguage(code)}
        >
          {code.toUpperCase()}
        </button>
      ))}
    </fieldset>
  );
}
