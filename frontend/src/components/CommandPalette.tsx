import { Command } from 'cmdk';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

export default function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setOpen((current) => !current);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  if (!open) return null;
  const submit = () => {
    const history = JSON.parse(localStorage.getItem('uba_recent_searches') || '[]');
    localStorage.setItem('uba_recent_searches', JSON.stringify([value, ...history.filter((x: string) => x !== value)].slice(0, 10)));
    setOpen(false);
    navigate(`/logs?search=${encodeURIComponent(value)}`);
  };
  return (
    <div className="fixed inset-0 z-50 bg-black/30 p-4" onClick={() => setOpen(false)}>
      <Command className="mx-auto mt-24 max-w-2xl rounded-md border border-line bg-white p-2 shadow-xl dark:border-darkLine dark:bg-darkCard" onClick={(e) => e.stopPropagation()}>
        <Command.Input className="w-full rounded border border-line bg-transparent px-3 py-2 outline-none dark:border-darkLine" value={value} onValueChange={setValue} placeholder="Search hosts, users, IPs, descriptions..." onKeyDown={(e) => { if (e.key === 'Enter') submit(); }} />
        <Command.List className="mt-2 text-sm">
          <Command.Item className="cursor-pointer rounded px-3 py-2 hover:bg-slate-100 dark:hover:bg-slate-800" onSelect={submit}>Search logs for "{value}"</Command.Item>
          {(JSON.parse(localStorage.getItem('uba_recent_searches') || '[]') as string[]).map((item) => <Command.Item key={item} className="cursor-pointer rounded px-3 py-2 hover:bg-slate-100 dark:hover:bg-slate-800" onSelect={() => { setValue(item); navigate(`/logs?search=${encodeURIComponent(item)}`); setOpen(false); }}>{item}</Command.Item>)}
        </Command.List>
      </Command>
    </div>
  );
}
