import { type ReactNode, useCallback, useEffect, useState } from "react";
import { toErrorKey } from "../api/errors";
import { listModels } from "../api/models";
import type { ModelCatalog, Provider } from "../api/types";
import { ModelsContext } from "../chat/models";
import type { ErrorKey } from "../i18n/ru";
import { KeyDialog } from "./KeyDialog";

interface Connecting {
  provider: Provider;
  onConnected: (() => void) | undefined;
}

/** Каталог моделей и окно ключа: они общие для начального экрана и чата. */
export function ModelsProvider({ children }: { children: ReactNode }) {
  const [catalog, setCatalog] = useState<ModelCatalog | null>(null);
  const [error, setError] = useState<ErrorKey | null>(null);
  const [connecting, setConnecting] = useState<Connecting | null>(null);

  const reload = useCallback(async () => {
    try {
      setCatalog(await listModels());
      setError(null);
    } catch (failure) {
      setError(toErrorKey(failure));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const connect = useCallback(
    (provider: Provider, onConnected?: () => void) =>
      setConnecting({ provider, onConnected }),
    [],
  );

  const key = catalog?.models.find(
    (model) => model.key?.provider === connecting?.provider,
  )?.key;

  return (
    <ModelsContext value={{ catalog, error, reload, connect }}>
      {children}
      {connecting && (
        <KeyDialog
          provider={connecting.provider}
          lastFour={key?.last_four ?? null}
          onSaved={async () => {
            await reload();
            connecting.onConnected?.();
          }}
          onRemoved={reload}
          onClose={() => setConnecting(null)}
        />
      )}
    </ModelsContext>
  );
}
