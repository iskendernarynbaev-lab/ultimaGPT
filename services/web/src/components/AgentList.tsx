import { MessageCircle, Pencil, Plus, Trash2 } from "lucide-react";
import { type CSSProperties, useState } from "react";
import { Link } from "react-router";
import { AGENT_COLORS } from "../agents/colors";
import type { Agent } from "../api/agents";
import { useModels } from "../chat/models";
import { useTexts } from "../i18n/language";
import { AgentAvatar } from "./AgentAvatar";
import { ConfirmDialog } from "./ConfirmDialog";

interface Props {
  agents: Agent[];
  onRemove: (id: string) => Promise<void>;
}

export function AgentList({ agents, onRemove }: Props) {
  const t = useTexts();
  const { catalog } = useModels();
  const [removing, setRemoving] = useState<Agent | null>(null);

  return (
    <section className="settings agents">
      <header>
        <h1>{t.agents.title}</h1>
        <Link to="/agents/new" className="source-button agents-create">
          <Plus size={16} aria-hidden /> {t.agents.create}
        </Link>
      </header>
      {agents.length === 0 && <p className="settings-note">{t.agents.empty}</p>}
      <ul className="agents-grid">
        {agents.map((agent) => (
          <li
            key={agent.id}
            className="agent-card"
            style={{ "--agent": AGENT_COLORS[agent.color] } as CSSProperties}
          >
            <AgentAvatar color={agent.color} />
            <h2>
              {/* Ссылка растянута на всю карточку, кнопки лежат выше неё. */}
              <Link to={`/agents/${agent.id}`}>{agent.name}</Link>
            </h2>
            <p>{agent.instructions || t.agents.noInstructions}</p>
            <footer>
              <MessageCircle size={14} aria-hidden />
              <span>
                {catalog?.models.find(({ id }) => id === agent.model)?.name ??
                  agent.model}
              </span>
              <Link
                to={`/agents/${agent.id}/edit`}
                className="icon-button"
                aria-label={t.agents.edit(agent.name)}
                title={t.agents.edit(agent.name)}
              >
                <Pencil size={15} />
              </Link>
              <button
                type="button"
                className="icon-button"
                aria-label={t.agents.remove(agent.name)}
                title={t.agents.remove(agent.name)}
                onClick={() => setRemoving(agent)}
              >
                <Trash2 size={15} />
              </button>
            </footer>
          </li>
        ))}
      </ul>
      {removing && (
        <ConfirmDialog
          title={t.agents.removeTitle(removing.name)}
          text={t.agents.removeText}
          onConfirm={() => onRemove(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </section>
  );
}
