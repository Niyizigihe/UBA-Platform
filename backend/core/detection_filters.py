from __future__ import annotations

import time
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

SYSTEM_ACCOUNTS = {
    "system", "local service", "network service", "anonymous logon",
    "window manager", "font driver host", "(system)", "nt authority",
}

WINDOWS_SYSTEM_PROCESSES = {
    "svchost.exe", "lsass.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "smss.exe", "system", "registry", "fontdrvhost.exe",
    "dwm.exe", "sihost.exe", "taskhostw.exe", "runtimebroker.exe",
    "searchindexer.exe", "msmpeng.exe", "sgrmbroker.exe", "wmiprvse.exe",
    "dllhost.exe", "conhost.exe", "audiodg.exe", "spoolsv.exe",
    "searchhost.exe", "systemsettings.exe", "lockapp.exe",
    "shellexperiencehost.exe", "startmenuexperiencehost.exe",
    "backgroundtaskhost.exe", "identity_helper.exe", "useroobebroker.exe",
    "musnotifyicon.exe", "speechruntime.exe", "perfwatson2.exe",
    "werfault.exe", "wermgr.exe", "tiworker.exe", "trustedinstaller.exe",
    "vdsldr.exe", "dataexchangehost.exe", "devicecensus.exe", "usoclient.exe",
    "mousocoreworker.exe", "waasmedic.exe", "wuauclt.exe",
    "securityhealthservice.exe", "securityhealthsystray.exe", "nissrv.exe",
    "mpcmdrun.exe", "mpcopyaccelerator.exe", "agentactivationruntime.exe",
    "aggregatorhost.exe", "comppkgsrv.exe", "compattelrunner.exe",
    "ddvdatacollector.exe", "ddvhostservice.exe", "ddvrulesprocessor.exe",
    "dismhost.exe", "doskey.exe", "eudcedit.exe", "fsb.exe",
    "genvalobj.exe", "gfxdownloadwrapper.exe", "hpcustparticipviewer.exe",
    "hxtsr.exe", "hxcalendarappimm.exe", "inputpersonalization.exe",
    "languagecomponentsinstaller.exe", "microsoftedgeupdate.exe",
    "microsoftedgeupdatebroker.exe", "microsoftedgeupdatecore.exe",
    "msedgewebview2.exe", "msteams.exe", "nvnodelauncher_x86.exe",
    "nvdisplay.container.exe", "nvsphelper64.exe", "officesvcmgr.exe",
    "onedrivestandaloneupdater.exe", "phoneexperiencehost.exe",
    "pinningconfirmationdialog.exe", "printdialog.exe", "rtkuwp.exe",
    "rundll32.exe", "settingsynchost.exe", "smartscreen.exe",
    "sihclient.exe", "sleepstudy.exe", "storsvc.exe", "systemidleprocess",
    "textinputhost.exe", "upfc.exe", "vds.exe", "winstore.app.exe",
    "wlanext.exe", "wsreset.exe", "wudfhost.exe", "applicationframehost.exe",
}

ALWAYS_HIDE_SYSTEM_PROCESSES = {
    "svchost.exe", "lsass.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "smss.exe", "audiodg.exe", "backgroundtaskhost.exe",
    "identity_helper.exe", "runtimebroker.exe", "searchindexer.exe",
    "wmiprvse.exe", "dllhost.exe", "fontdrvhost.exe", "dwm.exe",
    "sihost.exe", "taskhostw.exe",
}

_settings_cache: dict[str, Any] = {"ts": 0.0, "data": {}}


def setting_enabled(settings: dict, canonical: str, legacy: str | None = None, default: bool = True) -> bool:
    if canonical in settings:
        return bool(settings[canonical])
    if legacy and legacy in settings:
        return bool(settings[legacy])
    return default


async def get_cached_settings(mongo: AsyncIOMotorDatabase) -> dict:
    now = time.time()
    if now - float(_settings_cache["ts"]) < 30:
        return dict(_settings_cache["data"])
    doc = await mongo.settings.find_one({"_id": "app"}) or {}
    _settings_cache["ts"] = now
    _settings_cache["data"] = doc
    return dict(doc)


def build_detection_must_not(settings: dict) -> list[dict]:
    if setting_enabled(settings, "show_all_raw", "show_all_raw_events", False):
        return []

    must_not: list[dict] = []
    if setting_enabled(settings, "hide_system_accounts", "hide_system_account_events", True):
        accounts = ["SYSTEM", "LOCAL SERVICE", "NETWORK SERVICE", "ANONYMOUS LOGON", "Window Manager", "Font Driver Host"]
        must_not.extend([
            {"terms": {"winlog.event_data.TargetUserName": accounts}},
            {"terms": {"winlog.event_data.SubjectUserName": accounts}},
        ])
    if setting_enabled(settings, "hide_machine_accounts", None, True):
        must_not.extend([
            {"wildcard": {"winlog.event_data.TargetUserName": "*$"}},
            {"wildcard": {"winlog.event_data.SubjectUserName": "*$"}},
            {"prefix": {"winlog.event_data.TargetUserName": "DWM-"}},
            {"prefix": {"winlog.event_data.TargetUserName": "UMFD-"}},
            {"prefix": {"winlog.event_data.SubjectUserName": "DWM-"}},
            {"prefix": {"winlog.event_data.SubjectUserName": "UMFD-"}},
        ])
    if setting_enabled(settings, "hide_loopback_connections", "hide_loopback_network_connections", True):
        must_not.append({
            "bool": {
                "must": [
                    {"terms": {"winlog.event_id": [3, 5156]}},
                    {"terms": {"winlog.event_data.SourceAddress": ["127.0.0.1", "::1"]}},
                    {"terms": {"winlog.event_data.DestAddress": ["127.0.0.1", "::1"]}},
                ]
            }
        })
    return must_not


def should_hide_event(event: dict, settings: dict, explicit_event_type: str | None = None) -> bool:
    if setting_enabled(settings, "show_all_raw", "show_all_raw_events", False):
        return False

    username = str(event.get("username") or "").lower()
    process = str(event.get("process_name") or event.get("process") or "").lower()
    activity_type = str(event.get("activity_type") or "")

    # USB device detection often comes from Security 6416 or DriverFrameworks events
    # where Windows does not attach a human username. Do not hide those fallback rows
    # as "system noise" or the USB page appears empty even when the source events exist.
    if activity_type == "usb_device":
        return False

    if setting_enabled(settings, "hide_system_accounts", "hide_system_account_events", True):
        if username in SYSTEM_ACCOUNTS:
            return True

    if setting_enabled(settings, "hide_machine_accounts", None, True):
        if username.endswith("$") or username.startswith("dwm-") or username.startswith("umfd-"):
            return True

    if setting_enabled(settings, "hide_background_dns", "hide_background_dns_queries", True):
        if activity_type == "dns_background" and explicit_event_type != "DNS Background":
            return True

    if setting_enabled(settings, "hide_loopback_connections", "hide_loopback_network_connections", True):
        if activity_type in {"loopback_connection", "internal_connection"} and explicit_event_type != "Internal Connection":
            return True

    if setting_enabled(settings, "hide_windows_system_processes", "hide_known_windows_processes", True):
        if process in WINDOWS_SYSTEM_PROCESSES:
            if username in SYSTEM_ACCOUNTS or process in ALWAYS_HIDE_SYSTEM_PROCESSES:
                return True
        if event.get("hidden_by_default") and explicit_event_type not in {"DNS Background", "Internal Connection", "Browser Connections", "App Network Activity"}:
            return True

    return False
