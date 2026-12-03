const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
import { authorizedFetch, demoSocketProtocols } from "../../demoAuth";

export class LiveCollaborationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "LiveCollaborationError";
  }
}

export async function createLiveRoom(): Promise<string> {
  let response: Response;
  try {
    response = await authorizedFetch(`${apiBase}/api/live-collaboration/rooms`, {
      method: "POST",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new LiveCollaborationError("Could not reach HyperFlow. Start the backend, then try again.");
  }
  const payload = await response.json().catch(() => null) as { room_id?: string; detail?: string } | null;
  if (!response.ok || !payload?.room_id) {
    throw new LiveCollaborationError(payload?.detail ?? `Could not create a live room (${response.status}).`);
  }
  return payload.room_id;
}

export function liveRoomWebSocketUrl(roomId: string): string {
  const base = apiBase || window.location.origin;
  const url = new URL(base, window.location.href);
  if (url.protocol === "https:") url.protocol = "wss:";
  else if (url.protocol === "http:") url.protocol = "ws:";
  url.pathname = `/ws/live-collaboration/${encodeURIComponent(roomId)}`;
  url.search = "";
  return url.toString();
}

export function liveRoomSocketProtocols(): string[] | undefined { return demoSocketProtocols(); }
