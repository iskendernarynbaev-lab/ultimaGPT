import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  listSpaces,
  requestSync,
  type Space,
  type SpaceSync,
  selectSpaces,
} from "../api/confluence";
import { useLanguage, useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { describeConfluenceError } from "./SourcesTab";
import { useSyncStates } from "./useSyncStates";

/** Выбор разделов Confluence. Изменения уходят на сервер по кнопке. */
export function SpacePicker({ onReconnect }: { onReconnect: () => void }) {
  const t = useTexts();
  const [spaces, setSpaces] = useState<Space[] | null>(null);
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<ErrorKey | null>(null);
  const { states, reload: reloadStates } = useSyncStates();

  const load = useCallback(async () => {
    try {
      const loaded = await listSpaces();
      setSpaces(loaded);
      setChosen(new Set(loaded.filter((item) => item.selected).map(keyOf)));
      setError(null);
    } catch (failure) {
      setError(describeConfluenceError(failure));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function save(all: Space[]) {
    setState("saving");
    setError(null);
    try {
      await selectSpaces(all.filter((item) => chosen.has(keyOf(item))));
      setSpaces(
        all.map((item) => ({ ...item, selected: chosen.has(keyOf(item)) })),
      );
      setState("saved");
      await reloadStates();
    } catch (failure) {
      setError(describeConfluenceError(failure));
      setState("idle");
    }
  }

  async function refresh() {
    setError(null);
    try {
      await requestSync();
      await reloadStates();
    } catch (failure) {
      setError(describeConfluenceError(failure));
    }
  }

  function toggle(key: string) {
    const next = new Set(chosen);
    if (!next.delete(key)) next.add(key);
    setChosen(next);
    setState("idle");
  }

  const alert = error && (
    <p className="settings-error" role="alert">
      {t.errors[error]}
      {error === "confluenceExpired" ? (
        <button type="button" onClick={onReconnect}>
          {t.sources.reconnect}
        </button>
      ) : (
        <button type="button" onClick={() => void load()}>
          {t.sidebar.refresh}
        </button>
      )}
    </p>
  );
  if (!spaces) {
    return alert || <p className="source-note">{t.sources.loading}</p>;
  }
  const changed = spaces.some(
    (item) => item.selected !== chosen.has(keyOf(item)),
  );
  const severalSites = new Set(spaces.map((item) => item.site_id)).size > 1;

  return (
    <>
      {alert}
      {spaces.length === 0 ? (
        <p className="source-note">{t.sources.noSpaces}</p>
      ) : (
        <>
          <p className="source-note">{t.sources.choose}</p>
          <ul className="settings-list spaces">
            {spaces.map((item) => (
              <li key={keyOf(item)}>
                <label>
                  <input
                    type="checkbox"
                    checked={chosen.has(keyOf(item))}
                    disabled={state === "saving"}
                    onChange={() => toggle(keyOf(item))}
                  />
                  <span className="settings-item">
                    <span>{item.name}</span>
                    <small>
                      {severalSites && `${new URL(item.url).hostname} · `}
                      {item.personal ? t.sources.personal : item.key}
                    </small>
                    <SyncNote
                      state={states.find((one) => keyOf(one) === keyOf(item))}
                    />
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <div className="source-actions">
            {states.length > 0 && (
              <button
                type="button"
                className="source-refresh"
                disabled={states.every((one) => one.pending)}
                onClick={() => void refresh()}
              >
                <RefreshCw size={14} aria-hidden /> {t.sources.refresh}
              </button>
            )}
            <span role="status">
              {state === "saved" && !changed && t.sources.saved}
            </span>
            <button
              type="button"
              className="source-button"
              disabled={!changed || state === "saving"}
              onClick={() => void save(spaces)}
            >
              {state === "saving" ? t.sources.saving : t.sources.save}
            </button>
          </div>
        </>
      )}
      <p className="source-note">{t.sources.privacy}</p>
    </>
  );
}

/** Что с разделом: загружается, готов к поиску или не загрузился. */
function SyncNote({ state }: { state: SpaceSync | undefined }) {
  const t = useTexts();
  const language = useLanguage();
  if (!state) return null;
  const { pages, pending, synced_at, error } = state;
  if (pending) {
    return <small className="sync-pending">{t.sources.syncing(pages)}</small>;
  }
  if (error) {
    const reasons: Record<string, string> = t.syncErrors;
    return (
      <small className="sync-failed">
        {reasons[error] ?? t.sources.failed}
      </small>
    );
  }
  if (!synced_at) return null;
  const time = new Date(synced_at).toLocaleString(language, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  return <small>{t.sources.synced(pages, time)}</small>;
}

function keyOf({ site_id, id }: { site_id: string; id: string }): string {
  return `${site_id}/${id}`;
}
