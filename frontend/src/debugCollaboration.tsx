import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { openDebugSocket, sendDebugEvent, type DebugEventType, type DebugSocketEvent } from "./api";

interface ReceivedDebugEvent extends DebugSocketEvent {
  receivedAt: number;
}

interface DebugCollaborationValue {
  status: string;
  connectedCount: number;
  lastEvent: ReceivedDebugEvent | null;
  publish: (type: DebugEventType, issueId: string) => boolean;
}

const DebugCollaborationContext = createContext<DebugCollaborationValue | null>(null);

export function DebugCollaborationProvider({ children }: { children: ReactNode }) {
  const socketRef = useRef<WebSocket | null>(null);
  const [connected, setConnected] = useState(false);
  const [connectedCount, setConnectedCount] = useState(0);
  const [lastEvent, setLastEvent] = useState<ReceivedDebugEvent | null>(null);

  useEffect(() => {
    let active = true;
    let reconnectTimer: number | undefined;
    let socket: WebSocket | null = null;

    const connect = () => {
      if (!active) return;
      try {
        socket = openDebugSocket((message) => {
          if (!active) return;
          if (message.type === "presence.changed" && typeof message.connected_count === "number") {
            setConnectedCount(message.connected_count);
          }
          setLastEvent({ ...message, receivedAt: Date.now() });
        });
      } catch {
        setConnected(false);
        reconnectTimer = window.setTimeout(connect, 2000);
        return;
      }

      socketRef.current = socket;
      socket.addEventListener("open", () => {
        if (!active) return;
        setConnected(true);
        setLastEvent({ type: "connection.opened", receivedAt: Date.now() });
      });
      socket.addEventListener("close", () => {
        if (!active) return;
        setConnected(false);
        setConnectedCount(0);
        if (socketRef.current === socket) socketRef.current = null;
        reconnectTimer = window.setTimeout(connect, 2000);
      });
      socket.addEventListener("error", () => setConnected(false));
    };

    connect();
    return () => {
      active = false;
      if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer);
      socketRef.current = null;
      socket?.close();
    };
  }, []);

  const publish = useCallback((type: DebugEventType, issueId: string) =>
    sendDebugEvent(socketRef.current, type, issueId), []);

  const value = useMemo<DebugCollaborationValue>(() => ({
    status: connected
      ? `${Math.max(0, connectedCount - 1)} teammate${connectedCount === 2 ? "" : "s"} online`
      : "Reconnecting to live updates…",
    connectedCount,
    lastEvent,
    publish,
  }), [connected, connectedCount, lastEvent, publish]);

  return <DebugCollaborationContext.Provider value={value}>{children}</DebugCollaborationContext.Provider>;
}

export function useDebugCollaboration() {
  const value = useContext(DebugCollaborationContext);
  if (!value) throw new Error("useDebugCollaboration must be used inside DebugCollaborationProvider.");
  return value;
}
