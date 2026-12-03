import * as Y from "yjs";
import {
  Awareness,
  applyAwarenessUpdate,
  encodeAwarenessUpdate,
  removeAwarenessStates,
} from "y-protocols/awareness";
import { liveRoomSocketProtocols, liveRoomWebSocketUrl } from "./api";

export type LiveConnectionStatus = "connecting" | "syncing" | "connected" | "reconnecting" | "error";

export interface LiveConnectionState {
  status: LiveConnectionStatus;
  connectedCount: number;
  error: string;
}

type OutgoingUpdate = { type: "doc.update" | "awareness.update"; update: string };

function encode(update: Uint8Array) {
  let binary = "";
  for (const byte of update) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function decode(value: unknown): Uint8Array | null {
  if (typeof value !== "string" || value.length > 512 * 1024) return null;
  try {
    const binary = atob(value);
    return Uint8Array.from(binary, (character) => character.charCodeAt(0));
  } catch {
    return null;
  }
}

export class LiveCollaborationProvider {
  readonly awareness: Awareness;
  private socket: WebSocket | null = null;
  private destroyed = false;
  private ready = false;
  private reconnectTimer: number | undefined;
  private pending: OutgoingUpdate[] = [];
  private listeners = new Set<(state: LiveConnectionState) => void>();
  private currentState: LiveConnectionState = { status: "connecting", connectedCount: 0, error: "" };

  private readonly onDocumentUpdate = (update: Uint8Array, origin: unknown) => {
    if (origin === this) return;
    this.sendOrQueue({ type: "doc.update", update: encode(update) });
  };

  private readonly onAwarenessUpdate = (
    changes: { added: number[]; updated: number[]; removed: number[] },
    origin: unknown,
  ) => {
    if (origin === this) return;
    const changedClients = [...changes.added, ...changes.updated, ...changes.removed];
    if (!changedClients.length) return;
    this.sendOrQueue({
      type: "awareness.update",
      update: encode(encodeAwarenessUpdate(this.awareness, changedClients)),
    });
  };

  constructor(
    private readonly roomId: string,
    private readonly document: Y.Doc,
    user: { name: string; color: string; colorLight: string },
  ) {
    this.awareness = new Awareness(document);
    this.awareness.setLocalStateField("user", user);
    document.on("update", this.onDocumentUpdate);
    this.awareness.on("update", this.onAwarenessUpdate);
    this.connect();
  }

  get state() {
    return this.currentState;
  }

  subscribe(listener: (state: LiveConnectionState) => void) {
    this.listeners.add(listener);
    listener(this.currentState);
    return () => this.listeners.delete(listener);
  }

  private setState(next: Partial<LiveConnectionState>) {
    this.currentState = { ...this.currentState, ...next };
    this.listeners.forEach((listener) => listener(this.currentState));
  }

  private sendOrQueue(message: OutgoingUpdate) {
    if (this.ready && this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    } else {
      this.pending.push(message);
    }
  }

  private connect() {
    if (this.destroyed) return;
    this.ready = false;
    this.setState({ status: this.currentState.connectedCount ? "reconnecting" : "connecting", error: "" });

    let socket: WebSocket;
    try {
      socket = new WebSocket(liveRoomWebSocketUrl(this.roomId), liveRoomSocketProtocols());
    } catch {
      this.setState({ status: "error", error: "Could not open the live coding connection." });
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;
    socket.addEventListener("open", () => {
      if (!this.destroyed && this.socket === socket) this.setState({ status: "syncing" });
    });
    socket.addEventListener("message", (event: MessageEvent<string>) => this.receive(event.data));
    socket.addEventListener("close", (event: CloseEvent) => {
      if (this.destroyed || this.socket !== socket) return;
      this.ready = false;
      removeAwarenessStates(this.awareness, [this.document.clientID], this);
      const detail = event.reason || (event.code === 1006
        ? "The room connection closed before syncing. Check the host URL, backend, and WebSocket origin allowlist."
        : this.currentState.error);
      this.setState({ status: "reconnecting", connectedCount: 0, error: detail });
      this.scheduleReconnect();
    });
    socket.addEventListener("error", () => {
      if (!this.destroyed) this.setState({ status: "error", error: "The live coding server could not be reached. Check that the invite URL points to the host computer." });
    });
  }

  private scheduleReconnect() {
    if (this.destroyed || this.reconnectTimer !== undefined) return;
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = undefined;
      this.connect();
    }, 1500);
  }

  private receive(raw: string) {
    let message: unknown;
    try {
      message = JSON.parse(raw);
    } catch {
      return;
    }
    if (!message || typeof message !== "object" || !("type" in message)) return;
    const frame = message as { type: string; update?: unknown; connected_count?: unknown; message?: unknown };

    if (frame.type === "doc.update") {
      const update = decode(frame.update);
      if (update) Y.applyUpdate(this.document, update, this);
    } else if (frame.type === "awareness.update") {
      const update = decode(frame.update);
      if (update) applyAwarenessUpdate(this.awareness, update, this);
    } else if (frame.type === "room.ready") {
      if (typeof frame.connected_count === "number") {
        this.setState({ connectedCount: frame.connected_count });
      }
      this.ready = true;
      const queued = this.pending;
      this.pending = [];
      queued.forEach((item) => this.sendOrQueue(item));
      this.sendOrQueue({
        type: "awareness.update",
        update: encode(encodeAwarenessUpdate(this.awareness, [this.document.clientID])),
      });
      this.setState({ status: "connected", error: "" });
    } else if ((frame.type === "presence.changed" || frame.type === "room.joined") && typeof frame.connected_count === "number") {
      this.setState({ connectedCount: frame.connected_count });
    } else if (frame.type === "error" && typeof frame.message === "string") {
      this.setState({ error: frame.message });
    }
  }

  destroy() {
    // Share the local awareness removal before closing so connected editors
    // remove this participant's name and cursor immediately.
    removeAwarenessStates(this.awareness, [this.document.clientID], "disconnect");
    this.destroyed = true;
    this.ready = false;
    if (this.reconnectTimer !== undefined) window.clearTimeout(this.reconnectTimer);
    this.document.off("update", this.onDocumentUpdate);
    this.awareness.off("update", this.onAwarenessUpdate);
    this.awareness.destroy();
    this.socket?.close();
    this.socket = null;
    this.listeners.clear();
  }
}
