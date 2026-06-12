import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import type { LogEvent } from '../lib/api';
import { useAppStore } from '../store/useAppStore';

interface WSContextValue {
  isConnected: boolean;
  reconnectAttempt: number;
  lastMessage: any;
  latency: number;
  sendMessage: (msg: object) => void;
  events: LogEvent[];
  clearEvents: () => void;
}

const WSContext = createContext<WSContextValue | null>(null);

export function WebSocketProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [isConnected, setIsConnected] = useState(false);
  const [reconnectAttempt, setReconnectAttemptState] = useState(0);
  const [lastMessage, setLastMessage] = useState<any>(null);
  const [events, setEvents] = useState<LogEvent[]>([]);
  const [latency, setLatency] = useState(0);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<number | null>(null);
  const connectingRef = useRef(false);
  const mountedRef = useRef(true);
  const pingStartedAtRef = useRef(0);
  const setStoreConnected = useAppStore((s) => s.setWsConnected);
  const setStoreReconnectAttempt = useAppStore((s) => s.setReconnectAttempt);
  const recordWsEvents = useAppStore((s) => s.recordWsEvents);
  const touch = useAppStore((s) => s.touch);

  const updateConnected = useCallback((value: boolean) => {
    setIsConnected(value);
    setStoreConnected(value);
  }, [setStoreConnected]);

  const updateReconnectAttempt = useCallback((value: number) => {
    setReconnectAttemptState(value);
    setStoreReconnectAttempt(value);
  }, [setStoreReconnectAttempt]);

  const connect = useCallback(() => {
    if (!mountedRef.current) return;
    if (connectingRef.current) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    const token = localStorage.getItem('uba_token') ?? '';
    console.log('[WS] Token present:', Boolean(token));
    if (!token) {
      console.log('[WS] No token, skipping connection');
      updateConnected(false);
      updateReconnectAttempt(0);
      return;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const wsUrl = `${protocol}://${window.location.host}/ws/realtime?token=${encodeURIComponent(token)}`;
    console.log('[WS] Connecting to:', wsUrl);
    connectingRef.current = true;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      if (!mountedRef.current) {
        ws.close(1000, 'App unmounted');
        return;
      }
      console.log('[WS] Connected ✓');
      console.log('[WS] Connection opened, readyState:', ws.readyState);
      connectingRef.current = false;
      updateConnected(true);
      updateReconnectAttempt(0);
    };

    ws.onmessage = (event) => {
      if (!mountedRef.current) return;
      try {
        const data = JSON.parse(event.data);
        touch();
        console.log('[WS] Message type:', data.type, '| count:', data.count);
        if (data.type === 'ping') {
          pingStartedAtRef.current = performance.now();
          ws.send(JSON.stringify({ type: 'pong', ts: new Date().toISOString() }));
          console.log('[WS] Ping → Pong');
          setLatency(Math.round(performance.now() - pingStartedAtRef.current));
          return;
        }
        if (data.type === 'pong') {
          setLatency(Math.round(performance.now() - pingStartedAtRef.current));
          return;
        }
        setLastMessage(data);
        if (data.type === 'events' && Array.isArray(data.data)) {
          console.log('[WS] Received events:', data.data.length, '| Types:', [...new Set(data.data.map((item: LogEvent) => item.event_type))]);
          recordWsEvents(data.count || data.data.length || 0);
          setEvents((prev) => [...data.data.slice().reverse(), ...prev].slice(0, 1000));
          return;
        }
        if (data.type === 'host_status_change') {
          console.log('[WS] Host status change:', data.host, data.status, 'new:', Boolean(data.is_new));
          void queryClient.invalidateQueries({ queryKey: ['hosts'] });
          void queryClient.invalidateQueries({ queryKey: ['stats'] });
        }
      } catch (error) {
        console.error('[WS] Parse error:', error);
      }
    };

    ws.onerror = (event) => {
      console.error('[WS] Error:', event);
      connectingRef.current = false;
    };

    ws.onclose = (event) => {
      console.log('[WS] Close event — code:', event.code, 'reason:', event.reason, 'wasClean:', event.wasClean);
      connectingRef.current = false;
      wsRef.current = null;
      if (!mountedRef.current) return;
      updateConnected(false);

      if (event.code === 4001) {
        console.log('[WS] Auth failure — not reconnecting');
        localStorage.removeItem('uba_token');
        updateReconnectAttempt(0);
        window.location.reload();
        return;
      }

      setReconnectAttemptState((previous) => {
        const attempt = previous + 1;
        const delays = [1000, 2000, 4000, 8000, 15000, 30000];
        const delay = delays[Math.min(attempt - 1, delays.length - 1)];
        console.log('[WS] Scheduling reconnect in', delay, 'ms (attempt', attempt, ')');
        setStoreReconnectAttempt(attempt);
        reconnectTimer.current = window.setTimeout(connect, delay);
        return attempt;
      });
    };
  }, [queryClient, recordWsEvents, setStoreReconnectAttempt, touch, updateConnected, updateReconnectAttempt]);

  useEffect(() => {
    mountedRef.current = true;
    connect();
    const loginHandler = () => connect();
    const reconnectHandler = () => connect();
    window.addEventListener('uba_login', loginHandler);
    window.addEventListener('uba:ws-reconnect', reconnectHandler);
    return () => {
      mountedRef.current = false;
      window.removeEventListener('uba_login', loginHandler);
      window.removeEventListener('uba:ws-reconnect', reconnectHandler);
      if (reconnectTimer.current) window.clearTimeout(reconnectTimer.current);
      wsRef.current?.close(1000, 'App unmount');
    };
  }, [connect]);

  useEffect(() => {
    const token = localStorage.getItem('uba_token');
    if (token && !isConnected && !connectingRef.current && !wsRef.current) {
      connect();
    }
  }, [connect, isConnected]);

  const sendMessage = useCallback((msg: object) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(msg));
    }
  }, []);

  const clearEvents = useCallback(() => setEvents([]), []);

  return (
    <WSContext.Provider value={{ isConnected, reconnectAttempt, lastMessage, latency, sendMessage, events, clearEvents }}>
      {children}
    </WSContext.Provider>
  );
}

export function useWS() {
  const ctx = useContext(WSContext);
  if (!ctx) throw new Error('useWS must be used inside WebSocketProvider');
  return ctx;
}
