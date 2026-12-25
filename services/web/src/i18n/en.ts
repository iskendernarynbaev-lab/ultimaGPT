import type { Texts } from "./ru";

export const en: Texts = {
  language: "Interface language",
  retry: "Try again",
  auth: {
    loginTitle: "Welcome back",
    loginLead: "Log in to pick up where you left off.",
    registerTitle: "Create your account",
    registerLead: "Your chats are saved and only you can see them.",
    email: "Email",
    password: "Password",
    passwordHint: (min) => `At least ${min} characters`,
    login: "Log in",
    register: "Create account",
    toRegister: "No account yet? Create one",
    toLogin: "Already have an account? Log in",
    or: "or",
    google: "Continue with Google",
    linkTitle: "Connect Google",
    linkLead:
      "An account with this email already exists. Enter its password once, then you can use Google to log in.",
    link: "Connect and log in",
    linkCancel: "Back to login",
  },
  sidebar: {
    open: "Open chat list",
    close: "Close chat list",
    title: "Chats",
    create: "New chat",
    search: "Search chats",
    remove: (title) => `Delete chat “${title}”`,
    confirmRemove: "Delete?",
    nothingFound: "Nothing found",
    empty: "Your chats will appear here",
    refresh: "Refresh list",
    more: "Show more",
    logout: "Log out",
  },
  home: {
    title: "What are we building?",
    lead: "Describe the task in your own words or paste the code you need help with.",
    placeholder: "For example: check that an email is valid",
    hint: "Enter to send, Shift + Enter for a new line",
    suggestions: [
      { label: "Write a function", text: "Write a Python function that " },
      {
        label: "Explain code",
        text: "Explain step by step what this code does:\n\n",
      },
      { label: "Find a bug", text: "Find the bug and suggest a fix:\n\n" },
      { label: "Write SQL", text: "Write a PostgreSQL query that " },
    ],
  },
  composer: {
    label: "Message",
    send: "Send",
    stop: "Stop the reply",
  },
  chat: {
    untitled: "Chat",
    placeholder: "Write a message",
    earlier: "Show earlier messages",
    loading: "Loading…",
    empty: "Nothing here yet. Write the first message.",
    thinking: "Thinking",
    seconds: (count) => `${count}s`,
    copy: "Copy",
    copied: "Copied",
    cancelled: "Reply stopped.",
    failed: "Couldn't get a reply. Try again.",
  },
  models: {
    title: "Models",
    choose: "Choose a model",
    current: (name) => `Model: ${name}`,
    noKey: "Works without a key",
    connect: "Connect a key",
    manageKey: (name) => `Change the key for ${name}`,
    needsKey: (name) => `${name} needs your key.`,
    gone: "The model used in this chat is no longer available. Choose another one.",
    tooLong: (name) => `This chat is long: ${name} may not see its beginning.`,
    loadFailed: "Couldn't load the list of models.",
  },
  providers: {
    anthropic: "Anthropic",
  },
  key: {
    title: { anthropic: "Anthropic key" },
    lead: {
      anthropic:
        "Claude's replies are billed to your Claude Console account. A claude.ai subscription doesn't replace the key.",
    },
    label: "API key",
    storage: "The key is stored encrypted and is never shown in full again.",
    save: "Check and connect",
    replace: "Check and replace",
    pending: "One moment…",
    where: "Where to get a key",
    remove: "Delete key",
    cancel: "Cancel",
  },
  failures: {
    model_access:
      "The provider no longer accepts your key. Replace it in the model list.",
    key_required: "This model needs a key. Connect it in the model list.",
    model_billing:
      "Your provider account is out of credits or has hit its spending limit.",
    model_rate_limit:
      "Too many requests to the model. Wait a minute and try again.",
    model_request:
      "The model didn't accept the request. The chat may be too long for it.",
    model_unavailable:
      "The model is unavailable right now. Try later or choose another one.",
    unknown_model: "This model no longer exists. Choose another one.",
  },
  stopReasons: {
    max_tokens:
      "The reply was cut off at the length limit. Ask the agent to continue.",
    max_turns: "The agent took too many steps and stopped.",
    refusal: "The model declined to answer this request.",
  },
  tool: {
    running: "Running",
    interrupted: "Interrupted",
    failed: "Failed",
    done: "Done",
    input: "Input",
    output: "Result",
  },
  tools: {
    get_current_time: "Checking the current time",
  },
  errors: {
    signedOut: "Your session has ended. Log in again.",
    notFound: "Chat not found. It may have been deleted.",
    busy: "The agent is still answering your last message. Wait a moment.",
    rejected: "Message not accepted: it's empty or too long.",
    unavailable: "The service is temporarily unavailable. Try again.",
    offline: "Can't reach the server. Check that the services are running.",
    wrongCredentials: "Incorrect email or password.",
    emailTaken: "An account with this email already exists.",
    invalidCredentials: "Check your email and password.",
    wrongPassword: "Incorrect password.",
    linkExpired: "This took too long. Go back and start with Google again.",
    googleInterrupted: "Google login was interrupted. Try again.",
    googleRejected: "Google didn't confirm the login. Try again.",
    googleUnavailable:
      "Couldn't reach Google. Try later or log in with your password.",
    keyRejected:
      "This key didn't work. Check that it's copied in full and not revoked.",
    providerUnavailable:
      "Couldn't check the key: the provider isn't responding. Try later.",
    accountDisabled: "This account is disabled.",
  },
};
