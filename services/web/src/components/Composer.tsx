import { ArrowUp, Paperclip, Square } from "lucide-react";
import {
  type Dispatch,
  type KeyboardEvent,
  type SetStateAction,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  type FileProblem,
  MAX_FILES,
  MAX_FILES_BYTES,
  readTextFile,
  type TextFile,
  totalSize,
} from "../chat/files";
import {
  mayNotFit,
  needsKey,
  useAgentModel,
  useModelChoice,
} from "../chat/models";
import { useTexts } from "../i18n/language";
import { DraftFiles } from "./FileList";
import { ModelNote } from "./ModelNote";
import { ModelPicker } from "./ModelPicker";

const MAX_LENGTH = 100_000;

interface Props {
  variant: "hero" | "chat";
  value: string;
  onChange: (value: string) => void;
  files: TextFile[];
  onFilesChange: Dispatch<SetStateAction<TextFile[]>>;
  onSend: (content: string, model: string, files: TextFile[]) => void;
  /** Модель, которая отвечала в этом диалоге последней. */
  usedModel?: string | null | undefined;
  /** Модель агента: в диалоге с ним выбирать модель нельзя. */
  agentModel?: string | undefined;
  /** Длина диалога с файлами: по ней видно, поместится ли он в память модели. */
  historyLength?: number;
  /** Передан, пока идёт ответ: вместо отправки показывается «Стоп». */
  onStop?: (() => void) | undefined;
  disabled?: boolean;
  placeholder: string;
  suggestions?: { label: string; text: string }[];
}

export function Composer(props: Props) {
  const { variant, value, onChange, onStop, disabled = false } = props;
  const { files, onFilesChange, historyLength = 0 } = props;
  const t = useTexts();
  const input = useRef<HTMLTextAreaElement>(null);
  const filePicker = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [refused, setRefused] = useState<{
    name: string;
    problem: FileProblem;
  } | null>(null);
  const usual = useModelChoice(props.usedModel);
  const fixed = useAgentModel(props.agentModel);
  const choice = props.agentModel ? fixed : usual;
  const { model } = choice;
  const ready = model !== null && !needsKey(model);
  const length = value.length + totalSize(files);
  let overflow: "tooLong" | "tooLarge" | null = null;
  if (model && mayNotFit(length, model)) overflow = "tooLarge";
  else if (model && mayNotFit(historyLength + length, model))
    overflow = "tooLong";
  const canSend = value.trim() !== "" && ready && !disabled && !onStop;

  // biome-ignore lint/correctness/useExhaustiveDependencies: высота зависит от текста
  useLayoutEffect(() => {
    const element = input.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${element.scrollHeight}px`;
  }, [value]);

  // Файл можно бросить в любое место: мимо поля браузер открыл бы его
  // вместо страницы, и набранный текст пропал бы.
  useEffect(() => {
    const onDragOver = (event: DragEvent) => {
      if (!event.dataTransfer?.types.includes("Files")) return;
      event.preventDefault();
      setDragging(true);
    };
    const onDragLeave = (event: DragEvent) => {
      if (event.relatedTarget === null) setDragging(false);
    };
    const onDrop = (event: DragEvent) => {
      if (!event.dataTransfer?.types.includes("Files")) return;
      event.preventDefault();
      setDragging(false);
      void addFiles([...event.dataTransfer.files]);
    };
    window.addEventListener("dragover", onDragOver);
    window.addEventListener("dragleave", onDragLeave);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("dragover", onDragOver);
      window.removeEventListener("dragleave", onDragLeave);
      window.removeEventListener("drop", onDrop);
    };
  });

  async function addFiles(chosen: File[]) {
    setRefused(null);
    const added: TextFile[] = [];
    for (const file of chosen) {
      const read = await readTextFile(file);
      let problem: FileProblem | null = null;
      if (typeof read === "string") problem = read;
      else if (files.length + added.length === MAX_FILES) problem = "tooMany";
      else if (totalSize([...files, ...added, read]) > MAX_FILES_BYTES)
        problem = "tooLarge";
      else added.push(read);
      if (problem) setRefused({ name: file.name, problem });
    }
    onFilesChange((current) => [...current, ...added]);
    input.current?.focus();
  }

  function send() {
    if (!canSend) return;
    setRefused(null);
    props.onSend(value, model.id, files);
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

  const note = refused ? (
    <p className="model-note" role="alert">
      {t.files.problems[refused.problem](refused.name)}
    </p>
  ) : (
    <ModelNote
      {...choice}
      overflow={overflow}
      ofAgent={props.agentModel !== undefined}
    />
  );

  return (
    <>
      {variant === "chat" && note}
      <form
        className={`composer composer-${variant}${dragging ? " composer-drop" : ""}`}
        onSubmit={(event) => {
          event.preventDefault();
          send();
        }}
      >
        <DraftFiles
          files={files}
          onRemove={(id) => {
            setRefused(null);
            onFilesChange((current) =>
              current.filter((file) => file.id !== id),
            );
          }}
        />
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
            <input
              ref={filePicker}
              type="file"
              multiple
              hidden
              aria-label={t.files.attach}
              onChange={({ currentTarget }) => {
                void addFiles([...(currentTarget.files ?? [])]);
                // Иначе тот же файл нельзя выбрать повторно.
                currentTarget.value = "";
              }}
            />
            <button
              type="button"
              className="icon-button"
              aria-label={t.files.attach}
              title={t.files.hint}
              onClick={() => filePicker.current?.click()}
            >
              <Paperclip size={17} />
            </button>
            {!props.agentModel && (
              <ModelPicker
                {...choice}
                disabled={disabled || onStop !== undefined}
              />
            )}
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
      {variant === "hero" && note}
    </>
  );
}
