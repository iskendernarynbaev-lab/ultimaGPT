import { useCallback, useEffect, useState } from "react";
import {
  type Agent,
  type AgentSettings,
  deleteAgent,
  listAgents,
  saveAgent,
} from "../api/agents";
import { ApiError, toErrorKey } from "../api/errors";
import type { ErrorKey } from "../i18n/ru";

export interface Agents {
  /** null: ещё не загружены. */
  list: Agent[] | null;
  error: ErrorKey | null;
  reload: () => Promise<void>;
  save: (id: string | null, settings: AgentSettings) => Promise<Agent>;
  remove: (id: string) => Promise<void>;
}

export function useAgents(): Agents {
  const [list, setList] = useState<Agent[] | null>(null);
  const [error, setError] = useState<ErrorKey | null>(null);

  const reload = useCallback(async () => {
    setError(null);
    try {
      setList(await listAgents());
    } catch (failure) {
      setError(toErrorKey(failure));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function save(id: string | null, settings: AgentSettings) {
    const saved = await saveAgent(id, settings);
    setList((known) =>
      id
        ? (known ?? []).map((item) => (item.id === id ? saved : item))
        : [...(known ?? []), saved],
    );
    return saved;
  }

  async function remove(id: string) {
    try {
      await deleteAgent(id);
    } catch (failure) {
      // Уже удалён в другой вкладке: результат тот же.
      const gone = failure instanceof ApiError && failure.status === 404;
      if (!gone) throw failure;
    }
    setList((known) => known?.filter((item) => item.id !== id) ?? null);
  }

  return { list, error, reload, save, remove };
}

/** Общие тексты этих ошибок говорят о диалогах и сообщениях. */
export function toAgentErrorKey(error: unknown): ErrorKey {
  if (error instanceof ApiError && error.status === 404) return "agentNotFound";
  if (error instanceof ApiError && error.status === 422) return "agentRejected";
  return toErrorKey(error);
}
