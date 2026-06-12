import axios from 'axios';

export type Severity = 'info' | 'low' | 'medium' | 'high' | 'critical';

export interface LogEvent {
  timestamp: string;
  host: string;
  username: string;
  event_id: number;
  event_type: string;
  severity: Severity;
  ip?: string;
  process?: string;
  file?: string;
  path?: string;
  domain?: string;
  website?: string;
  url?: string;
  exact_url?: string;
  page_title?: string;
  url_confidence?: string;
  file_action?: string;
  folder?: string;
  device_name?: string;
  device_class?: string;
  device_instance_id?: string;
  explanation?: string;
  activity_type?: string;
  hidden_by_default?: boolean;
  description: string;
  raw: Record<string, unknown>;
}

export const api = axios.create({ baseURL: '/api' });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('uba_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  console.log('[API]', config.method?.toUpperCase(), config.url, '| Auth:', Boolean(config.headers.Authorization));
  return config;
});

api.interceptors.response.use(
  (response) => {
    console.log('[API] Response:', response.status, response.config.url);
    return response;
  },
  (error) => {
    console.error('[API] Error:', error.response?.status, error.config?.url, error.response?.data?.detail);
    if (error.response?.status === 401) {
      localStorage.removeItem('uba_token');
      if (!window.location.pathname.includes('/login')) window.location.reload();
    }
    return Promise.reject(error);
  }
);

export const getLogs = async (params: Record<string, unknown>) => (await api.get('/logs', { params })).data;
export const exportLogsUrl = (params: URLSearchParams) => {
  const token = localStorage.getItem('uba_token');
  if (token) params.set('token', token);
  return `/api/logs/export?${params.toString()}`;
};
export const getStats = async () => (await api.get('/overview/stats')).data;
export const getBadgeCounts = async () => (await api.get('/overview/badge-counts')).data;
export const getSparklines = async () => (await api.get('/overview/sparklines')).data;
export const getChart = async (params: Record<string, unknown>) => (await api.get('/overview/charts', { params })).data;
export const getHosts = async () => (await api.get('/hosts')).data;
export const getAlerts = async (params?: Record<string, unknown>) => (await api.get('/threats', { params })).data;
export const getThreatStats = async () => (await api.get('/threats/stats')).data;
export const getSettings = async () => (await api.get('/settings')).data;
export const saveSettings = async (payload: Record<string, unknown>) => (await api.put('/settings', payload)).data;
export const testEmail = async (recipient?: string) => (await api.post('/settings/test-email', { recipient })).data;
export const getCurrentUser = async () => (await api.get('/auth/me')).data;
export const updateCurrentUser = async (payload: Record<string, unknown>) => (await api.put('/auth/me', payload)).data;
export const changePassword = async (payload: Record<string, unknown>) => (await api.post('/auth/change-password', payload)).data;
export const getKnownUsers = async () => (await api.get('/users/list')).data;
export const getUserProfiles = async () => (await api.get('/users/profiles')).data;
export const getUserProfile = async (username: string) => (await api.get(`/users/${encodeURIComponent(username)}/profile`)).data;
export const setUserWatchlist = async (username: string, enabled: boolean) => (await api.post(`/users/${encodeURIComponent(username)}/watchlist`, { enabled })).data;
export const resetUserScore = async (username: string) => (await api.post(`/users/${encodeURIComponent(username)}/reset-score`, {})).data;
export const saveUserNormalActivities = async (username: string, payload: Record<string, unknown>) => (await api.put(`/users/${encodeURIComponent(username)}/normal-activities`, payload)).data;
export const listDashboardUsers = async () => (await api.get('/users')).data;
export const createDashboardUser = async (payload: Record<string, unknown>) => (await api.post('/users', payload)).data;
export const updateDashboardUser = async (username: string, payload: Record<string, unknown>) => (await api.put(`/users/${encodeURIComponent(username)}`, payload)).data;
export const deleteDashboardUser = async (username: string) => (await api.delete(`/users/${encodeURIComponent(username)}`)).data;
export const getKnownHosts = async () => (await api.get('/hosts/list')).data;
export const getNetworkExternal = async (params?: Record<string, unknown>) => (await api.get('/network/external', { params })).data;
export const getNetworkDns = async (params?: Record<string, unknown>) => (await api.get('/network/dns', { params })).data;
export const getFilesRecent = async (params?: Record<string, unknown>) => (await api.get('/files/recent', { params })).data;
export const getFileStats = async (params?: Record<string, unknown>) => (await api.get('/files/stats', { params })).data;
export const getAuthSessions = async () => (await api.get('/auth/sessions')).data;
export const getSystemStatus = async () => (await api.get('/system/status')).data;
export const getSystemIndexInfo = async () => (await api.get('/system/index-info')).data;
export const deleteSystemLogs = async (olderThan: string, confirm = false) => (await api.delete('/system/logs', { params: { older_than: olderThan, confirm } })).data;
export const getSystemBootHistory = async (host?: string) => (await api.get('/system/boot-history', { params: { host: host || undefined } })).data;
export const getSystemHostStats = async (host?: string) => (await api.get('/system/host-stats', { params: { host: host || undefined } })).data;
export const getUsbEvents = async (params?: Record<string, unknown>) => (await api.get('/usb/events', { params })).data;
export const getUsbTransfers = async (params?: Record<string, unknown>) => (await api.get('/usb/transfers', { params })).data;
export const getUsbDevices = async () => (await api.get('/usb/devices')).data;
export const getUsbSetupStatus = async () => (await api.get('/usb/setup-status')).data;
export const getAnalyticsTerms = async (field: string) => (await api.get('/analytics/terms', { params: { field } })).data;
export const getAnalyticsFields = async () => (await api.get('/analytics/fields')).data;
export const getAnalyticsHistogram = async () => (await api.get('/analytics/histogram', { params: { field: '@timestamp', interval: '1h' } })).data;
export const getAnalyticsTimeline = async () => (await api.get('/analytics/timeline', { params: { interval: '1h' } })).data;
export const getMlStatus = async () => (await api.get('/ml/status')).data;
export const getMlPredictions = async () => (await api.get('/ml/predictions')).data;
export const getMlAnalytics = async () => (await api.get('/ml/analytics')).data;
export const getMlUserHistory = async (username: string) => (await api.get(`/ml/user/${encodeURIComponent(username)}/history`)).data;
export const getDebugEventCount = async () => (await api.get('/debug/event-count')).data;
