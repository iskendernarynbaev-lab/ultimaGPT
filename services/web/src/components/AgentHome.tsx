import { Pencil } from "lucide-react";
import { type CSSProperties, useEffect, useState } from "react";
import { Link, useLocation } from "react-router";
import { AGENT_COLORS } from "../agents/colors";
import type { Agent } from "../api/agents";
import type { TextFile } from "../chat/files";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { Composer } from "./Composer";
import { Creature } from "./Creature";
import { toAgentErrorKey } from "./useAgents";

interface Props {
  agent: Agent;
  onStart: (
    content: string,
    model: string,
    files: TextFile[],
    agentId: string,
  ) => Promise<void>;
}

/** Начало диалога с агентом. */
export function AgentHome({ agent, onStart }: Props) {
  const t = useTexts();
  const { state } = useLocation();
  const [cheers, setCheers] = useState(0);
  const [draft, setDraft] = useState("");
  const [files, setFiles] = useState<TextFile[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ErrorKey | null>(null);

  // Сюда попадают сразу после сохранения: персонаж радуется.
  const saved = state?.saved === true;
  useEffect(() => {
    if (saved) setCheers(1);
  }, [saved]);

  async function start(content: string, model: string, attached: TextFile[]) {
    setPending(true);
    setError(null);
    try {
      await onStart(content, model, attached, agent.id);
    } catch (failure) {
      setError(toAgentErrorKey(failure));
      setPending(false);
    }
  }

  return (
    <section
      className="creator agent-home"
      style={{ "--agent": AGENT_COLORS[agent.color] } as CSSProperties}
    >
      <Link
        to={`/agents/${agent.id}/edit`}
        className="icon-button agent-home-edit"
        aria-label={t.agents.edit(agent.name)}
        title={t.agents.edit(agent.name)}
      >
        <Pencil size={17} />
      </Link>
      <Creature color={agent.color} cheers={cheers} />
      <h1>{t.agents.greeting(agent.name)}</h1>
      <div className="agent-home-composer">
        <Composer
          variant="chat"
          value={draft}
          onChange={setDraft}
          files={files}
          onFilesChange={setFiles}
          onSend={start}
          agentModel={agent.model}
          disabled={pending}
          placeholder={t.agents.ask}
        />
        {error && (
          <p className="home-error" role="alert">
            {t.errors[error]}
          </p>
        )}
      </div>
    </section>
  );
}
