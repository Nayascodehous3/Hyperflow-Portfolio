import {
  DEFAULT_BACKEND_BASE_URL,
  resolveBackendBaseUrl,
} from "./api";
import {
  isIssueListWebSocketEvent,
  isIssueWebSocketEvent,
  type ConnectionState,
  type DebuggingWebSocketEvent,
  type WebSocketChannel,
} from "./types";
import { demoSocketProtocols } from "../../demoAuth";

export const DEFAULT_RECONNECT_BASE_DELAY_MS = 500;
export const DEFAULT_RECONNECT_MAX_DELAY_MS = 15_000;
export const DEFAULT_MAX_RECONNECT_ATTEMPTS = 8;

export interface DebuggingWebSocketOptions {
  channel: WebSocketChannel;
  baseUrl?: string;
  port?: number;
  reconnectBaseDelayMs?: number;
  reconnectMaxDelayMs?: number;
  maxReconnectAttempts?: number;
  createSocket?: (url: string) => WebSocket;
  onEvent?: (event: DebuggingWebSocketEvent) => void;
  onStateChange?: (state: ConnectionState) => void;
  onReconnected?: () => void | Promise<void>;
  onError?: (error: Error) => void;
}

export function buildDebuggingWebSocketUrl(
  channel: WebSocketChannel,
  baseUrl = DEFAULT_BACKEND_BASE_URL,
  port?: number,
): string {
  const url = resolveBackendBaseUrl(baseUrl, port);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  const route =
    channel.kind === "issues"
      ? "/api/issues/ws"
      : `/api/issues/${encodeURIComponent(channel.issueId)}/ws`;
  if (channel.kind === "issue") {
    if (
      !channel.issueId ||
      channel.issueId === "." ||
      channel.issueId === ".." ||
      /[\\/\u0000-\u001f\u007f]/.test(channel.issueId)
    ) {
      throw new TypeError("The debugging issue ID is invalid.");
    }
  }
  const basePath = url.pathname.replace(/\/+$/, "");
  url.pathname = `${basePath}${route}`;
  return url.toString();
}

function browserSocketFactory(url: string): WebSocket {
  if (typeof WebSocket === "undefined") {
    throw new Error("The browser WebSocket API is not available.");
  }
  return new WebSocket(url, demoSocketProtocols());
}

function validateReconnectOptions(
  baseDelay: number,
  maxDelay: number,
  maxAttempts: number,
): void {
  if (!Number.isInteger(baseDelay) || baseDelay < 1) {
    throw new RangeError("Reconnect base delay must be a positive integer.");
  }
  if (!Number.isInteger(maxDelay) || maxDelay < baseDelay) {
    throw new RangeError(
      "Reconnect maximum delay must be at least the base delay.",
    );
  }
  if (
    !Number.isInteger(maxAttempts) ||
    maxAttempts < 1 ||
    maxAttempts > 20
  ) {
    throw new RangeError("Reconnect attempts must be between 1 and 20.");
  }
}

export class DebuggingWebSocketClient {
  private readonly url: string;
  private readonly channel: WebSocketChannel;
  private readonly createSocket: (url: string) => WebSocket;
  private readonly reconnectBaseDelayMs: number;
  private readonly reconnectMaxDelayMs: number;
  private readonly maxReconnectAttempts: number;
  private readonly callbacks: Pick<
    DebuggingWebSocketOptions,
    "onEvent" | "onStateChange" | "onReconnected" | "onError"
  >;
  private socket: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectAttempts = 0;
  private connectedOnce = false;
  private stopRequested = false;
  private disposed = false;
  private state: ConnectionState = "disconnected";

  constructor(options: DebuggingWebSocketOptions) {
    this.channel = options.channel;
    this.url = buildDebuggingWebSocketUrl(
      options.channel,
      options.baseUrl,
      options.port,
    );
    this.createSocket = options.createSocket ?? browserSocketFactory;
    this.reconnectBaseDelayMs =
      options.reconnectBaseDelayMs ?? DEFAULT_RECONNECT_BASE_DELAY_MS;
    this.reconnectMaxDelayMs =
      options.reconnectMaxDelayMs ?? DEFAULT_RECONNECT_MAX_DELAY_MS;
    this.maxReconnectAttempts =
      options.maxReconnectAttempts ?? DEFAULT_MAX_RECONNECT_ATTEMPTS;
    validateReconnectOptions(
      this.reconnectBaseDelayMs,
      this.reconnectMaxDelayMs,
      this.maxReconnectAttempts,
    );
    this.callbacks = {
      onEvent: options.onEvent,
      onStateChange: options.onStateChange,
      onReconnected: options.onReconnected,
      onError: options.onError,
    };
  }

  connect(): void {
    if (this.disposed || this.socket !== null || this.reconnectTimer !== null) {
      return;
    }
    this.stopRequested = false;
    this.reconnectAttempts = 0;
    this.openSocket();
  }

  disconnect(): void {
    if (this.disposed) return;
    this.stopRequested = true;
    this.clearReconnectTimer();
    const socket = this.socket;
    if (socket !== null) socket.close(1000, "Client disconnected.");
    this.socket = null;
    this.setState("disconnected");
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.stopRequested = true;
    this.clearReconnectTimer();
    const socket = this.socket;
    if (socket !== null) socket.close(1000, "Client disposed.");
    this.socket = null;
    this.setState("disposed");
  }

  private openSocket(): void {
    if (this.disposed || this.stopRequested || this.socket !== null) return;
    this.setState(this.connectedOnce ? "reconnecting" : "connecting");

    let socket: WebSocket;
    try {
      socket = this.createSocket(this.url);
    } catch {
      this.reportError("Could not open the debugging WebSocket.");
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;

    socket.addEventListener("open", () => {
      if (this.socket !== socket || this.disposed || this.stopRequested) {
        socket.close();
        return;
      }
      const reconnected = this.connectedOnce;
      this.connectedOnce = true;
      this.reconnectAttempts = 0;
      this.setState("connected");
      if (reconnected) this.notifyReconnected();
    });

    socket.addEventListener("message", (event) => {
      if (this.socket !== socket || this.disposed) return;
      this.handleMessage(event.data);
    });

    socket.addEventListener("error", () => {
      if (this.socket === socket && !this.disposed) {
        this.reportError("The debugging WebSocket encountered an error.");
      }
    });

    socket.addEventListener("close", () => {
      if (this.socket === socket) this.socket = null;
      if (this.disposed) {
        this.setState("disposed");
      } else if (this.stopRequested) {
        this.setState("disconnected");
      } else if (this.socket === null) {
        this.scheduleReconnect();
      }
    });
  }

  private handleMessage(data: unknown): void {
    if (typeof data !== "string") {
      this.reportError("Ignored a non-text debugging WebSocket event.");
      return;
    }

    let value: unknown;
    try {
      value = JSON.parse(data);
    } catch {
      this.reportError("Ignored malformed debugging WebSocket JSON.");
      return;
    }

    if (this.channel.kind === "issues") {
      if (!isIssueListWebSocketEvent(value)) {
        this.reportError("Ignored an invalid debugging WebSocket event.");
        return;
      }
      this.callbacks.onEvent?.(value);
      return;
    }

    if (!isIssueWebSocketEvent(value)) {
      this.reportError("Ignored an invalid debugging WebSocket event.");
      return;
    }
    this.callbacks.onEvent?.(value);
  }

  private scheduleReconnect(): void {
    if (
      this.disposed ||
      this.stopRequested ||
      this.reconnectTimer !== null ||
      this.socket !== null
    ) {
      return;
    }
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      this.setState("disconnected");
      return;
    }

    this.reconnectAttempts += 1;
    const delay = Math.min(
      this.reconnectBaseDelayMs * 2 ** (this.reconnectAttempts - 1),
      this.reconnectMaxDelayMs,
    );
    this.setState("reconnecting");
    this.reconnectTimer = globalThis.setTimeout(() => {
      this.reconnectTimer = null;
      this.openSocket();
    }, delay);
  }

  private notifyReconnected(): void {
    try {
      const recovery = this.callbacks.onReconnected?.();
      void Promise.resolve(recovery).catch(() => {
        this.reportError("REST recovery after WebSocket reconnect failed.");
      });
    } catch {
      this.reportError("REST recovery after WebSocket reconnect failed.");
    }
  }

  private reportError(message: string): void {
    this.callbacks.onError?.(new Error(message));
  }

  private setState(state: ConnectionState): void {
    if (this.state === state) return;
    this.state = state;
    this.callbacks.onStateChange?.(state);
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      globalThis.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}

export function createIssueListWebSocket(
  options: Omit<DebuggingWebSocketOptions, "channel">,
): DebuggingWebSocketClient {
  return new DebuggingWebSocketClient({
    ...options,
    channel: { kind: "issues" },
  });
}

export function createIssueWebSocket(
  issueId: string,
  options: Omit<DebuggingWebSocketOptions, "channel">,
): DebuggingWebSocketClient {
  return new DebuggingWebSocketClient({
    ...options,
    channel: { kind: "issue", issueId },
  });
}
