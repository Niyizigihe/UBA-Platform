import { useEffect, useRef, useState } from 'react';
import type { LogEvent } from '../lib/api';
import { useAppStore } from '../store/useAppStore';

export function useWebSocket(onEvents: (events: LogEvent[]) => void) {
  const [latency, setLatency] = useState(0);
  const wsRef = useRef<WebSocket | null>(null);
  const connectingRef = useRef(false);
  const onEventsRef = useRef(onEvents);
  const attemptRef = useRef(0);
  const setConnected = useAppStore((s) => s.setWsConnected);
  const setReconnectAttempt = useAppStore((s) => s.setReconnectAttempt);
  const recordWsEvents = useAppStore((s) => s.recordWsEvents);
  const touch = useAppStore((s) => s.touch);

  useEffect(() => {
    onEventsRef.current = onEvents;
  }, [onEvents]);

  useEffect(() => {
    let stopped = false;
    let reconnectTimer: number | undefined;
    const delays = [1000, 2000, 4000, 8000, 16000, 30000];

    const connect = () => {
      if (stopped) return;
      if (connectingRef.current) return;
      if (wsRef.current?.readyState === WebSocket.OPEN) return;

      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const token = localStorage.getItem('uba_token') || '';
      console.log('[WS] Token present:', Boolean(token));
      if (!token) {
        console.log('[WS] No token available. Please log in before connecting WebSocket.');
        setConnected(false);
        setReconnectAttempt(0);
        return;
      }

      const wsUrl = `${protocol}://${window.location.host}/ws/realtime?token=${encodeURIComponent(token)}`;
      console.log('[WS] Connecting to:', wsUrl);
      connectingRef.current = true;
      const socket = new WebSocket(wsUrl);
      wsRef.current = socket;

      socket.onopen = () => {
        connectingRef.current = false;
        attemptRef.current = 0;
        setReconnectAttempt(0);
        setConnected(true);
        console.log('[WS] Connection opened, readyState:', socket.readyState);
      };

      socket.onmessage = (event) => {
        const startedAt = performance.now();
        const message = JSON.parse(event.data);
        touch();
        console.log('[WS] Message type:', message.type, '| count:', message.count);
        if (message.type === 'ping') {
          console.log('[WS] Ping received -> sending pong');
          socket.send(JSON.stringify({ type: 'pong', ts: new Date().toISOString() }));
          setLatency(Math.round(performance.now() - startedAt));
          return;
        }
        if (message.type === 'events') {
          recordWsEvents(message.count || message.data?.length || 0);
          onEventsRef.current(message.data || []);
        }
      };

      socket.onclose = (event) => {
        connectingRef.current = false;
        wsRef.current = null;
        setConnected(false);
        console.log('[WS] Close event - code:', event.code, 'reason:', event.reason, 'wasClean:', event.wasClean);
        if (event.code === 4001) {
          localStorage.removeItem('uba_token');
          setReconnectAttempt(0);
          console.log('[WS] Unauthorized WebSocket. Redirecting to login.');
          window.location.href = '/';
          return;
        }
        if (!stopped) {
          const attempt = attemptRef.current;
          const delay = delays[Math.min(attempt, delays.length - 1)];
          setReconnectAttempt(attempt + 1);
          console.log('[WS] Scheduling reconnect in', delay, 'ms (attempt', attempt + 1, ')');
          attemptRef.current += 1;
          reconnectTimer = window.setTimeout(connect, delay);
        }
      };

      socket.onerror = (event) => {
        console.log('[WS] Error event:', event);
      };
    };

    connect();
    window.addEventListener('uba:ws-reconnect', connect);
    return () => {
      stopped = true;
      window.removeEventListener('uba:ws-reconnect', connect);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      wsRef.current?.close(1000, 'Component unmount');
      wsRef.current = null;
      connectingRef.current = false;
    };
  }, [recordWsEvents, setConnected, setReconnectAttempt, touch]);

  return { latency };
}
