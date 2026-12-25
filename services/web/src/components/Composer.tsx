import { ArrowUp, Square } from "lucide-react";
import { type KeyboardEvent, useLayoutEffect, useRef } from "react";
import { mayNotFit, needsKey, useModelChoice } from "../chat/models";
import { useTexts } from "../i18n/language";
import { ModelNote } from "./ModelNote";
import { ModelPicker } from "./ModelPicker";

const MAX_LENGTH = 100_000;

interface Props {
  variant: "hero" | "chat";
  value: string;
  onChange: (value: string) => void;
  onSend: (content: string, model: string) => void;
  /** Модель, которая отвечала в этом диалоге последней. */
  usedModel?: string | null | undefined;
  /** Тексты диалога: по ним видно, поместится ли он в память модели. */
  history?: string[];
  /** Передан, пока идёт ответ: вместо отправки показывается «Стоп». */
  onStop?: (() => void) | undefined;
  disabled?: boolean;
  placeholder: string;
  suggestions?: { label: string; text: string }[];
}

export function Composer(props: Props) {
  const { variant, value, onChange, onStop, disabled = false } = props;
  const t = useTexts();
  const input = useRef<HTMLTextAreaElement>(null);
  const choice = useModelChoice(props.usedModel);
  const { model } = choice;
  const ready = model !== null && !needsKey(model);
  const tooLong =
    model !== null && mayNotFit([...(props.history ?? []), value], model);
  const canSend = value.trim() !== "" && ready && !disabled && !onStop;

  // biome-ignore lint/correctness/useExhaustiveDependencies: высота зависит от текста
  useLayoutEffect(() => {
    const element = input.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${element.scrollHeight}px`;
  }, [value]);

  function send() {
    if (canSend) props.onSend(value, model.id);
  }

  function onKeyDown(event: KeyboardEvent) {
    // isComposing: Enter подтверждает ввод в китайской и японской раскладках.
    if (
      event.key !== "Enter" ||
      event.shiftKey ||
      event.nativeEvent.isComposing
    )
      return;
    event.preventDefault();
    send();
  }

  return (
    <>
      {variant === "chat" && <ModelNote {...choice} tooLong={tooLong} />}
      <form
        className={`composer composer-${variant}`}
        onSubmit={(event) => {
          event.preventDefault();
          send();
        }}
      >
        <textarea
          ref={input}
          rows={variant === "hero" ? 3 : 1}
          value={value}
          maxLength={MAX_LENGTH}
          placeholder={props.placeholder}
          aria-label={t.composer.label}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
          // biome-ignore lint/a11y/noAutofocus: в чате сразу начинают писать
          autoFocus
        />
        <div className="composer-bar">
          <div className="chips">
            {props.suggestions?.map(({ label, text }) => (
              <button
                key={label}
                type="button"
                className="chip"
                onClick={() => {
                  onChange(text);
                  input.current?.focus();
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="composer-actions">
            <ModelPicker
              {...choice}
              disabled={disabled || onStop !== undefined}
            />
            {onStop ? (
              <button
                type="button"
                className="round-button"
                aria-label={t.composer.stop}
                onClick={onStop}
              >
                <Square size={13} fill="currentColor" />
              </button>
            ) : variant === "hero" ? (
              <button type="submit" className="pill" disabled={!canSend}>
                {t.composer.send}
              </button>
            ) : (
              <button
                type="submit"
                className="round-button"
                aria-label={t.composer.send}
                disabled={!canSend}
              >
                <ArrowUp size={18} />
              </button>
            )}
          </div>
        </div>
      </form>
      {variant === "hero" && <ModelNote {...choice} tooLong={tooLong} />}
    </>
  );
}
