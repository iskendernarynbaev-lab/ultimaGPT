import { type ModelChoice, needsKey, useModels } from "../chat/models";
import { useTexts } from "../i18n/language";

interface Props extends ModelChoice {
  /** Что может не поместиться в память модели: диалог или сам вопрос. */
  overflow: "tooLong" | "tooLarge" | null;
  /** Модель задана агентом: другую выбирают в его настройках. */
  ofAgent: boolean;
}

/** Почему нельзя отправить сообщение или что учесть перед отправкой. */
export function ModelNote({ model, choose, overflow, ofAgent }: Props) {
  const t = useTexts();
  const { catalog, error, reload, connect } = useModels();

  if (!catalog) {
    if (!error) return null;
    return (
      <p className="model-note" role="alert">
        {t.models.loadFailed}{" "}
        <button type="button" onClick={() => void reload()}>
          {t.retry}
        </button>
      </p>
    );
  }
  if (!model) {
    const text = ofAgent ? t.agents.modelGone : t.models.gone;
    return <p className="model-note">{text}</p>;
  }
  const { id, name, key } = model;
  if (key && needsKey(model)) {
    return (
      <p className="model-note">
        {t.models.needsKey(name)}{" "}
        <button
          type="button"
          onClick={() => connect(key.provider, () => choose(id))}
        >
          {t.models.connect}
        </button>
      </p>
    );
  }
  return overflow ? (
    <p className="model-note">{t.models[overflow](name)}</p>
  ) : null;
}
