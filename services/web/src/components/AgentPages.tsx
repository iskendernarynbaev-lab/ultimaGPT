import { Link, Route, Routes, useNavigate, useParams } from "react-router";
import type { Agent } from "../api/agents";
import type { TextFile } from "../chat/files";
import { useTexts } from "../i18n/language";
import { AgentCreator } from "./AgentCreator";
import { AgentHome } from "./AgentHome";
import { AgentList } from "./AgentList";
import type { Agents } from "./useAgents";

interface Props {
  agents: Agents;
  onStart: (
    content: string,
    model: string,
    files: TextFile[],
    agentId: string,
  ) => Promise<void>;
}

/** Всё, что открывается по адресам /agents. */
export function AgentPages({ agents, onStart }: Props) {
  const t = useTexts();
  const navigate = useNavigate();
  const { list, error, reload, save, remove } = agents;

  function editor(agent: Agent | null) {
    return (
      <AgentCreator
        key={agent?.id}
        agent={agent}
        onSave={async (settings) => {
          const saved = await save(agent?.id ?? null, settings);
          void navigate(`/agents/${saved.id}`, { state: { saved: true } });
        }}
      />
    );
  }

  if (!list) {
    return (
      <section className="settings">
        {error ? (
          <p className="settings-error" role="alert">
            {t.errors[error]}{" "}
            <button type="button" onClick={() => void reload()}>
              {t.retry}
            </button>
          </p>
        ) : (
          <p className="settings-note">{t.agents.loading}</p>
        )}
      </section>
    );
  }

  return (
    <Routes>
      <Route
        path="/agents"
        element={<AgentList agents={list} onRemove={remove} />}
      />
      <Route path="/agents/new" element={editor(null)} />
      <Route
        path="/agents/:id"
        element={
          <Found agents={list}>
            {(agent) => (
              <AgentHome key={agent.id} agent={agent} onStart={onStart} />
            )}
          </Found>
        }
      />
      <Route
        path="/agents/:id/edit"
        element={<Found agents={list}>{editor}</Found>}
      />
    </Routes>
  );
}

function Found({
  agents,
  children,
}: {
  agents: Agent[];
  children: (agent: Agent) => React.ReactNode;
}) {
  const t = useTexts();
  const { id } = useParams();
  const agent = agents.find((item) => item.id === id);
  if (agent) return children(agent);
  return (
    <section className="settings">
      <p className="settings-error" role="alert">
        {t.errors.agentNotFound} <Link to="/agents">{t.agents.all}</Link>
      </p>
    </section>
  );
}
