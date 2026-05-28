import React, { Suspense, lazy } from 'react';
import ReactDOM from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import App from './App';
import { ThemeProvider } from './components/ThemeProvider';
import { WebSocketProvider } from './providers/WebSocketProvider';
import './styles.css';

const savedDensity = localStorage.getItem('uba_density') || localStorage.getItem('uba_table_density') || 'normal';
document.documentElement.setAttribute('data-density', savedDensity);
const savedFont = localStorage.getItem('uba_font_size') || 'medium';
document.documentElement.style.setProperty('--font-size-base', savedFont === 'small' ? '0.8rem' : savedFont === 'large' ? '1rem' : '0.875rem');

const Overview = lazy(() => import('./pages/Overview'));
const Realtime = lazy(() => import('./pages/Realtime'));
const ThreatDetection = lazy(() => import('./pages/ThreatDetection'));
const ActivityLogs = lazy(() => import('./pages/ActivityLogs'));
const Hosts = lazy(() => import('./pages/Hosts'));
const UserBehavior = lazy(() => import('./pages/UserBehavior'));
const Network = lazy(() => import('./pages/Network'));
const FileActivity = lazy(() => import('./pages/FileActivity'));
const UsbStorage = lazy(() => import('./pages/UsbStorage'));
const AuthIdentity = lazy(() => import('./pages/AuthIdentity'));
const SystemUsage = lazy(() => import('./pages/SystemUsage'));
const Analytics = lazy(() => import('./pages/Analytics'));
const Settings = lazy(() => import('./pages/Settings'));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false
    }
  }
});

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <BrowserRouter>
          <WebSocketProvider>
            <Suspense fallback={<div className="p-6 text-sm text-slate-500 dark:text-slate-300">Loading...</div>}>
              <Routes>
                <Route element={<App />}>
                  <Route index element={<Navigate to="/overview" replace />} />
                  <Route path="/overview" element={<Overview />} />
                  <Route path="/realtime" element={<Realtime />} />
                  <Route path="/threats" element={<ThreatDetection />} />
                  <Route path="/logs" element={<ActivityLogs />} />
                  <Route path="/hosts" element={<Hosts />} />
                  <Route path="/user-behavior" element={<UserBehavior />} />
                  <Route path="/network" element={<Network />} />
                  <Route path="/files" element={<FileActivity />} />
                  <Route path="/usb" element={<UsbStorage />} />
                  <Route path="/auth" element={<AuthIdentity />} />
                  <Route path="/system-usage" element={<SystemUsage />} />
                  <Route path="/analytics" element={<Analytics />} />
                  <Route path="/settings" element={<Settings />} />
                </Route>
              </Routes>
            </Suspense>
          </WebSocketProvider>
        </BrowserRouter>
      </ThemeProvider>
    </QueryClientProvider>
  </React.StrictMode>
);
