import type { AgentColor } from "../agents/colors";
import { request } from "./session";

const PATH = "/api/agents";
const JSON_HEADERS = { "Content-Type": "application/json" };

/** Файлы проекта. write включает чтение, каждую правку подтверждает человек. */
export type FileAccess = "none" | "read" | "write";

export interface AgentSettings {
  name: string;
  color: AgentColor;
  instructions: string;
  /** id модели из каталога. */
  model: string;
  search_documents: boolean;
  files: FileAccess;
}

export interface Agent extends AgentSettings {
  id: string;
}

export async function listAgents(): Promise<Agent[]> {
  return (await request(PATH)).json();
}

/** Создать агента, а при известном id – изменить. */
export async function saveAgent(
  id: string | null,
  settings: AgentSettings,
): Promise<Agent> {
  const response = await request(id ? `${PATH}/${id}` : PATH, {
    method: id ? "PUT" : "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify(settings),
  });
  return response.json();
}

export async function deleteAgent(id: string): Promise<void> {
  await request(`${PATH}/${id}`, { method: "DELETE" });
}
