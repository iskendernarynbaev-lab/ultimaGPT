import { ExternalLink } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import {
  CONFLUENCE_RETURN_PATH,
  type Confluence,
  ConfluenceAttemptError,
  disconnectConfluence,
  finishConnection,
  getConfluence,
  prepareConnection,
} from "../api/confluence";
import { ApiError, toErrorKey } from "../api/errors";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { ConfirmDialog } from "./ConfirmDialog";
import { SpacePicker } from "./SpacePicker";

export function SourcesTab() {
  const t = useTexts();
  const location = useLocation();
  const navigate = useNavigate();
  const [confluence, setConfluence] = useState<Confluence | null>(null);
  const [error, setError] = useState<ErrorKey | null>(null);
  const [disconnecting, setDisconnecting] = useState(false);
  // Код от Atlassian одноразовый, а в режиме разработки React запускает эффект дважды.
  const started = useRef(false);

  const load = useCallback(async () => {
    try {
      setConfluence(await getConfluence());
      setError(null);
    } catch (failure) {
      setError(toErrorKey(failure));
    }
  }, []);

  const start = useCallback(async () => {
    if (location.pathname !== CONFLUENCE_RETURN_PATH) return load();
    // Сразу убираем код из адреса и истории браузера.
    void navigate("/settings/sources", { replace: true });
    let failure: ErrorKey | null = null;
    try {
      await finishConnection(location.search);
    } catch (reason) {
      failure = describeConfluenceError(reason);
    }
    await load();
    if (failure) setError(failure);
  }, [location, navigate, load]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void start();
  }, [start]);

  function connect() {
    if (confluence?.client_id) {
      window.location.assign(prepareConnection(confluence.client_id));
    }
  }

  const alert = error && (
    <p className="settings-error" role="alert">
      {t.errors[error]}
      {!confluence && (
        <button type="button" onClick={() => void load()}>
          {t.retry}
        </button>
      )}
    </p>
  );
  if (!confluence) {
    return alert || <p className="settings-note">{t.chat.loading}</p>;
  }
  const { sites } = confluence;

  return (
    <>
      {alert}
      <section className="source" aria-labelledby="confluence">
        <header>
          <div>
            <h2 id="confluence">Confluence</h2>
            {sites ? (
              <ul className="source-sites">
                {sites.map(({ id, name, url }) => (
                  <li key={id}>
                    <a href={url} target="_blank" rel="noopener noreferrer">
                      {name} <ExternalLink size={13} aria-hidden />
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <p>{t.sources.lead}</p>
            )}
          </div>
          {sites ? (
            <button
              type="button"
              className="danger-button"
              onClick={() => setDisconnecting(true)}
            >
              {t.sources.disconnect}
            </button>
          ) : (
            confluence.client_id && (
              <button type="button" className="source-button" onClick={connect}>
                {t.sources.connect}
              </button>
            )
          )}
        </header>
        {!confluence.client_id && (
          <p className="source-note">{t.sources.notConfigured}</p>
        )}
        {sites && confluence.client_id && <SpacePicker onReconnect={connect} />}
      </section>
      {disconnecting && (
        <ConfirmDialog
          title={t.sources.disconnectTitle}
          text={t.sources.disconnectText}
          submit={t.sources.disconnect}
          onConfirm={async () => {
            await disconnectConfluence();
            await load();
          }}
          onClose={() => setDisconnecting(false)}
        />
      )}
    </>
  );
}

const ERRORS: Record<string, ErrorKey> = {
  confluence_rejected: "confluenceInterrupted",
  confluence_unavailable: "confluenceUnavailable",
  no_confluence_sites: "confluenceNoSites",
  reconnect_required: "confluenceExpired",
  unknown_space: "confluenceSpaceGone",
};

export function describeConfluenceError(error: unknown): ErrorKey {
  if (error instanceof ConfluenceAttemptError) return "confluenceInterrupted";
  const code = error instanceof ApiError ? error.code : undefined;
  return (code && ERRORS[code]) || toErrorKey(error);
}
