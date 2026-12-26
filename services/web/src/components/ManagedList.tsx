import { Trash2 } from "lucide-react";
import {
  type ReactNode,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { getUsage } from "../api/chat";
import { toErrorKey } from "../api/errors";
import type { Usage } from "../api/types";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { ConfirmDialog } from "./ConfirmDialog";

interface Props<T> {
  pageSize: number;
  load: (offset: number) => Promise<T[]>;
  /** Удалить перечисленное, а при null – всё, в том числе не показанное. */
  remove: (items: T[] | null) => Promise<void>;
  nameOf: (item: T) => string;
  renderItem: (item: T) => ReactNode;
  renderActions?: (item: T) => ReactNode;
  /** Итог над списком. */
  describeTotal: (usage: Usage) => string;
  /** Что именно будет удалено. */
  describeRemoval: (items: T[] | null, usage: Usage) => string;
  empty: string;
}

interface Removal<T> {
  items: T[] | null;
  usage: Usage;
}

/** Список с выбором, догрузкой и удалением после подтверждения. */
export function ManagedList<T extends { id: string }>(props: Props<T>) {
  const { load, pageSize, nameOf } = props;
  const t = useTexts();
  const [items, setItems] = useState<T[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [removal, setRemoval] = useState<Removal<T> | null>(null);
  const [error, setError] = useState<ErrorKey | null>(null);
  // Ответ на устаревший запрос не должен вернуть в список удалённое.
  const request = useRef(0);

  const loadPage = useCallback(
    async (shown: T[]) => {
      request.current += 1;
      const current = request.current;
      try {
        const [page, total] = await Promise.all([
          load(shown.length),
          getUsage(),
        ]);
        if (current !== request.current) return;
        const known = new Set(shown.map(({ id }) => id));
        setItems([...shown, ...page.filter(({ id }) => !known.has(id))]);
        setHasMore(page.length === pageSize);
        setUsage(total);
        setError(null);
      } catch (failure) {
        if (current === request.current) setError(toErrorKey(failure));
      }
    },
    [load, pageSize],
  );

  useEffect(() => {
    void loadPage([]);
    return () => {
      request.current += 1;
    };
  }, [loadPage]);

  /** Числа в подтверждении должны быть свежими: удаление необратимо. */
  async function ask(chosen: T[] | null) {
    try {
      const total = await getUsage();
      setUsage(total);
      setError(null);
      setRemoval({ items: chosen, usage: total });
    } catch (failure) {
      setError(toErrorKey(failure));
    }
  }

  async function confirm({ items: chosen }: Removal<T>) {
    await props.remove(chosen);
    const gone = new Set(chosen?.map(({ id }) => id));
    const left = chosen ? (items ?? []).filter(({ id }) => !gone.has(id)) : [];
    setItems(left);
    setSelected(new Set([...selected].filter((id) => chosen && !gone.has(id))));
    // Добираем следующую страницу на место удалённого и обновляем итог.
    await loadPage(left);
  }

  function toggle(id: string) {
    const next = new Set(selected);
    if (!next.delete(id)) next.add(id);
    setSelected(next);
  }

  const alert = error && (
    <p className="settings-error" role="alert">
      {t.errors[error]}
      <button type="button" onClick={() => void loadPage(items ?? [])}>
        {t.retry}
      </button>
    </p>
  );
  if (!items) {
    return alert || <p className="settings-note">{t.chat.loading}</p>;
  }
  const chosen = items.filter(({ id }) => selected.has(id));

  return (
    <>
      {alert}
      {items.length === 0 ? (
        !error && <p className="settings-note">{props.empty}</p>
      ) : (
        <>
          <div className="settings-bar">
            <label>
              <input
                type="checkbox"
                aria-label={t.settings.selectAll}
                checked={chosen.length === items.length}
                ref={(box) => {
                  if (box)
                    box.indeterminate =
                      chosen.length > 0 && chosen.length < items.length;
                }}
                onChange={() =>
                  setSelected(
                    chosen.length === items.length
                      ? new Set()
                      : new Set(items.map(({ id }) => id)),
                  )
                }
              />
              <span>{usage && props.describeTotal(usage)}</span>
            </label>
            {/* Одна кнопка: «все» рядом с «выбранными» легко нажать по ошибке. */}
            <button
              type="button"
              className="danger-button"
              onClick={() => void ask(chosen.length > 0 ? chosen : null)}
            >
              {chosen.length > 0
                ? t.settings.removeSelected(chosen.length)
                : t.settings.removeAll}
            </button>
          </div>
          <ul className="settings-list">
            {items.map((item) => (
              <li key={item.id}>
                <input
                  type="checkbox"
                  aria-label={t.settings.select(nameOf(item))}
                  checked={selected.has(item.id)}
                  onChange={() => toggle(item.id)}
                />
                <div className="settings-item">{props.renderItem(item)}</div>
                {props.renderActions?.(item)}
                <button
                  type="button"
                  className="icon-button"
                  aria-label={t.settings.remove(nameOf(item))}
                  title={t.settings.remove(nameOf(item))}
                  onClick={() => void ask([item])}
                >
                  <Trash2 size={16} />
                </button>
              </li>
            ))}
          </ul>
          {hasMore && (
            <button
              type="button"
              className="load-more"
              onClick={() => void loadPage(items)}
            >
              {t.sidebar.more}
            </button>
          )}
        </>
      )}
      {removal && (
        <ConfirmDialog
          title={
            removal.items?.length === 1 && removal.items[0]
              ? t.settings.confirm.one(nameOf(removal.items[0]))
              : t.settings.confirm.title
          }
          text={props.describeRemoval(removal.items, removal.usage)}
          onConfirm={() => confirm(removal)}
          onClose={() => setRemoval(null)}
        />
      )}
    </>
  );
}
