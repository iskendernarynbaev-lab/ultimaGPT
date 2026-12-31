import { createContext, use, useState } from "react";
import type { Model, ModelCatalog, Provider } from "../api/types";
import type { ErrorKey } from "../i18n/ru";

const STORAGE_KEY = "ultima.model";
// В среднем для кода и русского текста. Точный расход знает только провайдер.
const CHARS_PER_TOKEN = 3;
const SAFE_SHARE = 0.8;

export interface Models {
  catalog: ModelCatalog | null;
  error: ErrorKey | null;
  reload: () => Promise<void>;
  /** Открыть окно ключа. onConnected вызывается, когда ключ подошёл. */
  connect: (provider: Provider, onConnected?: () => void) => void;
}

export const ModelsContext = createContext<Models | null>(null);

export function useModels(): Models {
  const models = use(ModelsContext);
  if (!models) throw new Error("Expected ModelsProvider above");
  return models;
}

export interface ModelChoice {
  /** null: каталог не загружен или модели больше нет в каталоге. */
  model: Model | null;
  choose: (id: string) => void;
}

/**
 * Модель для следующего сообщения. used – та, что отвечала в этом диалоге
 * последней. Если её убрали из каталога, замену выбирает человек.
 */
export function useModelChoice(used?: string | null): ModelChoice {
  const { catalog } = useModels();
  const [chosen, setChosen] = useState<string | null>(null);
  const find = (id: string | null | undefined) =>
    catalog?.models.find((model) => model.id === id) ?? null;
  const usual = find(localStorage.getItem(STORAGE_KEY));
  const id = chosen ?? used ?? usual?.id ?? catalog?.default;
  return {
    model: find(id),
    choose: (next) => {
      localStorage.setItem(STORAGE_KEY, next);
      setChosen(next);
    },
  };
}

/** Модель, которую задал агент. Обычный выбор человека она не меняет. */
export function useAgentModel(id: string | undefined): ModelChoice {
  const { catalog } = useModels();
  return {
    model: catalog?.models.find((model) => model.id === id) ?? null,
    choose: () => {},
  };
}

export function needsKey(model: Model): boolean {
  return model.key !== null && model.key.last_four === null;
}

/** Оценка грубая, поэтому это повод предупредить, а не запретить. */
export function mayNotFit(length: number, model: Model): boolean {
  return length / CHARS_PER_TOKEN > model.context_window * SAFE_SHARE;
}
