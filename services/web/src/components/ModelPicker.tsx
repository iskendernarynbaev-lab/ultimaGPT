import { Check, ChevronDown, KeyRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Model } from "../api/types";
import { type ModelChoice, needsKey, useModels } from "../chat/models";
import { useTexts } from "../i18n/language";

interface Props extends ModelChoice {
  disabled: boolean;
}

export function ModelPicker({ model: current, choose, disabled }: Props) {
  const t = useTexts();
  const { catalog, reload, connect } = useModels();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (!catalog) return null;

  function pick(model: Model) {
    setOpen(false);
    trigger.current?.focus();
    if (model.key && needsKey(model)) {
      // Выбираем, только если ключ подошёл: иначе остаётся прежняя модель.
      connect(model.key.provider, () => choose(model.id));
    } else {
      choose(model.id);
    }
  }

  function describe({ key }: Model): string {
    if (!key) return t.models.noKey;
    return key.last_four
      ? `${t.providers[key.provider]} •••• ${key.last_four}`
      : t.models.connect;
  }

  return (
    <div className="model-picker" ref={root}>
      <button
        ref={trigger}
        type="button"
        className="model-button"
        aria-expanded={open}
        aria-label={current ? t.models.current(current.name) : t.models.choose}
        disabled={disabled}
        onClick={() => {
          setOpen(!open);
          // Ключ могли подключить или удалить в другой вкладке.
          if (!open) void reload();
        }}
      >
        <span>{current?.name ?? t.models.choose}</span>
        <ChevronDown size={14} aria-hidden />
      </button>
      {open && !disabled && (
        <ul className="model-menu" aria-label={t.models.title}>
          {catalog.models.map((model) => (
            <li key={model.id}>
              <button
                type="button"
                className="model-option"
                aria-current={model.id === current?.id}
                onClick={() => pick(model)}
              >
                <span className="model-name">{model.name}</span>
                <small>{describe(model)}</small>
                {model.id === current?.id && <Check size={15} aria-hidden />}
              </button>
              {model.key?.last_four && (
                <button
                  type="button"
                  className="icon-button"
                  aria-label={t.models.manageKey(model.name)}
                  title={t.models.manageKey(model.name)}
                  onClick={() => {
                    setOpen(false);
                    if (model.key) connect(model.key.provider);
                  }}
                >
                  <KeyRound size={15} />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
