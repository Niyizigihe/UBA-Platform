from __future__ import annotations

import re
from datetime import datetime, timezone
from ipaddress import ip_address
from pathlib import PureWindowsPath
from typing import Any

from core.time_utils import kigali_iso, utc_now

LOGON_TYPES = {
    2: "Interactive - local console",
    3: "Network",
    4: "Batch",
    5: "Service",
    7: "Unlock",
    8: "NetworkCleartext",
    9: "NewCredentials",
    10: "RemoteInteractive - RDP",
    11: "CachedInteractive",
}

BROWSERS = {
    "msedge.exe": "Microsoft Edge",
    "chrome.exe": "Google Chrome",
    "firefox.exe": "Mozilla Firefox",
    "brave.exe": "Brave Browser",
    "opera.exe": "Opera",
    "iexplore.exe": "Internet Explorer",
    "vivaldi.exe": "Vivaldi",
    "waterfox.exe": "Waterfox",
}

KNOWN_APPS = {
    **BROWSERS,
    "code.exe": "Visual Studio Code",
    "devenv.exe": "Visual Studio",
    "idea64.exe": "IntelliJ IDEA",
    "pycharm64.exe": "PyCharm",
    "eclipse.exe": "Eclipse IDE",
    "notepad.exe": "Notepad",
    "notepad++.exe": "Notepad++",
    "winword.exe": "Microsoft Word",
    "excel.exe": "Microsoft Excel",
    "powerpnt.exe": "Microsoft PowerPoint",
    "outlook.exe": "Microsoft Outlook",
    "teams.exe": "Microsoft Teams",
    "slack.exe": "Slack",
    "zoom.exe": "Zoom",
    "discord.exe": "Discord",
    "spotify.exe": "Spotify",
    "vlc.exe": "VLC Media Player",
    "wmplayer.exe": "Windows Media Player",
    "explorer.exe": "Windows Explorer",
    "taskmgr.exe": "Task Manager",
    "control.exe": "Control Panel",
    "regedit.exe": "Registry Editor",
    "cmd.exe": "Command Prompt",
    "powershell.exe": "PowerShell",
    "pwsh.exe": "PowerShell Core",
    "wscript.exe": "Windows Script Host",
    "mshta.exe": "HTML Application Host",
    "msiexec.exe": "Windows Installer",
    "schtasks.exe": "Task Scheduler",
    "net.exe": "Net Command",
    "netsh.exe": "Network Shell",
    "whoami.exe": "Whoami",
    "ipconfig.exe": "IP Config",
    "ping.exe": "Ping",
    "nmap.exe": "Nmap (port scanner)",
    "putty.exe": "PuTTY SSH Client",
    "winscp.exe": "WinSCP (file transfer)",
    "7z.exe": "7-Zip",
    "winrar.exe": "WinRAR",
    "totalcmd.exe": "Total Commander",
    "procexp.exe": "Process Explorer",
    "procexp64.exe": "Process Explorer",
    "wireshark.exe": "Wireshark (packet capture)",
    "mongodbcompass.exe": "MongoDB Compass",
    "mongodb.exe": "MongoDB",
    "mongod.exe": "MongoDB Server",
    "python.exe": "Python",
    "python3.exe": "Python 3",
    "node.exe": "Node.js",
    "java.exe": "Java",
    "javaw.exe": "Java (windowed)",
    "git.exe": "Git",
    "ssh.exe": "SSH Client",
    "ftp.exe": "FTP Client",
    "certutil.exe": "Certificate Utility",
    "bcdedit.exe": "Boot Config Editor",
    "vssadmin.exe": "Volume Shadow Admin",
    "wmic.exe": "WMI Command",
    "psexec.exe": "PsExec (remote exec)",
    "mimikatz.exe": "MIMIKATZ (CREDENTIAL STEALER)",
    "procdump.exe": "ProcDump",
    "winlogbeat.exe": "Winlogbeat (log agent)",
    "elasticsearch.exe": "Elasticsearch",
    "kibana.exe": "Kibana",
    "arduino.exe": "Arduino IDE",
    "arduino-ide.exe": "Arduino IDE",
    "arduino_debug.exe": "Arduino IDE (debug)",
    "fritzing.exe": "Fritzing",
    "proteus.exe": "Proteus Design Suite",
    "kicad.exe": "KiCad EDA",
    "matlab.exe": "MATLAB",
    "rstudio.exe": "RStudio",
    "jupyter.exe": "Jupyter Notebook",
    "spyder.exe": "Spyder IDE",
    "anaconda.exe": "Anaconda",
    "postman.exe": "Postman",
    "insomnia.exe": "Insomnia",
    "dbeaver.exe": "DBeaver",
    "tableplus.exe": "TablePlus",
    "heidisql.exe": "HeidiSQL",
    "pgadmin4.exe": "pgAdmin 4",
    "mysqlworkbench.exe": "MySQL Workbench",
    "filezilla.exe": "FileZilla",
    "cyberduck.exe": "Cyberduck",
    "mobaxterm.exe": "MobaXterm",
    "mremoteng.exe": "mRemoteNG",
    "teamviewer.exe": "TeamViewer",
    "anydesk.exe": "AnyDesk",
    "obs64.exe": "OBS Studio",
    "obs.exe": "OBS Studio",
    "mpc-hc64.exe": "Media Player Classic",
    "mpv.exe": "MPV Player",
    "inkscape.exe": "Inkscape",
    "gimp-2.10.exe": "GIMP",
    "blender.exe": "Blender",
    "audacity.exe": "Audacity",
    "skype.exe": "Skype",
    "telegram.exe": "Telegram",
    "whatsapp.exe": "WhatsApp",
    "signal.exe": "Signal",
    "viber.exe": "Viber",
    "steam.exe": "Steam",
    "wps.exe": "WPS Office",
    "soffice.exe": "LibreOffice",
    "acrord32.exe": "Adobe Acrobat Reader",
    "acrobat.exe": "Adobe Acrobat",
    "photoshop.exe": "Adobe Photoshop",
    "illustrator.exe": "Adobe Illustrator",
    "premiere.exe": "Adobe Premiere Pro",
    "afterfx.exe": "Adobe After Effects",
    "xd.exe": "Adobe XD",
    "figma.exe": "Figma",
    "notion.exe": "Notion",
    "obsidian.exe": "Obsidian",
    "1password.exe": "1Password",
    "keepass.exe": "KeePass",
    "bitwarden.exe": "Bitwarden",
    "veracrypt.exe": "VeraCrypt",
    "burpsuite.exe": "Burp Suite",
    "vmware.exe": "VMware Workstation",
    "vmplayer.exe": "VMware Player",
    "virtualbox.exe": "VirtualBox",
    "vagrant.exe": "Vagrant",
    "docker desktop.exe": "Docker Desktop",
    "git-bash.exe": "Git Bash",
    "tortoisegit.exe": "TortoiseGit",
    "sourcetree.exe": "Sourcetree",
    "github desktop.exe": "GitHub Desktop",
    "cursor.exe": "Cursor IDE",
    "windsurf.exe": "Windsurf IDE",
    "zed.exe": "Zed Editor",
    "cloudcode_cli.exe": "Google Cloud Code CLI",
    "copilot.exe": "GitHub Copilot",
}

SYSTEM_ACCOUNTS = {"system", "local service", "network service", "anonymous logon", "dwm-1", "dwm-2", "dwm-3", "umfd-0", "umfd-1", "umfd-2"}
SYSTEM_PROCESS_NOISE = {
    "svchost.exe", "lsass.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
    "smss.exe", "system", "registry", "fontdrvhost.exe", "dwm.exe", "sihost.exe",
    "taskhostw.exe", "runtimebroker.exe", "searchindexer.exe", "msmpeng.exe",
    "sgrmbroker.exe", "wmiprvse.exe", "dllhost.exe", "conhost.exe", "audiodg.exe",
    "spoolsv.exe", "searchhost.exe",
    "systemsettings.exe", "lockapp.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe",
}

DEV_TOOLS = {
    "code.exe", "devenv.exe", "idea64.exe", "pycharm64.exe", "webstorm64.exe", "cursor.exe",
    "windsurf.exe", "cloudcode_cli.exe", "copilot.exe",
}

DEV_TOOL_DOMAINS = ("googleapis.com", "github.com", "openai.com", "anthropic.com")

MICROSOFT_IP_PREFIXES = ("40.", "13.", "20.", "52.", "150.171.", "192.229.", "4.")

DNS_BLOCK_CONTAINS = [
    "in-addr", "ip6", "msftconnecttest", "msftncsi", "windowsupdate", "microsoft.com",
    "windows.com", "bing.com", "msedge.net", "akamaiedge.net", "azure.com", "office.com",
    "office365.com", "microsoftonline.com", "live.com", "hotmail.com", "outlook.com",
    "akadns.net", "trafficmanager.net", "cloudflare.com", "fastly.net", "doubleclick.net",
    "googlesyndication.com", "googletagmanager.com", "datadoghq.com", "newrelic.com",
    "sentry.io", "mixpanel.com", "volces.com", "bytedns", "elastic.co", "elasticbeatsdns",
    "amazonaws.com", "s3.amazonaws.com", "googleapis.com", "gstatic.com", "digicert.com",
    "verisign.com", "ocsp.", "crl.", "pki.",
]
DNS_BLOCK_SUFFIXES = (".arpa", ".local", ".internal", ".lan", ".corp")

CDN_LEFT_PREFIXES = (
    "cdn", "static", "assets", "media", "img", "images", "api", "stats", "analytics",
    "telemetry", "track", "pixel", "ad", "ads", "adservice", "beacon", "collect",
    "metrics", "log", "s1", "s2", "s3", "s4", "f1", "f2", "edge", "files", "ws",
    "push", "notify", "socket", "sync", "update", "updates",
)
CDN_DOMAIN_TOKENS = (
    "sndcdn.com", "fbcdn.net", "akamaiedge.net", "cloudfront.net", "fastly.net",
    "stackpathcdn.com", "bunnycdn.com", "cloudflare.com", "edgekey.net", "edgesuite.net",
    "akamaitechnologies.com", "googlevideo.com", "ggpht.com", "gstatic.com", "ytimg.com",
    "twimg.com", "fbsbx.com", "doubleclick.net", "googlesyndication.com",
    "googletagmanager.com", "googletagservices.com", "google-analytics.com",
    "googleoptimize.com", "hotjar.com", "mixpanel.com", "amplitude.com", "segment.com",
    "segment.io", "sentry.io", "bugsnag.com", "newrelic.com", "datadoghq.com",
    "intercom.io", "intercomcdn.com", "braintreegateway.com", "recaptcha.net", "hcaptcha.com",
)
BACKGROUND_PREFIXES = (
    "cdn.", "static.", "assets.", "media.", "img.", "images.", "api.", "apis.",
    "stats.", "analytics.", "telemetry.", "track.", "pixel.", "beacon.",
    "collect.", "metrics.", "log.", "logs.", "push.", "notify.", "socket.",
    "sync.", "update.", "updates.", "crash.", "error.", "report.", "reporting.",
    "fonts.", "style.", "styles.", "js.", "jslibs.", "download.", "downloads.",
    "repo.", "registry.", "auth.", "oauth.", "sso.", "login.", "ws.", "wss.",
    "rtc.", "relay.", "ocsp.", "crl.", "pki.", "cert.", "safebrowsing.",
    "ublock.", "filterlist.", "browser-intake.", "intake.",
)
SHOW_MAIN_ONLY = {
    "google.com", "youtube.com", "gmail.com", "drive.google.com", "docs.google.com",
    "sheets.google.com", "facebook.com", "instagram.com", "twitter.com", "x.com",
    "linkedin.com", "github.com", "gitlab.com", "stackoverflow.com", "reddit.com",
    "wikipedia.org", "amazon.com", "netflix.com", "spotify.com", "discord.com",
    "twitch.tv", "claude.ai", "openai.com", "chat.openai.com", "anthropic.com",
    "igihe.com", "kigalitoday.com", "bbc.com", "cnn.com", "medium.com", "dev.to",
    "hashnode.com", "substack.com", "notion.so", "figma.com", "canva.com",
    "trello.com", "asana.com", "zoom.us", "teams.microsoft.com", "meet.google.com",
    "okx.com", "binance.com", "coinbase.com",
}
SUSPICIOUS_TLDS = (".cab", ".xyz", ".tk", ".ml", ".ga", ".cf", ".bit", ".onion", ".i2p", ".dat")
WEBSITE_WHITELIST = {
    "google.com", "gmail.com", "youtube.com", "instagram.com", "facebook.com", "twitter.com",
    "x.com", "linkedin.com", "github.com", "gitlab.com", "stackoverflow.com", "wikipedia.org",
    "reddit.com", "amazon.com", "netflix.com", "spotify.com", "tiktok.com", "discord.com",
    "twitch.tv", "claude.ai", "anthropic.com", "openai.com", "chat.openai.com", "igihe.com",
    "umuseke.rw", "kigalitoday.com",
}
MEANINGFUL_SUBDOMAINS = {"mail", "chat", "app", "dashboard", "console", "admin", "portal", "drive", "docs", "sheets", "slides", "meet", "calendar"}
USER_FILE_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".zip",
    ".rar", ".7z", ".tar", ".gz", ".jpg", ".jpeg", ".png", ".gif", ".mp4", ".mp3",
    ".avi", ".mkv", ".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".ino",
    ".c", ".cpp", ".java", ".rb", ".go", ".rs",
}

SUSPICIOUS_PROCESS_PATTERNS = [
    "mimikatz", "procdump", "pwdump", "wce.exe", "fgdump", "gsecdump", "cachedump",
    "psexec", "wmic", "net user /add", "net localgroup", "netsh", "reg.exe export hklm\\sam",
    "vssadmin delete shadows", "bcdedit recoveryenabled no", "whoami /all", "systeminfo",
    "ipconfig /all", "tasklist", "nmap", "masscan", "nc.exe", "ncat", "certutil -decode",
    "powershell -enc", "powershell -w hidden", "cmd /c echo", "mshta", "wscript", "cscript",
    "regsvr32", "rundll32", "msiexec /q", "schtasks /create", "at.exe",
]
POWERSHELL_BAD_STRINGS = ["invoke-expression", "bypass", "encoded", "wget", "curl", "mimikatz", "invoke-mimikatz", "net user", "net localgroup"]

PORT_SERVICES = {80: "HTTP", 443: "HTTPS", 22: "SSH", 21: "FTP", 3389: "RDP", 3306: "MySQL", 5432: "PostgreSQL", 27017: "MongoDB", 9200: "Elasticsearch", 6379: "Redis", 5601: "Kibana", 8080: "HTTP-Alt", 8443: "HTTPS-Alt", 25: "SMTP", 587: "SMTP-TLS", 110: "POP3", 143: "IMAP"}

EVENT_TYPE_BY_ID = {
    4624: "Authentication", 4625: "Authentication", 4634: "Authentication", 4647: "Authentication", 4648: "Authentication", 4672: "Authentication", 4740: "Authentication",
    1: "Process Launch", 5: "Process Exit", 4688: "Process Launch", 4689: "Process Exit",
    3: "Network Connection", 5156: "Network Connection", 22: "Website Visit",
    2: "File Timestamp Modified", 11: "File Created", 23: "File Deleted", 4660: "File Deleted", 4663: "File Accessed",
    6416: "USB Device", 4103: "PowerShell", 4104: "PowerShell", 400: "PowerShell",
    6005: "System", 6006: "System", 6008: "System", 1074: "System", 7045: "Service",
    1116: "Defender Alert", 1117: "Defender Alert",
}


def nested_get(data: dict[str, Any], path: str, default: Any = None) -> Any:
    node: Any = data
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def field(raw: dict[str, Any], *names: str, default: str = "-") -> str:
    for name in names:
        value = nested_get(raw, name)
        if value not in (None, "", "-"):
            if isinstance(value, list):
                return str(value[0]) if value else default
            return str(value)
    return default


def event_id(raw: dict[str, Any]) -> int:
    value = nested_get(raw, "winlog.event_id") or nested_get(raw, "event.code") or raw.get("event_id") or 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def normalize_timestamp(value: Any) -> str:
    converted = kigali_iso(value)
    return converted or kigali_iso(utc_now()) or utc_now().isoformat()


def clean_username(value: str | None) -> str:
    if not value or value == "-":
        return "System"
    user = value.split("\\")[-1].strip()
    lower = user.lower()
    if lower.startswith("s-1-5-"):
        return "(system)"
    if lower in SYSTEM_ACCOUNTS or lower.startswith("dwm-") or lower.startswith("umfd-") or user.endswith("$"):
        return "(system)"
    return "SYSTEM" if value.upper().startswith("NT AUTHORITY\\") and lower == "system" else user


def username(raw: dict[str, Any]) -> str:
    return clean_username(field(raw, "winlog.event_data.TargetUserName", "winlog.event_data.SubjectUserName", "winlog.event_data.User", "winlog.user.name", default="System"))


def host_display(raw: dict[str, Any]) -> str:
    return field(raw, "winlog.computer_name", "host.hostname", "host.name", "agent.hostname", default="UNKNOWN-HOST").upper()


def host_filter(raw: dict[str, Any]) -> str:
    return host_display(raw).lower()


def exe_name(path: str | None) -> str:
    if not path or path == "-":
        return "unknown"
    return PureWindowsPath(path).name or path.split("/")[-1]


def friendly_app(path: str | None) -> str:
    name = exe_name(path)
    return KNOWN_APPS.get(name.lower(), name)


def command_line(raw: dict[str, Any]) -> str:
    return field(raw, "process.command_line", "winlog.event_data.CommandLine", "winlog.event_data.ScriptBlockText", default="")


def image_path(raw: dict[str, Any]) -> str:
    return field(raw, "process.executable", "process.name", "winlog.event_data.Image", "winlog.event_data.NewProcessName", "winlog.event_data.ProcessName", "winlog.event_data.Application", default="unknown")


def parent_image_path(raw: dict[str, Any]) -> str:
    return field(raw, "process.parent.executable", "process.parent.name", "winlog.event_data.ParentImage", "winlog.event_data.ParentProcessName", default="")


def command_text(raw: dict[str, Any]) -> str:
    return f"{image_path(raw)} {command_line(raw)}".lower()


def parse_ip(value: str | None):
    try:
        return ip_address(value or "")
    except ValueError:
        return None


def is_private_ip(value: str | None) -> bool:
    addr = parse_ip(value)
    return bool(addr and (addr.is_private or addr.is_loopback or addr.is_link_local))


def is_external_ip(value: str | None) -> bool:
    addr = parse_ip(value)
    return bool(addr and not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast))


def is_microsoft_ip(value: str | None) -> bool:
    return bool(value and value.startswith(MICROSOFT_IP_PREFIXES))


def resolve_ip_display(value: str | None) -> str:
    ip = value or ""
    if not ip:
        return "Unknown"
    if ip.startswith(("13.", "20.", "40.", "52.", "104.44.", "23.96.", "4.")):
        return f"Microsoft Azure ({ip})"
    if ip.startswith("150.171."):
        return f"Microsoft CDN ({ip})"
    if ip.startswith(("23.200.", "23.201.", "23.202.", "23.203.", "23.204.", "23.205.", "23.206.", "23.207.", "23.208.", "23.209.", "23.210.", "23.211.", "23.212.", "23.213.", "23.214.", "23.215.", "23.216.", "23.217.", "23.218.", "23.219.", "23.220.", "23.221.", "23.222.", "23.223.")):
        return f"Akamai CDN ({ip})"
    if ip.startswith(("142.250.", "142.251.", "172.217.", "216.58.")):
        return f"Google ({ip})"
    if ip.startswith(("31.13.", "157.240.", "163.70.", "185.60.")):
        return f"Meta/Facebook ({ip})"
    if ip.startswith(("199.16.", "199.59.", "104.244.")):
        return f"Twitter/X ({ip})"
    if ip.startswith(("151.101.", "199.232.")):
        return f"Fastly CDN ({ip})"
    if ip.startswith(("104.16.", "104.17.", "104.18.", "104.19.", "172.64.", "172.65.", "172.66.", "172.67.")):
        return f"Cloudflare ({ip})"
    if ip.startswith(("54.", "3.", "18.", "34.", "35.")):
        return f"AWS/Cloud ({ip})"
    if ip.startswith(("192.168.", "10.", "172.16.", "172.17.", "172.18.", "172.19.", "172.20.", "172.21.", "172.22.", "172.23.", "172.24.", "172.25.", "172.26.", "172.27.", "172.28.", "172.29.", "172.30.", "172.31.")):
        return f"Local Network ({ip})"
    if ip.startswith("127.") or ip == "::1":
        return f"Localhost ({ip})"
    return ip


def has_suspicious_process(raw: dict[str, Any]) -> bool:
    text = command_text(raw)
    return any(pattern in text for pattern in SUSPICIOUS_PROCESS_PATTERNS)


def clean_domain(domain: str) -> str:
    return (domain or "").strip().strip(".").lower()


def display_domain(domain: str) -> str:
    d = clean_domain(domain)
    parts = d.split(".")
    if len(parts) > 2 and parts[0] == "www":
        return ".".join(parts[1:])
    if len(parts) > 2 and parts[0] not in MEANINGFUL_SUBDOMAINS:
        root = ".".join(parts[-2:])
        return root if root in WEBSITE_WHITELIST or root.endswith(".rw") else d
    return d


def is_cdn_or_tracker_domain(domain: str) -> bool:
    d = clean_domain(domain)
    parts = d.split(".")
    if any(d.startswith(prefix) for prefix in BACKGROUND_PREFIXES):
        return True
    if len(parts) > 4:
        return True
    if len(parts) >= 3 and parts[0] in CDN_LEFT_PREFIXES:
        return True
    return any(token in d for token in CDN_DOMAIN_TOKENS)


def is_suspicious_domain(domain: str) -> bool:
    d = clean_domain(domain)
    return any(d.endswith(tld) for tld in SUSPICIOUS_TLDS)


def is_user_browsing_domain(domain: str, image: str | None = None) -> bool:
    d = clean_domain(domain)
    app = exe_name(image or "").lower()
    if app not in BROWSERS:
        return False
    if not d or "." not in d or "type: 5" in d:
        return False
    if parse_ip(d):
        return False
    if d.endswith(DNS_BLOCK_SUFFIXES):
        return False
    if d in SHOW_MAIN_ONLY or d in WEBSITE_WHITELIST or d.endswith(".rw") or d.endswith(".gov.rw"):
        return True
    if is_suspicious_domain(d):
        return True
    if is_cdn_or_tracker_domain(d):
        return False
    parts = d.split(".")
    if len(parts) > 3 and parts[0] not in MEANINGFUL_SUBDOMAINS:
        return False
    return not any(token in d for token in DNS_BLOCK_CONTAINS)


def query_domain(raw: dict[str, Any]) -> str:
    q = field(raw, "winlog.event_data.QueryName", "dns.question.name", default="-").strip(".")
    return q.lower()


def file_path(raw: dict[str, Any]) -> str:
    return field(raw, "winlog.event_data.TargetFilename", "winlog.event_data.ObjectName", "file.path", default="-")


def file_display(path: str) -> tuple[str, str]:
    if not path or path == "-":
        return "unknown file", "-"
    p = PureWindowsPath(path)
    return p.name or path, str(p.parent) if str(p.parent) != "." else "-"


def is_noise_file(path: str) -> bool:
    lower = path.lower()
    suffix = PureWindowsPath(path).suffix.lower()
    if ":zone.identifier" in lower:
        return True
    if "\\users\\" in lower and any(folder in lower for folder in ("\\desktop\\", "\\documents\\", "\\downloads\\", "\\pictures\\")):
        return False
    if suffix in USER_FILE_EXTENSIONS:
        return False
    return (
        lower.endswith((".tmp", ".temp", ".etl"))
        or PureWindowsPath(path).name.lower().startswith("~$")
        or "\\appdata\\local\\temp\\" in lower
        or "\\appdata\\local\\microsoft\\windows\\inetcache" in lower
        or "\\appdata\\local\\microsoft\\windows\\webcache" in lower
        or "\\cache\\" in lower
        or lower.endswith("\\thumbs.db")
        or lower.endswith("\\desktop.ini")
        or ("\\appdata\\" in lower and lower.endswith(".lnk"))
        or "\\prefetch\\" in lower
        or "\\windows\\system32\\winevt\\logs\\" in lower
    )


def severity_for(raw: dict[str, Any], activity_type: str) -> str:
    eid = event_id(raw)
    text = command_text(raw)
    path = file_path(raw).lower()
    if eid in {1116, 1117, 25, 4726, 7045, 8} or "mimikatz" in text:
        return "critical"
    if eid in {4625, 4672, 4698, 4728, 6008}:
        return "high"
    if eid in {4103, 4104} and any(term in text for term in POWERSHELL_BAD_STRINGS):
        return "critical" if "mimikatz" in text else "high"
    if eid in {1, 4688} and has_suspicious_process(raw):
        return "high"
    if eid == 4663 and ("\\sam" in path or "\\ntds" in path or "\\security" in path):
        return "high"
    if eid in {6416, 4660, 4720, 4722, 4723, 4724, 4725, 5140, 4740}:
        return "medium"
    if activity_type == "internal_connection":
        return "info"
    return "info"


def translate_dns(raw: dict[str, Any], user: str) -> dict[str, Any]:
    image = image_path(raw)
    app = friendly_app(image)
    domain = query_domain(raw)
    if is_user_browsing_domain(domain, image):
        domain = display_domain(domain)
        return {
            "description": f"{user} visited {domain} using {app}. DNS logs identify the site domain; exact page path/title require browser history or browser telemetry collection.",
            "event_type": "Website Visit",
            "activity_type": "website_visit",
            "ip": domain,
            "domain": domain,
            "website": domain,
            "url": f"https://{domain}/",
            "exact_url": None,
            "page_title": domain,
            "url_confidence": "domain_only",
            "explanation": "This was classified from Sysmon DNS Event ID 22. Windows DNS logs do not contain the browser tab title or full URL path.",
            "hidden_by_default": False,
            "severity": "medium" if is_suspicious_domain(domain) else "info",
        }
    return {"description": f"{exe_name(image)} performed DNS lookup for {domain} (background service)", "event_type": "DNS Background", "activity_type": "dns_background", "ip": domain, "hidden_by_default": True, "severity": "info"}


def translate_process(raw: dict[str, Any], user: str, eid: int) -> dict[str, Any]:
    image = image_path(raw)
    parent = parent_image_path(raw)
    app = friendly_app(image)
    exe = exe_name(image).lower()
    parent_exe = exe_name(parent).lower()
    cmd = command_line(raw).strip()
    user_launched = parent_exe in {"explorer.exe", "cmd.exe", "powershell.exe", "pwsh.exe"} or user != "(system)"
    hidden = exe in SYSTEM_PROCESS_NOISE and (parent_exe in SYSTEM_PROCESS_NOISE or user == "(system)")
    if eid in {5, 4689}:
        if exe in BROWSERS or exe in SYSTEM_PROCESS_NOISE:
            hidden = True
        desc = f"{user} closed {app}"
        activity = "process_exit"
        event_type_name = "Process Exit"
    elif exe in {"cmd.exe", "powershell.exe", "pwsh.exe"} and cmd:
        activity = "suspicious_command" if has_suspicious_process(raw) else "command"
        event_type_name = "PowerShell" if "powershell" in exe or exe == "pwsh.exe" else "Process Launch"
        command = cmd[:200]
        desc = f"{user} ran {app} command: {command}" if not has_suspicious_process(raw) else f"{user} ran: {command}"
    else:
        desc = f"{user} opened {app}"
        activity = "process_launch"
        event_type_name = "Process Launch"
        if user_launched and parent_exe == "explorer.exe":
            hidden = False
    return {"description": desc, "event_type": event_type_name, "activity_type": activity, "process": exe_name(image), "hidden_by_default": hidden, "severity": severity_for(raw, activity)}


def translate_network(raw: dict[str, Any]) -> dict[str, Any] | None:
    src = field(raw, "source.ip", "winlog.event_data.SourceIp", "winlog.event_data.SourceAddress", default="")
    dst = field(raw, "destination.ip", "winlog.event_data.DestinationIp", "winlog.event_data.DestAddress", default="")
    port_value = field(raw, "destination.port", "winlog.event_data.DestinationPort", "winlog.event_data.DestPort", default="0")
    try:
        port = int(port_value)
    except ValueError:
        port = 0
    app = friendly_app(image_path(raw))
    exe = exe_name(image_path(raw)).lower()
    if parse_ip(src) and parse_ip(dst) and parse_ip(src).is_loopback and parse_ip(dst).is_loopback:
        return None
    if exe in SYSTEM_PROCESS_NOISE and is_microsoft_ip(dst):
        return None
    if exe in SYSTEM_PROCESS_NOISE and (is_private_ip(dst) or parse_ip(dst) and parse_ip(dst).is_loopback):
        return None
    service = PORT_SERVICES.get(port, str(port) if port else "unknown")
    dst_display = resolve_ip_display(dst)
    if is_external_ip(dst):
        if exe in BROWSERS:
            return {"description": f"{app} connected to {dst_display}:{port} ({service})", "event_type": "Browser Connections", "activity_type": "browser_connection", "ip": dst, "dest_ip": dst, "dest_display": dst_display, "hidden_by_default": True, "severity": "info"}
        if exe in DEV_TOOLS or exe.endswith("_cli.exe"):
            unusual = port not in {80, 443}
            return {"description": f"{app} connected to {dst_display}:{port} ({service})", "event_type": "App Network Activity", "activity_type": "dev_tool_connection", "ip": dst, "dest_ip": dst, "dest_display": dst_display, "hidden_by_default": not unusual, "severity": "medium" if unusual else "info"}
        return {"description": f"{app} connected to {dst_display}:{port} ({service})", "event_type": "Network Connection", "activity_type": "external_connection", "ip": dst, "dest_ip": dst, "dest_display": dst_display, "hidden_by_default": False, "severity": "info"}
    return {"description": f"{app} made internal connection to {dst_display}:{port} ({service})", "event_type": "Internal Connection", "activity_type": "internal_connection", "ip": dst, "dest_ip": dst, "dest_display": dst_display, "hidden_by_default": True, "severity": "info"}


def translate_file(raw: dict[str, Any], user: str, eid: int) -> dict[str, Any]:
    path = file_path(raw)
    name, parent = file_display(path)
    hidden = is_noise_file(path)
    lower_path = path.lower()
    if ":zone.identifier" in lower_path:
        hidden = True
    is_recycle_bin = "$recycle.bin" in lower_path or "recycler" in lower_path
    if eid == 2:
        desc = f"{user} changed timestamp for {name} in {parent}"
        event_type_name, activity = "File Timestamp Modified", "file_timestamp_modified"
    elif eid == 11:
        suffix = PureWindowsPath(path).suffix.lower()
        if is_recycle_bin:
            desc = f"{user} sent to Recycle Bin: {name}"
            event_type_name, activity = "File Deleted", "file_deleted"
        elif suffix:
            if suffix in {".exe", ".msi", ".bat", ".cmd"} and "\\downloads\\" in lower_path and not hidden:
                desc = f"New installer detected: {name} in {parent}"
                event_type_name, activity = "Installer Created", "file_installed"
            else:
                desc = f"{user} created file: {name} in {parent}"
                event_type_name, activity = "File Created", "file_created"
        else:
            desc = f"{user} created folder: {name} in {parent}"
            event_type_name, activity = "Folder Created", "folder_created"
    elif eid in {23, 4660}:
        if is_recycle_bin:
            desc = f"{user} permanently deleted: {name}" if eid == 23 else f"{user} sent to Recycle Bin: {name}"
        else:
            desc = f"{user} deleted: {name} (from {parent})" if eid == 23 else f"{user} permanently deleted: {name}"
        event_type_name, activity = "File Deleted", "file_deleted"
    else:
        access_mask = field(raw, "winlog.event_data.AccessMask", "winlog.event_data.AccessList", default="").lower()
        if "0x10000" in access_mask or "delete" in access_mask:
            verb, activity = "deleted", "file_deleted"
        elif "0x2" in access_mask or "write" in access_mask:
            verb, activity = "modified", "file_modified"
        elif "0x20" in access_mask or "execute" in access_mask:
            verb, activity = "executed", "file_executed"
        elif "0x80" in access_mask or "read" in access_mask or "0x1" in access_mask:
            verb, activity = "read", "file_accessed"
        else:
            verb, activity = "accessed", "file_accessed"
        desc = f"{user} {verb} file: {name}" if name != "unknown file" else f"{user} {verb} file: {path}"
        event_type_name = "File Accessed" if activity == "file_accessed" else "File Modified" if activity == "file_modified" else "File Deleted" if activity == "file_deleted" else "File Executed"
    action_labels = {
        "file_created": "Created",
        "folder_created": "Created folder",
        "file_deleted": "Deleted",
        "file_modified": "Modified",
        "file_executed": "Executed",
        "file_accessed": "Accessed",
        "file_timestamp_modified": "Timestamp modified / possible rename or move",
        "file_installed": "Installer created",
    }
    return {
        "description": desc,
        "event_type": event_type_name,
        "activity_type": activity,
        "file_action": action_labels.get(activity, "Accessed"),
        "file": name,
        "path": path,
        "folder": parent,
        "explanation": f"File event {eid}: {action_labels.get(activity, 'Accessed')} {name}. Parent folder: {parent}. Full path: {path}",
        "hidden_by_default": hidden,
        "severity": severity_for(raw, activity),
    }


def translate_login(raw: dict[str, Any], user: str, host: str, eid: int) -> dict[str, Any]:
    logon_type = field(raw, "winlog.event_data.LogonType", default="0")
    try:
        logon_int = int(logon_type)
    except ValueError:
        logon_int = 0
    logon_name = LOGON_TYPES.get(logon_int, f"Type {logon_type}")
    src_ip = field(raw, "source.ip", "winlog.event_data.IpAddress", default="-")
    hidden = user == "(system)" or logon_int in {4, 5} or user.upper().startswith(("DWM-", "UMFD-"))
    if eid == 4624:
        desc = f"{user} logged in via RDP from {src_ip}" if logon_int == 10 else f"{user} logged in to {host} ({logon_name})"
    elif eid == 4625:
        desc = f"FAILED login: wrong password for {user} (attempt from {src_ip})"
        hidden = False
    elif eid in {4634, 4647}:
        desc = f"{user} logged out of {host}"
    elif eid == 4648:
        target = field(raw, "winlog.event_data.TargetUserName", default="-")
        desc = f"{user} used explicit credentials to access as {target}"
    elif eid == 4672:
        desc = f"{user} logged in WITH ADMINISTRATOR PRIVILEGES"
        hidden = False
    elif eid == 4740:
        desc = f"Account {user} LOCKED OUT - too many failed attempts"
        hidden = False
    else:
        desc = f"{user} authentication event {eid}"
    return {"description": desc, "event_type": "Authentication", "activity_type": "authentication", "logon_type": logon_int, "ip": None if src_ip == "-" else src_ip, "hidden_by_default": hidden, "severity": severity_for(raw, "authentication")}


def translate_system(raw: dict[str, Any], user: str, host: str, eid: int) -> dict[str, Any]:
    if eid == 6005:
        desc, sev = f"{host} started up (system boot)", "info"
    elif eid == 6006:
        desc, sev = f"{host} shut down cleanly", "info"
    elif eid == 6008:
        desc, sev = f"{host} CRASHED or lost power (unexpected shutdown)", "high"
    elif eid == 1074:
        desc, sev = f"{user} restarted {host} - Reason: {field(raw, 'winlog.event_data.Reason', default='unknown')}", "medium"
    elif eid == 7045:
        desc, sev = f"NEW SERVICE INSTALLED on {host}: {field(raw, 'winlog.event_data.ServiceName')} ({field(raw, 'winlog.event_data.ServiceFileName')})", "critical"
    else:
        desc, sev = f"System event {eid} on {host}", "info"
    return {"description": desc, "event_type": "System", "activity_type": "system", "hidden_by_default": False, "severity": sev}


def translate_usb(raw: dict[str, Any], user: str) -> dict[str, Any]:
    device = field(raw, "winlog.event_data.DeviceDescription", "winlog.event_data.DeviceName", default="USB device")
    class_name = field(raw, "winlog.event_data.ClassName", "winlog.event_data.DeviceClass", default="")
    instance_id = field(raw, "winlog.event_data.DeviceInstanceId", "winlog.event_data.DeviceInstanceID", "winlog.event_data.DeviceId", "winlog.event_data.DeviceID", default="")
    desc = f"{user} plugged in USB/flash storage device: {device} ({class_name})" if class_name else f"{user} connected USB/flash storage device: {device}"
    return {
        "description": desc,
        "event_type": "USB Device",
        "activity_type": "usb_device",
        "device_name": device,
        "device_class": class_name,
        "device_instance_id": instance_id,
        "explanation": "Security Event ID 6416 indicates a new external device was recognized. Flash disks require Windows Removable Storage auditing or DriverFrameworks events to be shipped.",
        "hidden_by_default": False,
        "severity": "medium",
    }


def translate_powershell(raw: dict[str, Any], user: str) -> dict[str, Any]:
    script = field(raw, "winlog.event_data.ScriptBlockText", "winlog.event_data.CommandLine", "message", default="").strip()
    desc = f"{user} executed PowerShell: {script[:200]}"
    sev = "critical" if "mimikatz" in script.lower() else ("high" if any(term in script.lower() for term in POWERSHELL_BAD_STRINGS) else "info")
    return {"description": desc, "event_type": "PowerShell", "activity_type": "powershell", "hidden_by_default": False, "severity": sev}


def translate_event(raw_es_doc: dict[str, Any]) -> dict[str, Any] | None:
    raw = raw_es_doc.get("_source", raw_es_doc)
    eid = event_id(raw)
    user = username(raw)
    host = host_display(raw)
    base: dict[str, Any] = {}
    if eid == 22:
        base = translate_dns(raw, user)
    elif eid in {1, 5, 4688, 4689}:
        base = translate_process(raw, user, eid)
    elif eid in {3, 5156}:
        maybe = translate_network(raw)
        if maybe is None:
            return None
        base = maybe
    elif eid in {2, 11, 23, 4660, 4663}:
        base = translate_file(raw, user, eid)
    elif eid in {4624, 4625, 4634, 4647, 4648, 4672, 4740}:
        base = translate_login(raw, user, host, eid)
    elif eid == 6416:
        base = translate_usb(raw, user)
    elif eid in {4103, 4104, 400}:
        base = translate_powershell(raw, user)
    elif eid in {6005, 6006, 6008, 1074, 7045}:
        base = translate_system(raw, user, host, eid)
    elif eid in {1116, 1117}:
        base = {"description": f"MALWARE DETECTED on {host}: {field(raw, 'winlog.event_data.ThreatName', default='unknown threat')}", "event_type": "Defender Alert", "activity_type": "defender_alert", "hidden_by_default": False, "severity": "critical"}
    else:
        base = {"description": f"Windows event {eid} observed on {host}", "event_type": EVENT_TYPE_BY_ID.get(eid, "System"), "activity_type": "raw_event", "hidden_by_default": True, "severity": severity_for(raw, "raw_event")}
    return {
        "timestamp": normalize_timestamp(raw.get("@timestamp")),
        "host": host,
        "host_filter": host_filter(raw),
        "username": user,
        "event_id": eid,
        "event_type": base.get("event_type", EVENT_TYPE_BY_ID.get(eid, "System")),
        "activity_type": base.get("activity_type", "raw_event"),
        "description": base["description"],
        "severity": base.get("severity", severity_for(raw, base.get("activity_type", ""))),
        "ip": base.get("ip") or field(raw, "source.ip", "winlog.event_data.IpAddress", "destination.ip", "winlog.event_data.DestinationIp", default=None),
        "process": base.get("process") or exe_name(image_path(raw)),
        "file": base.get("file"),
        "path": base.get("path"),
        "domain": base.get("domain"),
        "website": base.get("website"),
        "url": base.get("url"),
        "exact_url": base.get("exact_url"),
        "page_title": base.get("page_title"),
        "url_confidence": base.get("url_confidence"),
        "file_action": base.get("file_action"),
        "folder": base.get("folder"),
        "device_name": base.get("device_name"),
        "device_class": base.get("device_class"),
        "device_instance_id": base.get("device_instance_id"),
        "explanation": base.get("explanation"),
        "hidden_by_default": bool(base.get("hidden_by_default", False)),
        "raw": raw,
    }


def assign_severity(raw: dict[str, Any]) -> str:
    return severity_for(raw, "")


def classify_event(raw: dict[str, Any]) -> str:
    return EVENT_TYPE_BY_ID.get(event_id(raw), "System")
