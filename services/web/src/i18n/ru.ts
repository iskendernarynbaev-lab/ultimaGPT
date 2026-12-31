const rules = new Intl.PluralRules("ru");

function plural(count: number, one: string, few: string, many: string) {
  const form = rules.select(count);
  return form === "one" ? one : form === "few" ? few : many;
}

export const ru = {
  language: "Язык интерфейса",
  retry: "Повторить",
  auth: {
    loginTitle: "С возвращением",
    loginLead: "Войди, чтобы продолжить разговор с агентом.",
    registerTitle: "Создай аккаунт",
    registerLead: "Диалоги сохранятся и будут видны только тебе.",
    email: "Email",
    password: "Пароль",
    passwordHint: (min: number) => `Не короче ${min} символов`,
    login: "Войти",
    register: "Создать аккаунт",
    toRegister: "Нет аккаунта? Создать",
    toLogin: "Уже есть аккаунт? Войти",
    or: "или",
    google: "Войти через Google",
    linkTitle: "Подключи Google",
    linkLead:
      "Аккаунт с этим email уже есть. Введи его пароль один раз, дальше можно входить через Google.",
    link: "Подключить и войти",
    linkCancel: "Вернуться ко входу",
  },
  sidebar: {
    open: "Открыть список диалогов",
    close: "Закрыть список диалогов",
    title: "Диалоги",
    create: "Новый диалог",
    search: "Найти диалог",
    remove: (title: string) => `Удалить диалог «${title}»`,
    confirmRemove: "Удалить?",
    nothingFound: "Ничего не нашлось",
    empty: "Здесь появятся твои диалоги",
    refresh: "Обновить список",
    more: "Показать ещё",
    logout: "Выйти",
    language: "Язык",
    account: (email: string) => `Аккаунт ${email}`,
  },
  home: {
    title: "Что будем писать?",
    lead: "Опиши задачу своими словами или вставь код, с которым нужна помощь.",
    placeholder: "Например: проверь, корректен ли email",
    hint: "Enter – отправить, Shift + Enter – новая строка",
    suggestions: [
      {
        label: "Написать функцию",
        text: "Напиши функцию на Python, которая ",
      },
      {
        label: "Объяснить код",
        text: "Объясни по шагам, что делает этот код:\n\n",
      },
      {
        label: "Найти ошибку",
        text: "Найди ошибку и предложи исправление:\n\n",
      },
      {
        label: "Составить SQL",
        text: "Составь SQL-запрос для PostgreSQL: ",
      },
    ],
  },
  composer: {
    label: "Сообщение",
    send: "Отправить",
    stop: "Остановить ответ",
  },
  files: {
    title: "Файлы",
    attach: "Прикрепить файл",
    hint: "Прикрепить текстовые файлы, вместе до 1 МБ",
    remove: (name: string) => `Убрать файл ${name}`,
    download: (name: string) => `Скачать ${name}`,
    downloadFailed: (name: string) => `Не удалось скачать ${name}.`,
    deleted: "удалён",
    close: "Закрыть",
    size: (bytes: number): string =>
      bytes < 1024 * 1024
        ? `${Math.max(1, Math.round(bytes / 1024))} КБ`
        : `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} МБ`,
    problems: {
      tooLarge: (name: string) =>
        `${name} не прикреплён: файлы вместе могут занимать до 1 МБ.`,
      tooMany: (name: string) =>
        `${name} не прикреплён: к сообщению можно добавить до 10 файлов.`,
      notText: (name: string) =>
        `${name} не прикреплён: это не текст в кодировке UTF-8.`,
      empty: (name: string) => `${name} не прикреплён: файл пустой.`,
    },
  },
  agents: {
    title: "Агенты",
    create: "Создать агента",
    all: "Все агенты",
    loading: "Загружаю агентов…",
    empty: "Пока нет ни одного агента. Создай первого: хватит одного имени.",
    noInstructions: "Без инструкции",
    agent: (name: string) => `Агент ${name}`,
    edit: (name: string) => `Изменить агента ${name}`,
    remove: (name: string) => `Удалить агента ${name}`,
    removeTitle: (name: string) => `Удалить агента «${name}»?`,
    removeText:
      "Диалоги с ним останутся, но отвечать в них будет обычный помощник.",
    ask: "Напиши агенту",
    modelGone:
      "Модели этого агента больше нет. Выбери другую в его настройках.",
    chooseModel: "Модели этого агента больше нет. Выбери другую ниже.",
    submit: "Создать",
    save: "Сохранить",
    newTitle: "Кого создадим?",
    greeting: (name: string) => `Привет, я ${name}`,
    lead: "Дай агенту имя. Остальное можно настроить ниже или оставить как есть.",
    editLead: "Изменения подействуют и в тех диалогах, которые уже начаты.",
    name: "Имя агента",
    namePlaceholder: "Например: Юрист",
    color: "Цвет",
    colors: {
      violet: "Фиолетовый",
      sky: "Голубой",
      mint: "Мятный",
      amber: "Янтарный",
      rose: "Розовый",
    },
    instructions: "Инструкция",
    instructionsPlaceholder:
      "Отвечай только по документам и указывай пункт договора",
    model: "Модель",
    modelHint: "Кто будет думать за агента.",
    documents: "Документы",
    documentsHint: "Страницы Confluence из подключённых разделов.",
    documentsSwitch: "Искать в документах",
    files: "Файлы проекта",
    filesHint: {
      ready: "Каждую правку ты подтверждаешь отдельно.",
      off: "Папка не настроена: укажи HARNESS_WORKSPACE_DIR в .env.",
      admin_only: "Доступны только агентам администратора.",
    },
    fileAccess: {
      none: "Нет доступа",
      read: "Только чтение",
      write: "Чтение и правка",
    },
  },
  settings: {
    title: "Настройки",
    conversations: "Диалоги",
    files: "Файлы",
    sources: "Источники",
    noFiles: "Здесь появятся файлы, которые ты приложишь к сообщениям.",
    selectAll: "Выбрать всё показанное",
    select: (name: string) => `Выбрать «${name}»`,
    remove: (name: string) => `Удалить «${name}»`,
    removeSelected: (count: number) => `Удалить выбранные: ${count}`,
    removeAll: "Удалить все",
    countConversations: (count: number) =>
      `${count} ${plural(count, "диалог", "диалога", "диалогов")}`,
    countFiles: (count: number) =>
      `${count} ${plural(count, "файл", "файла", "файлов")}`,
    confirm: {
      title: "Удалить навсегда?",
      one: (name: string) => `Удалить «${name}»?`,
      conversations: (count: number, files: number): string => {
        const what = `${count} ${plural(count, "диалог", "диалога", "диалогов")}`;
        const attached = `${files} ${plural(files, "файл", "файла", "файлов")}`;
        return `Будет удалено: ${files ? `${what} и ${attached}` : what}. Вернуть их не получится.`;
      },
      files: (count: number) =>
        `Будет удалено: ${count} ${plural(count, "файл", "файла", "файлов")}. Сообщения останутся, но агент больше не увидит содержимое.`,
      submit: "Удалить",
      pending: "Удаляю…",
      cancel: "Отмена",
    },
  },
  sources: {
    lead: "Подключи свой Confluence и выбери разделы, в которых агент сможет искать.",
    connect: "Подключить",
    reconnect: "Подключить заново",
    disconnect: "Отключить",
    disconnectTitle: "Отключить Confluence?",
    disconnectText:
      "Доступ и выбор разделов будут удалены. Сами страницы в Confluence останутся.",
    notConfigured:
      "Подключение не настроено на сервере. Как это сделать, написано в README.",
    loading: "Загружаю разделы…",
    noSpaces: "В этом Confluence нет доступных тебе разделов.",
    choose: "Отметь разделы, которые можно использовать:",
    personal: "Личный раздел",
    save: "Сохранить",
    saving: "Сохраняю…",
    saved: "Сохранено",
    refresh: "Обновить",
    syncing: (pages: number) =>
      pages > 0 ? `Загружаю страницы, готово: ${pages}` : "Загружаю страницы…",
    synced: (pages: number, time: string) =>
      `${pages} ${plural(pages, "страница", "страницы", "страниц")} · ${time}`,
    failed: "Не получилось загрузить. Попробую снова сам.",
    privacy:
      "Страницы обновляются каждые 15 минут и хранятся на этом сервере. Если отвечает облачная модель, найденные фрагменты уходят ей вместе с вопросом.",
  },
  syncErrors: {
    reconnect_required: "Доступ закончился, подключи Confluence заново",
    confluence_unavailable: "Atlassian не отвечает, скоро попробую снова",
    embeddings_unavailable:
      "Модель эмбеддингов недоступна, скоро попробую снова",
    space_unavailable: "Раздел удалён или больше тебе не виден",
  },
  chat: {
    untitled: "Диалог",
    sources: "Источники",
    foundPages: "Найденные страницы",
    placeholder: "Напиши сообщение",
    earlier: "Показать предыдущие сообщения",
    loading: "Загружаю…",
    empty: "Здесь пока пусто. Напиши первое сообщение.",
    thinking: "Думаю",
    seconds: (count: number) => `${count} с`,
    copy: "Копировать",
    copied: "Скопировано",
    cancelled: "Ответ остановлен.",
    failed: "Не удалось получить ответ. Попробуй ещё раз.",
  },
  models: {
    title: "Модели",
    choose: "Выбрать модель",
    current: (name: string) => `Модель: ${name}`,
    noKey: "Работает без ключа",
    connect: "Подключить ключ",
    manageKey: (name: string) => `Изменить ключ для ${name}`,
    needsKey: (name: string) => `Для ${name} нужен твой ключ.`,
    gone: "Модель, которая вела этот диалог, больше недоступна. Выбери другую.",
    tooLong: (name: string) =>
      `Диалог длинный: ${name} может не увидеть его начало.`,
    tooLarge: (name: string) =>
      `Сообщение большое: ${name} может увидеть его не целиком.`,
    loadFailed: "Не удалось загрузить список моделей.",
  },
  /** Ключи – провайдеры, к которым подключают свой ключ. */
  providers: {
    anthropic: "Anthropic",
  },
  key: {
    title: { anthropic: "Ключ Anthropic" },
    lead: {
      anthropic:
        "Ответы Claude оплачиваются с твоего счёта в Claude Console. Подписка на claude.ai ключ не заменяет.",
    },
    label: "Ключ API",
    storage:
      "Ключ хранится в зашифрованном виде, целиком его больше не увидеть.",
    save: "Проверить и подключить",
    replace: "Проверить и заменить",
    pending: "Подожди…",
    where: "Где взять ключ",
    remove: "Удалить ключ",
    cancel: "Отмена",
  },
  /** Ключи – коды неудачного запуска из harness. */
  failures: {
    model_access:
      "Провайдер больше не принимает твой ключ. Замени его в списке моделей.",
    key_required: "Для этой модели нужен ключ. Подключи его в списке моделей.",
    model_billing:
      "На счёте провайдера закончились деньги или достигнут лимит расходов.",
    model_rate_limit:
      "Слишком много запросов к модели. Подожди минуту и попробуй ещё раз.",
    model_request:
      "Модель не приняла запрос. Возможно, диалог для неё слишком длинный.",
    model_unavailable:
      "Модель сейчас недоступна. Попробуй позже или выбери другую.",
    unknown_model: "Этой модели больше нет. Выбери другую.",
  },
  /** Ключи – причины остановки из событий агента. */
  stopReasons: {
    max_tokens:
      "Ответ обрезан: он достиг предельной длины. Попроси продолжить.",
    max_turns: "Агент сделал слишком много шагов и остановился.",
    refusal: "Модель отказалась отвечать на этот запрос.",
  },
  tool: {
    running: "Выполняется",
    interrupted: "Прервано",
    failed: "Ошибка",
    done: "Готово",
    input: "Запрос",
    output: "Результат",
    change: "Изменение",
  },
  approval: {
    title: "Агент хочет изменить файл. Разрешить?",
    allow: "Разрешить",
    decline: "Отклонить",
    waiting: "Ждёт твоего решения",
    closed: "Вопрос уже закрыт: время вышло или ответ остановлен.",
  },
  /** Ключи – имена инструментов агента. */
  tools: {
    get_current_time: "Смотрю текущее время",
    search_documents: "Ищу в твоих документах",
    list_files: "Смотрю список файлов",
    read_file: "Читаю файл",
    search_files: "Ищу в файлах",
    edit_file: "Правлю файл",
    create_file: "Создаю файл",
  },
  errors: {
    signedOut: "Сессия закончилась, войди заново.",
    notFound: "Диалог не найден: возможно, его удалили.",
    agentNotFound: "Агент не найден: возможно, его удалили.",
    agentRejected:
      "Агент не сохранён: проверь имя и длину инструкции, до 4000 символов.",
    fileNotFound: "Файл не найден: возможно, его удалили.",
    busy: "Агент ещё отвечает на прошлое сообщение. Подожди немного.",
    rejected:
      "Сообщение не принято: оно пустое, слишком длинное или с неподходящим файлом.",
    unavailable: "Сервис временно недоступен. Попробуй ещё раз.",
    offline: "Нет связи с сервером. Проверь, что сервисы запущены.",
    wrongCredentials: "Неверный email или пароль.",
    emailTaken: "Аккаунт с таким email уже есть.",
    invalidCredentials: "Проверь email и пароль.",
    wrongPassword: "Неверный пароль.",
    linkExpired: "Время вышло. Вернись и начни вход через Google заново.",
    googleInterrupted: "Вход через Google прервался. Попробуй ещё раз.",
    googleRejected: "Google не подтвердил вход. Попробуй ещё раз.",
    googleUnavailable:
      "Не получилось связаться с Google. Попробуй позже или войди по паролю.",
    keyRejected:
      "Ключ не подошёл. Проверь, что он скопирован целиком и не отозван.",
    providerUnavailable:
      "Не удалось проверить ключ: провайдер не отвечает. Попробуй позже.",
    confluenceInterrupted:
      "Подключение прервалось. Нажми «Подключить» ещё раз.",
    confluenceUnavailable:
      "Не получилось связаться с Atlassian. Попробуй немного позже.",
    confluenceNoSites:
      "У этого аккаунта Atlassian нет сайта с Confluence. Выбери другой.",
    confluenceExpired: "Доступ к Confluence закончился.",
    confluenceSpaceGone:
      "Один из разделов больше недоступен. Обнови список и выбери снова.",
    accountDisabled: "Этот аккаунт отключён.",
  },
};

/** Остальные словари обязаны содержать те же тексты: это проверяет TypeScript. */
export type Texts = typeof ru;
export type ErrorKey = keyof Texts["errors"];
