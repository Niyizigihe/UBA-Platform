# Run as Administrator on every monitored Windows endpoint.
# Enables the audit policies and event channels required for richer UBA logs.

$ErrorActionPreference = "Stop"

function Enable-AuditSubcategory {
    param([Parameter(Mandatory = $true)][string]$Name)
    Write-Host "Enabling audit policy: $Name"
    auditpol /set /subcategory:"$Name" /success:enable /failure:enable | Out-Host
}

Enable-AuditSubcategory "Logon"
Enable-AuditSubcategory "Logoff"
Enable-AuditSubcategory "Account Lockout"
Enable-AuditSubcategory "Credential Validation"
Enable-AuditSubcategory "Process Creation"
Enable-AuditSubcategory "Removable Storage"
Enable-AuditSubcategory "File System"
Enable-AuditSubcategory "File Share"
Enable-AuditSubcategory "Filtering Platform Connection"

Write-Host "Enabling command line capture for process creation"
New-Item -Path "HKLM:\Software\Microsoft\Windows\CurrentVersion\Policies\System\Audit" -Force | Out-Null
New-ItemProperty -Path "HKLM:\Software\Microsoft\Windows\CurrentVersion\Policies\System\Audit" `
    -Name "ProcessCreationIncludeCmdLine_Enabled" -PropertyType DWord -Value 1 -Force | Out-Null

Write-Host "Enabling PowerShell script block and module logging"
New-Item -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging" -Force | Out-Null
New-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging" `
    -Name "EnableScriptBlockLogging" -PropertyType DWord -Value 1 -Force | Out-Null
New-Item -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging\ModuleNames" -Force | Out-Null
New-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging" `
    -Name "EnableModuleLogging" -PropertyType DWord -Value 1 -Force | Out-Null
New-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging\ModuleNames" `
    -Name "*" -PropertyType String -Value "*" -Force | Out-Null

Write-Host "Enabling USB DriverFrameworks event channel"
wevtutil sl Microsoft-Windows-DriverFrameworks-UserMode/Operational /e:true

Write-Host "Enabling Sysmon channel if Sysmon is installed"
wevtutil sl Microsoft-Windows-Sysmon/Operational /e:true

Write-Host "Reminder: configure Sysmon with FileCreate, FileCreateTime, FileDelete, NetworkConnect, DNSQuery and ProcessCreate rules."
Write-Host "Required Sysmon event IDs: 1, 2, 3, 5, 11, 22, 23, 25."
Write-Host "For file delete logging, Sysmon 8.0+ is required and FileDelete rules must be present in sysmonconfig.xml."

Write-Host "Restarting Winlogbeat if installed"
$service = Get-Service -Name "winlogbeat" -ErrorAction SilentlyContinue
if ($service) {
    Restart-Service -Name "winlogbeat" -Force
    Write-Host "Winlogbeat restarted."
} else {
    Write-Host "Winlogbeat service not found. Install/start Winlogbeat after updating winlogbeat.yml."
}

Write-Host "UBA logging permissions enabled. Reconnect USB and perform file actions to test."
