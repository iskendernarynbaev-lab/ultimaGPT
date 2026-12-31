import {
  Cpu,
  FileSearch,
  FolderCode,
  ScrollText,
  Sparkles,
} from "lucide-react";
import { type CSSProperties, type FormEvent, useEffect, useState } from "react";
import { AGENT_COLORS, type AgentColor, COLOR_NAMES } from "../agents/colors";
import type { Agent, AgentSettings, FileAccess } from "../api/agents";
import { getWorkspaceStatus, type WorkspaceStatus } from "../api/workspace";
import { useModels } from "../chat/models";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { Creature } from "./Creature";
import { ModelPicker } from "./ModelPicker";
import { toAgentErrorKey } from "./useAgents";

const NAME_LIMIT = 40;
const INSTRUCTIONS_LIMIT = 4000;
const FILE_ACCESS: FileAccess[] = ["none", "read", "write"];

interface Props {
  /** null: создаём нового. */
  agent: Agent | null;
  onSave: (settings: AgentSettings) => Promise<void>;
}

export function AgentCreator({ agent, onSave }: Props) {
  const t = useTexts();
  const { catalog } = useModels();
  const [name, setName] = useState(agent?.name ?? "");
  const [color, setColor] = useState<AgentColor>(agent?.color ?? "violet");
  const [instructions, setInstructions] = useState(agent?.instructions ?? "");
  const [modelId, setModelId] = useState(agent?.model ?? null);
  const [documents, setDocuments] = useState(agent?.search_documents ?? true);
  const [files, setFiles] = useState<FileAccess>(agent?.files ?? "none");
  const workspace = useWorkspaceStatus();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ErrorKey | null>(null);

  const title = name.trim();
  const chosen = modelId ?? catalog?.default;
  const model = catalog?.models.find(({ id }) => id === chosen) ?? null;

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!title || !model || pending) return;
    setPending(true);
    setError(null);
    try {
      await onSave({
        name: title,
        color,
        instructions: instructions.trim(),
        model: model.id,
        search_documents: documents,
        files,
      });
    } catch (failure) {
      setError(toAgentErrorKey(failure));
      setPending(false);
    }
  }

  return (
    <form
      className="creator"
      style={{ "--agent": AGENT_COLORS[color] } as CSSProperties}
      onSubmit={save}
    >
      <div className="creator-hero">
        <div className="creator-intro">
          <h1>{title ? t.agents.greeting(title) : t.agents.newTitle}</h1>
          <p className="lead">{agent ? t.agents.editLead : t.agents.lead}</p>
          <div className="creator-name">
            <Sparkles size={18} aria-hidden />
            <input
              aria-label={t.agents.name}
              placeholder={t.agents.namePlaceholder}
              autoComplete="off"
              maxLength={NAME_LIMIT}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <button
              type="submit"
              className="source-button"
              disabled={!title || !model || pending}
            >
              {agent ? t.agents.save : t.agents.submit}
            </button>
          </div>
          <p className="creator-status" role="alert">
            {error
              ? t.errors[error]
              : catalog && !model && t.agents.chooseModel}
          </p>
          <fieldset className="creator-colors">
            <legend>{t.agents.color}</legend>
            {COLOR_NAMES.map((item) => (
              <input
                key={item}
                type="radio"
                name="color"
                aria-label={t.agents.colors[item]}
                title={t.agents.colors[item]}
                style={{ background: AGENT_COLORS[item] }}
                checked={item === color}
                onChange={() => setColor(item)}
              />
            ))}
          </fieldset>
        </div>
        <Creature color={color} cheers={0} />
      </div>
      <div className="creator-cards">
        <section className="creator-card">
          <ScrollText size={18} aria-hidden />
          <h2>
            <label htmlFor="agent-instructions">{t.agents.instructions}</label>
          </h2>
          <textarea
            id="agent-instructions"
            rows={3}
            maxLength={INSTRUCTIONS_LIMIT}
            placeholder={t.agents.instructionsPlaceholder}
            value={instructions}
            onChange={(event) => setInstructions(event.target.value)}
          />
        </section>
        <section className="creator-card">
          <Cpu size={18} aria-hidden />
          <h2>{t.agents.model}</h2>
          <p>{t.agents.modelHint}</p>
          <ModelPicker model={model} choose={setModelId} disabled={false} />
        </section>
        <section className="creator-card">
          <FileSearch size={18} aria-hidden />
          <h2>{t.agents.documents}</h2>
          <p>{t.agents.documentsHint}</p>
          <label className="switch">
            <input
              type="checkbox"
              checked={documents}
              onChange={(event) => setDocuments(event.target.checked)}
            />
            {t.agents.documentsSwitch}
          </label>
        </section>
        <section className="creator-card">
          <FolderCode size={18} aria-hidden />
          <h2>
            <label htmlFor="agent-files">{t.agents.files}</label>
          </h2>
          <p>{t.agents.filesHint[workspace ?? "ready"]}</p>
          <select
            id="agent-files"
            value={files}
            disabled={workspace === "off" || workspace === "admin_only"}
            onChange={(event) => setFiles(event.target.value as FileAccess)}
          >
            {FILE_ACCESS.map((access) => (
              <option key={access} value={access}>
                {t.agents.fileAccess[access]}
              </option>
            ))}
          </select>
        </section>
      </div>
    </form>
  );
}

/** null: ещё не знаем. Без ответа форма работает, права всё равно проверит сервер. */
function useWorkspaceStatus(): WorkspaceStatus | null {
  const [status, setStatus] = useState<WorkspaceStatus | null>(null);
  useEffect(() => {
    let active = true;
    getWorkspaceStatus()
      .then((value) => active && setStatus(value))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  return status;
}
