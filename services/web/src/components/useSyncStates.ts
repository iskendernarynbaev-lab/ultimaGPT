import { useCallback, useEffect, useState } from "react";
import { listSyncStates, type SpaceSync } from "../api/confluence";

const POLL_MS = 2000;

/** Состояние загрузки разделов. Пока что-то загружается, обновляется само. */
export function useSyncStates() {
  const [states, setStates] = useState<SpaceSync[]>([]);

  const reload = useCallback(async () => {
    try {
      setStates(await listSyncStates());
    } catch {
      // Это лишь подсказка рядом со списком: прежнее состояние полезнее ошибки.
      // Новый массив запустит следующую попытку.
      setStates((known) => [...known]);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  useEffect(() => {
    if (!states.some((state) => state.pending)) return;
    const timer = window.setTimeout(() => void reload(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [states, reload]);

  return { states, reload };
}
