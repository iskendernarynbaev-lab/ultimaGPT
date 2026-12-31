import { request } from "./session";

/** off: папка проекта не настроена. admin_only: она не для этого пользователя. */
export type WorkspaceStatus = "ready" | "off" | "admin_only";

export async function getWorkspaceStatus(): Promise<WorkspaceStatus> {
  return (await (await request("/api/workspace")).json()).status;
}

/** Ответить агенту, который ждёт согласия посреди ответа. */
export async function answerApproval(
  id: string,
  allowed: boolean,
): Promise<void> {
  await request(`/api/approvals/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ allowed }),
  });
}
