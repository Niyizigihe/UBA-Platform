import { Outlet } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { WifiOff } from 'lucide-react';
import Login from './components/Login';
import CommandPalette from './components/CommandPalette';
import Sidebar from './components/layout/Sidebar';
import TopBar from './components/layout/TopBar';
import { getCurrentUser } from './lib/api';
import { useWS } from './providers/WebSocketProvider';

export default function App() {
  const [authenticated, setAuthenticated] = useState(() => Boolean(localStorage.getItem('uba_token')));
  const [checkingAuth, setCheckingAuth] = useState(authenticated);
  const { isConnected, reconnectAttempt } = useWS();
  const showReconnectBanner = authenticated && reconnectAttempt > 0 && !isConnected;

  useEffect(() => {
    console.log('[App] UBA Platform starting...');
    console.log('[App] API URL:', (import.meta as any).env?.VITE_API_URL || '/api');
    console.log('[App] WS URL:', (import.meta as any).env?.VITE_WS_URL || '/ws/realtime');
    console.log('[App] Auth token present:', Boolean(localStorage.getItem('uba_token')));
    if (!authenticated) return;
    getCurrentUser()
      .then(() => setCheckingAuth(false))
      .catch(() => {
        localStorage.removeItem('uba_token');
        setAuthenticated(false);
        setCheckingAuth(false);
      });
  }, [authenticated]);

  if (checkingAuth) {
    return <div className="flex min-h-screen items-center justify-center bg-gray-50 text-gray-700 dark:bg-gray-950 dark:text-gray-100">Checking session...</div>;
  }

  if (!authenticated) {
    return <Login onLogin={() => setAuthenticated(true)} />;
  }

  return (
    <div className="flex min-h-screen flex-col bg-gray-50 text-gray-900 dark:bg-gray-950 dark:text-gray-100">
      <CommandPalette />
      {showReconnectBanner && (
        <div className="z-50 flex w-full shrink-0 items-center justify-center gap-2 bg-red-600 py-2 text-center text-sm text-white">
          <WifiOff size={14} />
          <span>Connection lost - attempting to reconnect (attempt {reconnectAttempt})...</span>
          <button
            type="button"
            className="ml-2 underline"
            onClick={() => window.dispatchEvent(new Event('uba:ws-reconnect'))}
          >
            Retry now
          </button>
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <Sidebar />
        <div className="ml-16 flex min-h-0 flex-1 flex-col lg:ml-[220px]">
          <TopBar />
          <main className="flex-1 overflow-auto p-4 lg:p-6">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}
