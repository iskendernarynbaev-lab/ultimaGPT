import type { Texts } from "./ru";

function counted(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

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
    language: "Language",
    account: (email) => `Account ${email}`,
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
  files: {
    title: "Files",
    attach: "Attach a file",
    hint: "Attach text files, up to 1 MB in total",
    remove: (name) => `Remove ${name}`,
    download: (name) => `Download ${name}`,
    downloadFailed: (name) => `Couldn't download ${name}.`,
    deleted: "deleted",
    close: "Close",
    size: (bytes) =>
      bytes < 1024 * 1024
        ? `${Math.max(1, Math.round(bytes / 1024))} KB`
        : `${(bytes / 1024 / 1024).toFixed(1)} MB`,
    problems: {
      tooLarge: (name) =>
        `${name} wasn't attached: files can take up to 1 MB in total.`,
      tooMany: (name) =>
        `${name} wasn't attached: a message can have up to 10 files.`,
      notText: (name) => `${name} wasn't attached: it isn't UTF-8 text.`,
      empty: (name) => `${name} wasn't attached: the file is empty.`,
    },
  },
  agents: {
    title: "Agents",
    create: "Create an agent",
    all: "All agents",
    loading: "Loading agents…",
    empty: "No agents yet. Create the first one: a name is enough.",
    noInstructions: "No instructions",
    agent: (name) => `Agent ${name}`,
    edit: (name) => `Edit agent ${name}`,
    remove: (name) => `Delete agent ${name}`,
    removeTitle: (name) => `Delete agent “${name}”?`,
    removeText:
      "Its chats will stay, but the usual assistant will answer in them.",
    ask: "Message the agent",
    modelGone:
      "This agent’s model is no longer available. Choose another one in its settings.",
    chooseModel:
      "This agent’s model is no longer available. Choose another one below.",
    submit: "Create",
    save: "Save",
    newTitle: "Who are we creating?",
    greeting: (name) => `Hi, I’m ${name}`,
    lead: "Give your agent a name. Adjust the rest below or leave it as it is.",
    editLead: "Changes also apply to chats you have already started.",
    name: "Agent name",
    namePlaceholder: "For example: Lawyer",
    color: "Color",
    colors: {
      violet: "Violet",
      sky: "Sky blue",
      mint: "Mint",
      amber: "Amber",
      rose: "Rose",
    },
    instructions: "Instructions",
    instructionsPlaceholder:
      "Answer only from the documents and cite the contract clause",
    model: "Model",
    modelHint: "What does the thinking for this agent.",
    documents: "Documents",
    documentsHint: "Confluence pages you connected to search.",
    documentsSwitch: "Search documents",
    files: "Project files",
    filesHint: {
      ready: "You approve every change separately.",
      off: "No folder is set: add HARNESS_WORKSPACE_DIR to .env.",
      admin_only: "Only for agents of an administrator.",
    },
    fileAccess: {
      none: "No access",
      read: "Read only",
      write: "Read and edit",
    },
  },
  settings: {
    title: "Settings",
    conversations: "Chats",
    files: "Files",
    sources: "Sources",
    noFiles: "Files you attach to messages will appear here.",
    selectAll: "Select everything shown",
    select: (name) => `Select “${name}”`,
    remove: (name) => `Delete “${name}”`,
    removeSelected: (count) => `Delete selected: ${count}`,
    removeAll: "Delete all",
    countConversations: (count) => counted(count, "chat"),
    countFiles: (count) => counted(count, "file"),
    confirm: {
      title: "Delete forever?",
      one: (name) => `Delete “${name}”?`,
      conversations: (count, files) =>
        `This will delete ${counted(count, "chat")}${files ? ` and ${counted(files, "file")}` : ""}. You can't undo this.`,
      files: (count) =>
        `This will delete ${counted(count, "file")}. Your messages stay, but the agent will no longer see the contents.`,
      submit: "Delete",
      pending: "Deleting…",
      cancel: "Cancel",
    },
  },
  sources: {
    lead: "Connect your Confluence and choose the spaces the agent may search.",
    connect: "Connect",
    reconnect: "Reconnect",
    disconnect: "Disconnect",
    disconnectTitle: "Disconnect Confluence?",
    disconnectText:
      "Your access and selected spaces will be deleted. The pages stay in Confluence.",
    notConfigured:
      "This server isn't set up for Confluence yet. See the README for instructions.",
    loading: "Loading spaces…",
    noSpaces: "There are no spaces you can see in this Confluence.",
    choose: "Select the spaces that may be used:",
    personal: "Personal space",
    save: "Save",
    saving: "Saving…",
    saved: "Saved",
    refresh: "Refresh",
    syncing: (pages) =>
      pages > 0 ? `Loading pages, ${pages} ready` : "Loading pages…",
    synced: (pages, time) =>
      `${pages} ${pages === 1 ? "page" : "pages"} · ${time}`,
    failed: "Couldn't load the pages. I'll try again.",
    privacy:
      "Pages are refreshed every 15 minutes and stored on this server. If a cloud model answers, the passages found are sent to it with your question.",
  },
  syncErrors: {
    reconnect_required: "Access has ended, reconnect Confluence",
    confluence_unavailable: "Atlassian isn't responding, retrying soon",
    embeddings_unavailable: "The embedding model is unavailable, retrying soon",
    space_unavailable: "This space was deleted or is no longer visible to you",
  },
  chat: {
    untitled: "Chat",
    sources: "Sources",
    foundPages: "Pages found",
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
    tooLarge: (name) => `This message is large: ${name} may not see all of it.`,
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
    change: "Change",
  },
  approval: {
    title: "The agent wants to change a file. Allow it?",
    allow: "Allow",
    decline: "Decline",
    waiting: "Waiting for your decision",
    closed: "This question is closed: time ran out or the reply was stopped.",
  },
  tools: {
    get_current_time: "Checking the current time",
    search_documents: "Searching your documents",
    list_files: "Looking at the list of files",
    read_file: "Reading a file",
    search_files: "Searching the files",
    edit_file: "Editing a file",
    create_file: "Creating a file",
  },
  errors: {
    signedOut: "Your session has ended. Log in again.",
    notFound: "Chat not found. It may have been deleted.",
    agentNotFound: "Agent not found: it may have been deleted.",
    agentRejected:
      "The agent was not saved: check its name and keep instructions under 4000 characters.",
    fileNotFound: "File not found. It may have been deleted.",
    busy: "The agent is still answering your last message. Wait a moment.",
    rejected:
      "Message not accepted: it's empty, too long or has an unsuitable file.",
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
    confluenceInterrupted:
      "The connection was interrupted. Click Connect again.",
    confluenceUnavailable: "Couldn't reach Atlassian. Try again a bit later.",
    confluenceNoSites:
      "This Atlassian account has no Confluence site. Choose another one.",
    confluenceExpired: "Access to Confluence has ended.",
    confluenceSpaceGone:
      "One of the spaces is no longer available. Refresh the list and choose again.",
    accountDisabled: "This account is disabled.",
  },
};
