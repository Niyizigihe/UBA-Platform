# Collect exact browser URL + page title history from Chrome, Edge, Brave and Firefox.
# Run as the logged-in user or deploy as a scheduled task per user.
#
# Required environment variables:
#   UBA_API_URL     default: http://127.0.0.1:8000
#   UBA_AGENT_TOKEN must match AGENT_API_TOKEN in backend .env
#
# Example:
#   $env:UBA_AGENT_TOKEN="change-this-long-random-token"
#   .\scripts\collect-browser-history.ps1

$ErrorActionPreference = "Stop"

$ApiUrl = $env:UBA_API_URL
if (-not $ApiUrl) { $ApiUrl = "http://127.0.0.1:8000" }

$Token = $env:UBA_AGENT_TOKEN
if (-not $Token) {
    Write-Error "UBA_AGENT_TOKEN is required. Set it to the same value as AGENT_API_TOKEN in backend .env."
}

$Python = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $Python) {
    $Python = (Get-Command py -ErrorAction SilentlyContinue)
}
if (-not $Python) {
    Write-Error "Python is required for SQLite browser history collection. Install Python 3 or run from a machine with Python available."
}

$Script = @'
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

api_url = os.environ.get("UBA_API_URL", "http://127.0.0.1:8000").rstrip("/")
token = os.environ["UBA_AGENT_TOKEN"]
host = socket.gethostname().upper()
username = os.environ.get("USERNAME") or os.environ.get("USER") or "unknown"
local = Path(os.environ.get("LOCALAPPDATA", ""))
roaming = Path(os.environ.get("APPDATA", ""))
since = datetime.now(timezone.utc) - timedelta(hours=int(os.environ.get("UBA_HISTORY_HOURS", "24")))

def chrome_time_to_iso(value):
    try:
        # Chrome/WebKit timestamp: microseconds since 1601-01-01 UTC.
        dt = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=int(value))
        return dt.isoformat()
    except Exception:
        return datetime.now(timezone.utc).isoformat()

def firefox_time_to_iso(value):
    try:
        # Firefox visit_date: microseconds since Unix epoch.
        return datetime.fromtimestamp(int(value) / 1_000_000, tz=timezone.utc).isoformat()
    except Exception:
        return datetime.now(timezone.utc).isoformat()

def copy_db(path):
    if not path.exists():
        return None
    fd, tmp = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    try:
        shutil.copy2(path, tmp)
        return tmp
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return None

def read_chromium(browser, history_path, profile):
    tmp = copy_db(history_path)
    if not tmp:
        return []
    rows = []
    cutoff = int(((since - datetime(1601, 1, 1, tzinfo=timezone.utc)).total_seconds()) * 1_000_000)
    try:
        conn = sqlite3.connect(tmp)
        conn.row_factory = sqlite3.Row
        cur = conn.execute(
            """
            SELECT url, title, last_visit_time, visit_count, typed_count
            FROM urls
            WHERE last_visit_time >= ?
              AND url NOT LIKE 'chrome://%'
              AND url NOT LIKE 'edge://%'
              AND url NOT LIKE 'brave://%'
              AND url NOT LIKE 'about:%'
            ORDER BY last_visit_time DESC
            LIMIT 2000
            """,
            (cutoff,),
        )
        for row in cur.fetchall():
            rows.append({
                "timestamp": chrome_time_to_iso(row["last_visit_time"]),
                "url": row["url"],
                "title": row["title"] or row["url"],
                "browser": browser,
                "username": username,
                "host": host,
                "profile": profile,
                "visit_count": row["visit_count"],
                "typed_count": row["typed_count"],
            })
        conn.close()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return rows

def read_firefox(profile_dir):
    db = profile_dir / "places.sqlite"
    tmp = copy_db(db)
    if not tmp:
        return []
    rows = []
    cutoff = int(since.timestamp() * 1_000_000)
    try:
        conn = sqlite3.connect(tmp)
        conn.row_factory = sqlite3.Row
        cur = conn.execute(
            """
            SELECT p.url, p.title, MAX(v.visit_date) AS last_visit_time, p.visit_count
            FROM moz_places p
            JOIN moz_historyvisits v ON v.place_id = p.id
            WHERE v.visit_date >= ?
              AND p.url NOT LIKE 'about:%'
            GROUP BY p.id
            ORDER BY last_visit_time DESC
            LIMIT 2000
            """,
            (cutoff,),
        )
        for row in cur.fetchall():
            rows.append({
                "timestamp": firefox_time_to_iso(row["last_visit_time"]),
                "url": row["url"],
                "title": row["title"] or row["url"],
                "browser": "Firefox",
                "username": username,
                "host": host,
                "profile": profile_dir.name,
                "visit_count": row["visit_count"],
                "typed_count": 0,
            })
        conn.close()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return rows

events = []
chromium_roots = [
    ("Google Chrome", local / "Google" / "Chrome" / "User Data"),
    ("Microsoft Edge", local / "Microsoft" / "Edge" / "User Data"),
    ("Brave", local / "BraveSoftware" / "Brave-Browser" / "User Data"),
]
for browser, root in chromium_roots:
    if not root.exists():
        continue
    for profile in ["Default", "Profile 1", "Profile 2", "Profile 3", "Profile 4"]:
        events.extend(read_chromium(browser, root / profile / "History", profile))

firefox_root = roaming / "Mozilla" / "Firefox" / "Profiles"
if firefox_root.exists():
    for profile_dir in firefox_root.iterdir():
        if profile_dir.is_dir():
            events.extend(read_firefox(profile_dir))

events = events[:5000]
chunk_size = int(os.environ.get("UBA_HISTORY_CHUNK_SIZE", "250"))
accepted = 0
indexed = 0

for start in range(0, len(events), chunk_size):
    chunk = events[start:start + chunk_size]
    payload = {"host": host, "username": username, "source": "browser_history_collector", "events": chunk}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        api_url + "/api/telemetry/browser-history",
        data=data,
        headers={"Content-Type": "application/json", "X-UBA-Agent-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            accepted += int(body.get("accepted", 0))
            indexed += int(body.get("indexed", 0))
            print(f"Uploaded {start + len(chunk)}/{len(events)} history events")
    except urllib.error.HTTPError as exc:
        print(exc.read().decode("utf-8"))
        raise

print(json.dumps({"accepted": accepted, "indexed": indexed, "total_collected": len(events)}))
'@

$TempPy = Join-Path $env:TEMP "uba_collect_browser_history.py"
Set-Content -LiteralPath $TempPy -Value $Script -Encoding UTF8
& $Python.Source $TempPy
