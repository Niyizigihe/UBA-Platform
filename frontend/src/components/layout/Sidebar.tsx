import { NavLink } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Cpu,
  FolderOpen,
  HardDrive,
  KeyRound,
  LayoutDashboard,
  Monitor,
  Network,
  ScrollText,
  Settings,
  ShieldAlert,
  UserSearch
} from 'lucide-react';
import { useSidebarBadges } from '../../hooks/useSidebarBadges';
import { useAppStore } from '../../store/useAppStore';

const items = [
  ['Overview', '/overview', LayoutDashboard],
  ['Realtime', '/realtime', Activity],
  ['Activity Logs', '/logs', ScrollText],
  ['Hosts', '/hosts', Monitor],
  ['Threats', '/threats', ShieldAlert],
  ['User Behavior', '/user-behavior', UserSearch],
  ['Network', '/network', Network],
  ['File Activity', '/files', FolderOpen],
  ['USB & Storage', '/usb', HardDrive],
  ['Auth & Identity', '/auth', KeyRound],
  ['System Usage', '/system-usage', Cpu],
  ['Analytics', '/analytics', BarChart3],
  ['Settings', '/settings', Settings]
] as const;

export default function Sidebar() {
  const badges = useSidebarBadges();
  const realtimeCount = useAppStore((s) => s.wsEventsLastMinute);
  const counts: Record<string, { value: number; activeClass: string }> = {
    '/realtime': { value: realtimeCount, activeClass: 'bg-green-500 text-white' },
    '/hosts': { value: Number(badges.data?.offline_hosts || 0), activeClass: 'bg-red-500 text-white' },
    '/threats': { value: Number(badges.data?.open_threats || 0), activeClass: 'bg-red-500 text-white' },
    '/network': { value: Number(badges.data?.external_connections_today || 0), activeClass: 'bg-gray-500 text-white' },
    '/files': { value: Number(badges.data?.file_deletions_today || 0), activeClass: 'bg-orange-500 text-white' },
    '/usb': { value: Number(badges.data?.usb_connections_today || 0), activeClass: 'bg-orange-500 text-white' },
    '/auth': { value: Number(badges.data?.failed_logins_1h || 0), activeClass: 'bg-orange-500 text-white' }
  };
  return (
    <aside className="fixed inset-y-0 left-0 z-20 w-16 border-r border-gray-200 bg-white text-gray-700 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-200 xl:w-[220px]">
      <div className="flex h-14 items-center px-4 text-sm font-semibold text-gray-900 dark:text-gray-100 lg:text-base">UBA</div>
      <nav className="space-y-1 px-2">
        {items.map(([label, to, Icon]) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex items-center rounded-md px-3 py-2 text-sm ${isActive ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300' : 'text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800'}`
            }
          >
            <Icon size={18} className="xl:mr-2" />
            <span className="hidden xl:inline">{label}</span>
            {counts[to]?.value > 0 && (
              <span className={`ml-auto hidden min-w-[18px] rounded-full px-1.5 py-0.5 text-center text-xs font-bold xl:inline ${counts[to].activeClass}`}>
                {counts[to].value > 999 ? '999+' : counts[to].value}
              </span>
            )}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
