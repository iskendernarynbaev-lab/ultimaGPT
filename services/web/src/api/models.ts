import { request } from "./session";
import type { ModelCatalog, Provider } from "./types";

export async function listModels(): Promise<ModelCatalog> {
  return (await request("/api/models")).json();
}

/** Сервер проверит ключ у провайдера и только потом сохранит. */
export async function saveKey(
  provider: Provider,
  apiKey: string,
): Promise<void> {
  await request(`/api/keys/${provider}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export async function deleteKey(provider: Provider): Promise<void> {
  await request(`/api/keys/${provider}`, { method: "DELETE" });
}
