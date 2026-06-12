import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Brain, CheckCircle2, Download, Plus, RefreshCw, Save, Trash2 } from 'lucide-react';
import { createDashboardUser, deleteDashboardUser, deleteSystemLogs, exportLogsUrl, getCurrentUser, getDebugEventCount, getMlStatus, getSettings, getSystemIndexInfo, getSystemStatus, listDashboardUsers, saveSettings, testEmail, updateDashboardUser } from '../lib/api';
import { formatKigali } from '../lib/timeUtils';

export default function Settings() {
  const [tab, setTab] = useState('General');
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: ['settings'], queryFn: getSettings });
  const system = useQuery({ queryKey: ['system-status'], queryFn: getSystemStatus, staleTime: 30_000, refetchInterval: 30_000 });
  const indexInfo = useQuery({ queryKey: ['system-index-info'], queryFn: getSystemIndexInfo, enabled: tab === 'Data Management', staleTime: 30_000 });
  const currentUser = useQuery({ queryKey: ['auth', 'me'], queryFn: getCurrentUser });
  const users = useQuery({ queryKey: ['dashboard-users'], queryFn: listDashboardUsers, enabled: tab === 'Users & Roles' });
  const mlStatus = useQuery({ queryKey: ['ml-status'], queryFn: getMlStatus, enabled: tab === 'System' || tab === 'Machine Learning', staleTime: 30_000 });
  const debugCounts = useQuery({ queryKey: ['debug-event-count'], queryFn: getDebugEventCount, enabled: tab === 'System', staleTime: 15_000 });
  const save = useMutation({ mutationFn: saveSettings, onSuccess: () => qc.invalidateQueries({ queryKey: ['settings'] }) });
  const emailTest = useMutation({ mutationFn: () => testEmail() });
  const createUser = useMutation({ mutationFn: createDashboardUser, onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboard-users'] }) });
  const updateUser = useMutation({ mutationFn: ({ username, payload }: any) => updateDashboardUser(username, payload), onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboard-users'] }) });
  const deleteUser = useMutation({ mutationFn: deleteDashboardUser, onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboard-users'] }) });
  const data = settings.data ?? {};
  const [mlEnabled, setMlEnabled] = useState(false);
  const [mlWeight, setMlWeight] = useState(30);
  const [mlThreshold, setMlThreshold] = useState(70);
  const [mlMessage, setMlMessage] = useState('');
  useEffect(() => {
    setMlEnabled(Boolean(data.ml_enabled ?? false));
    setMlWeight(Number(data.ml_score_weight ?? 30));
    setMlThreshold(Number(data.ml_alert_threshold ?? 70));
  }, [data.ml_enabled, data.ml_score_weight, data.ml_alert_threshold]);
  const update = (key: string, value: unknown) => save.mutate({ ...data, [key]: value });
  const updateList = (key: string, value: string) => update(key, value.split(',').map((item) => item.trim()).filter(Boolean));
  const toggleMlEnabled = async (value: boolean) => {
    setMlEnabled(value);
    try {
      await saveSettings({ ml_enabled: value });
      await qc.invalidateQueries({ queryKey: ['settings'] });
      setMlMessage(value ? 'ML detection enabled' : 'ML detection disabled');
    } catch {
      setMlMessage('Failed to update setting');
    }
  };
  const saveMlSettings = async () => {
    try {
      await saveSettings({ ml_enabled: mlEnabled, ml_score_weight: mlWeight, ml_alert_threshold: mlThreshold });
      await qc.invalidateQueries({ queryKey: ['settings'] });
      setMlMessage('ML settings saved');
    } catch {
      setMlMessage('Failed to save ML settings');
    }
  };
  return (
    <div className="rounded-md border border-line bg-white dark:border-darkLine dark:bg-darkCard">
      <div className="border-b border-line p-3 dark:border-darkLine">{['General', 'Threat Rules', 'Detection', 'Users & Roles', 'Notifications', 'Appearance', 'Machine Learning', 'Data Management', 'System', 'About'].map((x) => <button key={x} className={`mb-2 mr-2 rounded px-3 py-2 ${tab === x ? 'bg-ink text-white' : 'border border-line dark:border-darkLine'}`} onClick={() => setTab(x)}>{x}</button>)}</div>
      <div className="grid gap-4 p-4 md:grid-cols-2">
        {tab === 'General' && <>
          <label className="text-sm">Timezone<input className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.timezone} onBlur={(e) => update('timezone', e.target.value)} /></label>
          <label className="text-sm">Log retention days<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.log_retention_days} onBlur={(e) => update('log_retention_days', Number(e.target.value))} /></label>
          <label className="text-sm">Dashboard refresh seconds<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.dashboard_refresh_seconds} onBlur={(e) => update('dashboard_refresh_seconds', Number(e.target.value))} /></label>
          <label className="text-sm">Log table refresh seconds<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.log_table_refresh_seconds} onBlur={(e) => update('log_table_refresh_seconds', Number(e.target.value))} /></label>
        </>}
        {tab === 'Threat Rules' && <>
          <label className="text-sm">Brute force threshold<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.brute_force_threshold} onBlur={(e) => update('brute_force_threshold', Number(e.target.value))} /></label>
          <label className="text-sm">Brute force window minutes<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.brute_force_window_minutes} onBlur={(e) => update('brute_force_window_minutes', Number(e.target.value))} /></label>
          <label className="text-sm">Mass deletion threshold<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.mass_file_deletion_threshold} onBlur={(e) => update('mass_file_deletion_threshold', Number(e.target.value))} /></label>
          <label className="text-sm">USB transfer file threshold<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.usb_transfer_file_threshold} onBlur={(e) => update('usb_transfer_file_threshold', Number(e.target.value))} /></label>
          <label className="text-sm">Off-hours start<input className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.off_hours_start} onBlur={(e) => update('off_hours_start', e.target.value)} /></label>
          <label className="text-sm">Off-hours end<input className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.off_hours_end} onBlur={(e) => update('off_hours_end', e.target.value)} /></label>
        </>}
        {tab === 'Detection' && <>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={data.hide_system_account_events ?? true} onChange={(e) => update('hide_system_account_events', e.target.checked)} /> Hide SYSTEM account events</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={data.hide_machine_accounts ?? true} onChange={(e) => update('hide_machine_accounts', e.target.checked)} /> Hide machine accounts</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={data.hide_background_dns_queries ?? true} onChange={(e) => update('hide_background_dns_queries', e.target.checked)} /> Hide background DNS queries</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={data.hide_loopback_network_connections ?? true} onChange={(e) => update('hide_loopback_network_connections', e.target.checked)} /> Hide loopback network connections</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={data.hide_known_windows_processes ?? true} onChange={(e) => update('hide_known_windows_processes', e.target.checked)} /> Hide known Windows system processes</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={data.show_all_raw_events ?? false} onChange={(e) => update('show_all_raw_events', e.target.checked)} /> Show all raw events</label>
          <label className="text-sm">Host timeout minutes<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.host_timeout_minutes ?? 5} onBlur={(e) => update('host_timeout_minutes', Number(e.target.value))} /></label>
        </>}
        {tab === 'Users & Roles' && <UsersRoles users={users.data || []} currentUsername={currentUser.data?.username} createError={(createUser.error as any)?.response?.data?.detail || (createUser.error as any)?.message} isCreating={createUser.isPending} onCreate={(payload) => createUser.mutate(payload)} onUpdate={(username, payload) => updateUser.mutate({ username, payload })} onDelete={(username) => deleteUser.mutate(username)} />}
        {tab === 'Notifications' && <>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" defaultChecked={Boolean(data.alert_email_enabled)} onChange={(e) => update('alert_email_enabled', e.target.checked)} /> Enable alert email</label>
          <label className="text-sm">Recipients, comma separated<input className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={(data.alert_email_recipients || []).join(', ')} onBlur={(e) => updateList('alert_email_recipients', e.target.value)} /></label>
          <label className="text-sm">Gmail address<input className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.smtp_username} onBlur={(e) => update('smtp_username', e.target.value)} /></label>
          <label className="text-sm">Google app password<input type="password" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.smtp_app_password} onBlur={(e) => update('smtp_app_password', e.target.value)} /></label>
          <label className="text-sm">From address<input className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.smtp_from} onBlur={(e) => update('smtp_from', e.target.value)} /></label>
          <label className="text-sm">SMTP host<input className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.smtp_host || 'smtp.gmail.com'} onBlur={(e) => update('smtp_host', e.target.value)} /></label>
          <label className="text-sm">SMTP port<input type="number" className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={data.smtp_port || 587} onBlur={(e) => update('smtp_port', Number(e.target.value))} /></label>
          <button className="rounded bg-ink px-3 py-2 text-sm text-white disabled:opacity-60" disabled={emailTest.isPending} onClick={() => emailTest.mutate()}>
            {emailTest.isPending ? 'Sending test...' : 'Test Email'}
          </button>
          {emailTest.isSuccess && <div className="text-sm text-green-600">Test email sent.</div>}
          {emailTest.isError && <div className="text-sm text-red-600">{(emailTest.error as any)?.response?.data?.detail || 'Test email failed'}</div>}
          <div className="text-sm text-slate-600">Use a Google App Password, not your normal Gmail password.</div>
        </>}
        {tab === 'Appearance' && <div className="space-y-3 text-sm"><div>Theme: use the top-bar sun/moon toggle.</div><label>Table density<select className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={localStorage.getItem('uba_density') || localStorage.getItem('uba_table_density') || 'normal'} onChange={(e) => { localStorage.setItem('uba_density', e.target.value); document.documentElement.setAttribute('data-density', e.target.value); }}><option value="compact">Compact</option><option value="normal">Normal</option><option value="comfortable">Comfortable</option></select></label><label>Font size<select className="mt-1 block w-full rounded border border-line px-3 py-2" defaultValue={localStorage.getItem('uba_font_size') || 'medium'} onChange={(e) => { localStorage.setItem('uba_font_size', e.target.value); document.documentElement.style.setProperty('--font-size-base', e.target.value === 'small' ? '0.8rem' : e.target.value === 'large' ? '1rem' : '0.875rem'); }}><option value="small">Small</option><option value="medium">Medium</option><option value="large">Large</option></select></label><label className="flex items-center gap-2"><input type="checkbox" defaultChecked={localStorage.getItem('uba_chart_animation') !== 'false'} onChange={(e) => localStorage.setItem('uba_chart_animation', String(e.target.checked))} /> Chart animation enabled</label></div>}
        {tab === 'Machine Learning' && <div className="col-span-full space-y-4 text-sm">
          <div className="rounded-md border border-line p-4 dark:border-darkLine">
            <div className="flex items-center gap-3">
              <Brain size={20} />
              <h2 className="text-lg font-semibold">Machine Learning Anomaly Detection</h2>
              <span className={`rounded-full px-2 py-0.5 text-xs ${mlEnabled ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' : 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-400'}`}>{mlEnabled ? 'Enabled' : 'Disabled'}</span>
            </div>
            <p className="mt-3 text-gray-600 dark:text-gray-400">Uses the reference 14-feature contract and combines RandomForest and IsolationForest scores. Scoring runs only when ML is enabled.</p>
          </div>
          <div className="grid gap-4 rounded-md border border-line p-4 dark:border-darkLine md:grid-cols-2">
            <label className="flex items-center gap-2 text-sm md:col-span-2"><input type="checkbox" checked={mlEnabled} onChange={(e) => toggleMlEnabled(e.target.checked)} /> Enable ML scoring</label>
            <label className="text-sm">ML score weight: {mlWeight}%<input type="range" min="0" max="100" value={mlWeight} className="mt-2 block w-full" onChange={(e) => setMlWeight(Number(e.target.value))} /></label>
            <label className="text-sm">ML alert threshold: {mlThreshold}%<input type="range" min="30" max="100" value={mlThreshold} className="mt-2 block w-full" onChange={(e) => setMlThreshold(Number(e.target.value))} /></label>
            <div className="text-sm text-gray-600 dark:text-gray-400">Model status: {mlStatus.data?.is_loaded ? `${mlStatus.data?.model_type}` : 'Not loaded'}</div>
            <div className="text-sm text-gray-600 dark:text-gray-400">Feature count: {(mlStatus.data?.feature_names || []).length || 14}</div>
            <button className="w-fit rounded bg-ink px-3 py-2 text-white" onClick={saveMlSettings}>Save ML Settings</button>
            {mlMessage && <div className="text-sm text-blue-600 dark:text-blue-400">{mlMessage}</div>}
          </div>
        </div>}
        {tab === 'Data Management' && <DataManagement indexInfo={indexInfo} />}
        {tab === 'System' && <div className="col-span-full space-y-4"><pre className="rounded bg-slate-950 p-3 text-xs text-white">{JSON.stringify(system.data || {}, null, 2)}</pre><EndpointSetupGuide counts={debugCounts.data} mlStatus={mlStatus.data} onRefresh={() => { debugCounts.refetch(); mlStatus.refetch(); }} /></div>}
        {tab === 'About' && <div className="text-sm text-slate-600 dark:text-slate-300">UBA Platform v1.0. Built with FastAPI, Elasticsearch, MongoDB, React, Vite, Tailwind, TanStack Query/Table, Recharts, and Zustand.</div>}
      </div>
    </div>
  );
}

function UsersRoles({ users, currentUsername, createError, isCreating, onCreate, onUpdate, onDelete }: { users: any[]; currentUsername?: string; createError?: string; isCreating?: boolean; onCreate: (payload: any) => void; onUpdate: (username: string, payload: any) => void; onDelete: (username: string) => void }) {
  const [form, setForm] = useState({ username: '', email: '', role: 'viewer', password: '' });
  const canCreate = form.username.trim().length >= 3 && form.password.length >= 8;
  return <div className="col-span-full space-y-4">
    <div className="rounded-md border border-line p-3 dark:border-darkLine">
      <h3 className="mb-3 font-medium">Add User</h3>
      <div className="grid gap-2 md:grid-cols-5">
        <input className="rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" placeholder="Username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
        <input className="rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <select className="rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="admin">Admin</option><option value="analyst">Analyst</option><option value="viewer">Viewer</option></select>
        <input className="rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" placeholder="Password" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <button className="inline-flex items-center justify-center gap-1 rounded bg-ink px-3 py-2 text-white disabled:opacity-50" disabled={!canCreate || isCreating} onClick={() => { onCreate({ ...form, username: form.username.trim(), email: form.email.trim() || undefined }); if (canCreate) setForm({ username: '', email: '', role: 'viewer', password: '' }); }}><Plus size={14} /> {isCreating ? 'Creating...' : 'Create'}</button>
      </div>
      {createError && <div className="mt-2 text-sm text-red-600 dark:text-red-400">{createError}</div>}
      {!canCreate && (form.username || form.password) && <div className="mt-2 text-xs text-gray-500 dark:text-gray-400">Username must be at least 3 characters and password at least 8 characters.</div>}
    </div>
    <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-gray-700">
      <table className="min-w-[900px] w-full text-left text-sm">
        <thead className="sticky top-0 bg-gray-100 dark:bg-gray-800"><tr>{['Username', 'Email', 'Role', 'Status', 'Created', 'Actions'].map((h) => <th key={h} className="border-b border-line p-2 dark:border-darkLine">{h}</th>)}</tr></thead>
        <tbody>{users.map((user) => <UserRow key={user.username} user={user} isSelf={user.username === currentUsername} onUpdate={onUpdate} onDelete={onDelete} />)}</tbody>
      </table>
    </div>
    <div className="rounded-md border border-line p-3 text-sm dark:border-darkLine">
      <h3 className="mb-2 font-medium">Role Permissions</h3>
      <div className="grid gap-1 md:grid-cols-4"><strong>Feature</strong><strong>Admin</strong><strong>Analyst</strong><strong>Viewer</strong>{['View logs', 'Export data', 'Acknowledge alerts', 'Resolve alerts', 'Manage settings', 'Manage users'].flatMap((feature) => [<span key={feature}>{feature}</span>, <span key={`${feature}-a`}>Yes</span>, <span key={`${feature}-b`}>{feature.includes('Manage') ? 'No' : 'Yes'}</span>, <span key={`${feature}-c`}>{feature === 'View logs' ? 'Yes' : 'No'}</span>])}</div>
    </div>
  </div>;
}

function DataManagement({ indexInfo }: { indexInfo: any }) {
  const [olderThan, setOlderThan] = useState('');
  const [preview, setPreview] = useState<any>(null);
  const [deleted, setDeleted] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const indices = indexInfo.data?.indices || [];
  const formatBytes = (bytes: number) => {
    if (!bytes) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
    return `${(bytes / Math.pow(1024, index)).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
  };
  const previewDelete = async () => {
    if (!olderThan) return;
    setBusy(true);
    setDeleted(null);
    try {
      setPreview(await deleteSystemLogs(olderThan, false));
    } finally {
      setBusy(false);
    }
  };
  const confirmDelete = async () => {
    if (!olderThan || !preview?.would_delete) return;
    const ok = window.confirm(`Delete ${preview.would_delete.toLocaleString()} events older than ${olderThan}? This cannot be undone.`);
    if (!ok) return;
    setBusy(true);
    try {
      setDeleted(await deleteSystemLogs(olderThan, true));
      setPreview(null);
      indexInfo.refetch();
    } finally {
      setBusy(false);
    }
  };
  return <div className="col-span-full space-y-5">
    <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h3 className="font-medium text-gray-900 dark:text-gray-100">Index Information</h3>
        <button className="inline-flex items-center gap-2 rounded border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700" disabled={indexInfo.isFetching} onClick={() => indexInfo.refetch()}>
          <RefreshCw size={14} className={indexInfo.isFetching ? 'animate-spin' : ''} /> Refresh
        </button>
      </div>
      <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-gray-700">
        <table className="min-w-[900px] w-full text-left text-sm">
          <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
            <tr>{['Index name', 'Size on disk', 'Event count', 'Oldest event', 'Newest event'].map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
          </thead>
          <tbody>
            {indices.map((row: any) => <tr key={row.index_name} className="border-b border-gray-100 dark:border-gray-800">
              <td className="px-4 py-2 font-medium text-gray-900 dark:text-gray-100">{row.index_name}</td>
              <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{formatBytes(Number(row.size_bytes || 0))}</td>
              <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{Number(row.event_count || 0).toLocaleString()}</td>
              <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{formatKigali(row.oldest_event)}</td>
              <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{formatKigali(row.newest_event)}</td>
            </tr>)}
            {!indices.length && <tr><td colSpan={5} className="px-4 py-6 text-center text-gray-500 dark:text-gray-400">{indexInfo.isLoading ? 'Loading index information...' : 'No index information available'}</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
    <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
      <h3 className="font-medium text-gray-900 dark:text-gray-100">Manual Data Management</h3>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="text-sm text-gray-700 dark:text-gray-300">Delete logs older than
          <input type="date" className="mt-1 block rounded border border-gray-300 bg-white px-3 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={olderThan} onChange={(e) => setOlderThan(e.target.value)} />
        </label>
        <button className="rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700" disabled={!olderThan || busy} onClick={previewDelete}>Preview Delete</button>
        <button className="rounded bg-red-600 px-3 py-2 text-sm text-white disabled:opacity-50" disabled={!preview?.would_delete || busy} onClick={confirmDelete}>Delete</button>
        <a className="inline-flex items-center gap-2 rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700" href={exportLogsUrl(new URLSearchParams({ time_range: '24h' }))} target="_blank" rel="noreferrer"><Download size={14} /> Export last 24h CSV</a>
      </div>
      {preview && <div className="mt-3 rounded bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-900/20 dark:text-amber-300">{Number(preview.would_delete || 0).toLocaleString()} events would be deleted. Confirm only after verifying the date.</div>}
      {deleted && <div className="mt-3 rounded bg-green-50 p-3 text-sm text-green-800 dark:bg-green-900/20 dark:text-green-300">Deleted {Number(deleted.deleted || 0).toLocaleString()} events.</div>}
    </section>
  </div>;
}

function UserRow({ user, isSelf, onUpdate, onDelete }: { user: any; isSelf: boolean; onUpdate: (username: string, payload: any) => void; onDelete: (username: string) => void }) {
  const [email, setEmail] = useState(user.email || '');
  const [role, setRole] = useState(user.role || 'viewer');
  const [disabled, setDisabled] = useState(Boolean(user.disabled));
  return <tr className="border-b border-line dark:border-darkLine">
    <td className="p-2 font-medium">{user.username}</td>
    <td className="p-2"><input className="w-full rounded border border-line px-2 py-1 dark:border-darkLine dark:bg-gray-800" value={email} onChange={(e) => setEmail(e.target.value)} /></td>
    <td className="p-2"><select className="rounded border border-line px-2 py-1 dark:border-darkLine dark:bg-gray-800" value={role} disabled={isSelf} onChange={(e) => setRole(e.target.value)}><option value="admin">admin</option><option value="analyst">analyst</option><option value="viewer">viewer</option></select></td>
    <td className="p-2"><label className="flex items-center gap-1"><input type="checkbox" checked={disabled} onChange={(e) => setDisabled(e.target.checked)} /> Disabled</label></td>
    <td className="p-2">{formatKigali(user.created_at)}</td>
    <td className="p-2"><div className="flex gap-2"><button className="inline-flex items-center gap-1 rounded border border-line px-2 py-1 dark:border-darkLine" onClick={() => onUpdate(user.username, { email, role, disabled })}><Save size={14} /> Save</button><button className="inline-flex items-center gap-1 rounded border border-line px-2 py-1 text-red-600 disabled:opacity-40 dark:border-darkLine" disabled={isSelf} onClick={() => { if (confirm(`Delete ${user.username}?`)) onDelete(user.username); }}><Trash2 size={14} /> Delete</button></div></td>
  </tr>;
}

function EndpointSetupGuide({ counts, mlStatus, onRefresh }: { counts: any; mlStatus: any; onRefresh: () => void }) {
  const statusRow = (label: string, count: number, warn = false) => {
    const ok = Number(count || 0) > 0;
    const Icon = ok ? CheckCircle2 : warn ? AlertCircle : AlertCircle;
    const color = ok ? 'text-green-600 dark:text-green-400' : warn ? 'text-amber-600 dark:text-amber-400' : 'text-red-600 dark:text-red-400';
    return <div className={`flex items-center gap-2 ${color}`}><Icon size={16} /><span>{label}: {Number(count || 0).toLocaleString()} events</span></div>;
  };
  return <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
    <div className="mb-3 flex items-center justify-between"><h3 className="font-medium text-gray-900 dark:text-gray-100">Endpoint Configuration</h3><button className="rounded border border-gray-300 bg-white px-3 py-1.5 text-sm dark:border-gray-600 dark:bg-gray-800" onClick={onRefresh}>Check Now</button></div>
    <div className="space-y-4 text-sm">
      <details className="rounded border border-gray-200 p-3 dark:border-gray-700" open><summary className="cursor-pointer font-medium">Enable File Deletion Logging (Sysmon Event 23)</summary><ol className="mt-3 list-decimal space-y-1 pl-5 text-gray-700 dark:text-gray-300"><li>Open Notepad as Administrator on the monitored PC.</li><li>Open <code>C:\Sysmon\sysmonconfig.xml</code>.</li><li>Find <code>&lt;/EventFiltering&gt;</code> near the bottom.</li><li>Add the FileDelete and FileCreateTime XML block above that closing tag.</li><li>Save the file.</li><li>Run <code>C:\Sysmon\Sysmon64.exe -c C:\Sysmon\sysmonconfig.xml</code>.</li><li>Run <code>Restart-Service winlogbeat</code>.</li><li>Delete a test file from Desktop, then click Check Now.</li></ol><div className="mt-3">{statusRow('Sysmon 23 file deletions', counts?.sysmon_23_count || 0)}</div></details>
      <details className="rounded border border-gray-200 p-3 dark:border-gray-700" open><summary className="cursor-pointer font-medium">Enable USB Device Logging (Security Event 6416)</summary><ol className="mt-3 list-decimal space-y-1 pl-5 text-gray-700 dark:text-gray-300"><li>Open PowerShell as Administrator on the monitored PC.</li><li>Run <code>auditpol /set /subcategory:"Removable Storage" /success:enable /failure:enable</code>.</li><li>Verify with <code>auditpol /get /subcategory:"Removable Storage"</code>.</li><li>Run <code>Restart-Service winlogbeat</code>.</li><li>Connect a USB flash drive, wait 15 seconds, then click Check Now.</li></ol><div className="mt-3">{statusRow('Security 6416 USB events', counts?.['6416_count'] || 0, true)}</div></details>
      <details className="rounded border border-gray-200 p-3 dark:border-gray-700" open><summary className="cursor-pointer font-medium">Monitoring Status Check</summary><div className="mt-3 space-y-2">{statusRow('Login events (4624)', counts?.['4624_count'] || 0)}{statusRow('Failed logins (4625)', counts?.['4625_count'] || 0, true)}{statusRow('Process launches (Sysmon 1)', counts?.sysmon_1_count || 0)}{statusRow('DNS queries (Sysmon 22)', counts?.sysmon_22_count || 0)}{statusRow('File deletion (Sysmon 23)', counts?.sysmon_23_count || 0)}{statusRow('USB events (6416)', counts?.['6416_count'] || 0, true)}<div className="pt-2 text-gray-700 dark:text-gray-300">Total events indexed: {Number(counts?.total_events || 0).toLocaleString()}</div><div className={`pt-2 ${mlStatus?.is_loaded ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>ML Model: {mlStatus?.is_loaded ? `Loaded - ${mlStatus?.model_type}` : 'Not loaded'}</div></div></details>
    </div>
  </section>;
}
