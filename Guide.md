# Complete Guide: Configuring Winlogbeat, Sysmon, and Full Windows Auditing for UBA

This guide provides all necessary steps to enable comprehensive logging on Windows client machines, including Sysmon, Windows auditing (all subcategories), PowerShell logging, DNS logging, and Winlogbeat configuration to forward logs to Elasticsearch.

## Prerequisites

- Windows client machine (Windows 10/11, Windows Server 2016+)
- Administrative access (PowerShell as Administrator)
- Elasticsearch server IP address and credentials (e.g., `192.168.58.245`, username `elastic`, password `UBA123`)
- Internet access to download tools (Sysmon, Winlogbeat)

---

## Step 1: Install and Configure Sysmon

Sysmon provides detailed process, network, and file activity monitoring.

### 1.1 Download and Install Sysmon

```powershell
# Run as Administrator
Invoke-WebRequest -Uri "https://download.sysinternals.com/files/Sysmon.zip" -OutFile "$env:TEMP\Sysmon.zip"
Expand-Archive "$env:TEMP\Sysmon.zip" -DestinationPath "C:\Sysmon" -Force

# Download the recommended SwiftOnSecurity configuration
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/SwiftOnSecurity/sysmon-config/master/sysmonconfig-export.xml" -OutFile "C:\Sysmon\sysmonconfig-export.xml"

# Install Sysmon with the configuration
cd C:\Sysmon
.\Sysmon64.exe -accepteula -i sysmonconfig-export.xml

# Verify installation
Get-Service Sysmon64




1.2 Verify Sysmon Events
Sysmon events are written to the Microsoft-Windows-Sysmon/Operational log. You can test by generating a process (e.g., opening Notepad) and checking:


Get-WinEvent -LogName "Microsoft-Windows-Sysmon/Operational" -MaxEvents 10

Step 2: Enable Complete Windows Auditing
This section enables all available audit subcategories, command line logging, PowerShell logging, DNS logging, firewall logging, and WMI tracing.

2.1 Enable All Audit Subcategories
Run the following PowerShell commands as Administrator:

# Account Logon
auditpol /set /subcategory:"Kerberos Authentication Service" /success:enable /failure:enable
auditpol /set /subcategory:"Kerberos Service Ticket Operations" /success:enable /failure:enable
auditpol /set /subcategory:"Other Account Logon Events" /success:enable /failure:enable
auditpol /set /subcategory:"Credential Validation" /success:enable /failure:enable

# Account Management
auditpol /set /subcategory:"User Account Management" /success:enable /failure:enable
auditpol /set /subcategory:"Computer Account Management" /success:enable /failure:enable
auditpol /set /subcategory:"Security Group Management" /success:enable /failure:enable
auditpol /set /subcategory:"Distribution Group Management" /success:enable /failure:enable
auditpol /set /subcategory:"Application Group Management" /success:enable /failure:enable
auditpol /set /subcategory:"Other Account Management Events" /success:enable /failure:enable

# Detailed Tracking
auditpol /set /subcategory:"Process Creation" /success:enable /failure:enable
auditpol /set /subcategory:"Process Termination" /success:enable /failure:enable
auditpol /set /subcategory:"DPAPI Activity" /success:enable /failure:enable
auditpol /set /subcategory:"RPC Events" /success:enable /failure:enable
auditpol /set /subcategory:"Plug and Play Events" /success:enable /failure:enable
auditpol /set /subcategory:"Token Right Adjusted Events" /success:enable /failure:enable

# Logon/Logoff
auditpol /set /subcategory:"Logon" /success:enable /failure:enable
auditpol /set /subcategory:"Logoff" /success:enable /failure:enable
auditpol /set /subcategory:"Account Lockout" /success:enable /failure:enable
auditpol /set /subcategory:"IPsec Main Mode" /success:enable /failure:enable
auditpol /set /subcategory:"IPsec Quick Mode" /success:enable /failure:enable
auditpol /set /subcategory:"IPsec Extended Mode" /success:enable /failure:enable
auditpol /set /subcategory:"Special Logon" /success:enable /failure:enable
auditpol /set /subcategory:"Other Logon/Logoff Events" /success:enable /failure:enable
auditpol /set /subcategory:"Network Policy Server" /success:enable /failure:enable

# Object Access
auditpol /set /subcategory:"File System" /success:enable /failure:enable
auditpol /set /subcategory:"Registry" /success:enable /failure:enable
auditpol /set /subcategory:"Kernel Object" /success:enable /failure:enable
auditpol /set /subcategory:"SAM" /success:enable /failure:enable
auditpol /set /subcategory:"Certification Services" /success:enable /failure:enable
auditpol /set /subcategory:"Application Generated" /success:enable /failure:enable
auditpol /set /subcategory:"Handle Manipulation" /success:enable /failure:enable
auditpol /set /subcategory:"File Share" /success:enable /failure:enable
auditpol /set /subcategory:"Filtering Platform Packet Drop" /success:enable /failure:enable
auditpol /set /subcategory:"Filtering Platform Connection" /success:enable /failure:enable
auditpol /set /subcategory:"Other Object Access Events" /success:enable /failure:enable
auditpol /set /subcategory:"Detailed File Share" /success:enable /failure:enable
auditpol /set /subcategory:"Removable Storage" /success:enable /failure:enable
auditpol /set /subcategory:"Central Policy Staging" /success:enable /failure:enable

# Policy Change
auditpol /set /subcategory:"Authentication Policy Change" /success:enable /failure:enable
auditpol /set /subcategory:"Authorization Policy Change" /success:enable /failure:enable
auditpol /set /subcategory:"MPSSVC Rule-Level Policy Change" /success:enable /failure:enable
auditpol /set /subcategory:"Filtering Platform Policy Change" /success:enable /failure:enable
auditpol /set /subcategory:"Other Policy Change Events" /success:enable /failure:enable

# Privilege Use
auditpol /set /subcategory:"Sensitive Privilege Use" /success:enable /failure:enable
auditpol /set /subcategory:"Non Sensitive Privilege Use" /success:enable /failure:enable
auditpol /set /subcategory:"Other Privilege Use Events" /success:enable /failure:enable

# System
auditpol /set /subcategory:"Security State Change" /success:enable /failure:enable
auditpol /set /subcategory:"Security System Extension" /success:enable /failure:enable
auditpol /set /subcategory:"System Integrity" /success:enable /failure:enable
auditpol /set /subcategory:"IPsec Driver" /success:enable /failure:enable
auditpol /set /subcategory:"Other System Events" /success:enable /failure:enable

# Global Object Access Auditing (if available)
auditpol /set /subcategory:"Global Object Access Auditing" /success:enable /failure:enable 2>$null


2.2 Enable Command Line Logging (Critical for Process Details)
reg add "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit" /v ProcessCreationIncludeCmdLine_Enabled /t REG_DWORD /d 1 /f

2.3 Enable PowerShell Logging
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging" /v EnableScriptBlockLogging /t REG_DWORD /d 1 /f
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging" /v EnableModuleLogging /t REG_DWORD /d 1 /f
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging" /v EnableScriptBlockInvocationLogging /t REG_DWORD /d 1 /f

2.4 Enable DNS Logging (Websites Visited)
wevtutil sl Microsoft-Windows-DNS-Client/Operational /e:true
reg add "HKLM\SYSTEM\CurrentControlSet\Services\Dnscache\Parameters" /v EnableLogging /t REG_DWORD /d 1 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Services\Dnscache\Parameters" /v EnableNetmonDebug /t REG_DWORD /d 1 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Services\Dnscache\Parameters" /v LogFilePath /t REG_SZ /d "C:\Windows\System32\LogFiles\DNS\dns.log" /f

# Restart DNS Client service
Restart-Service Dnscache -Force


2.5 Enable Windows Firewall Logging
netsh advfirewall set currentprofile logging filename %systemroot%\system32\LogFiles\Firewall\pfirewall.log
netsh advfirewall set currentprofile logging droppedconnections enable
netsh advfirewall set currentprofile logging allowedconnections enable

2.6 Enable WMI Activity Tracing
wevtutil sl Microsoft-Windows-WMI-Activity/Operational /e:true

2.7 Enable RDP/Terminal Services Logging (if RDP is used)
wevtutil sl Microsoft-Windows-TerminalServices-LocalSessionManager/Operational /e:true
wevtutil sl Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational /e:true

2.8 Verify Auditing Settings
auditpol /get /category:*

Step 3: Install and Configure Winlogbeat
Winlogbeat forwards Windows event logs to Elasticsearch.

3.1 Download and Extract Winlogbeat

# Set your Elasticsearch server IP (CHANGE THIS)
$ServerIP = "192.168.58.245"

# Download Winlogbeat 9.4.1
Invoke-WebRequest -Uri "https://artifacts.elastic.co/downloads/beats/winlogbeat/winlogbeat-9.4.1-windows-x86_64.zip" -OutFile "$env:TEMP\winlogbeat.zip"

# Extract to Program Files
Expand-Archive "$env:TEMP\winlogbeat.zip" -DestinationPath "C:\Program Files\Elastic\Beats\" -Force
Rename-Item "C:\Program Files\Elastic\Beats\winlogbeat-9.4.1-windows-x86_64" "C:\Program Files\Elastic\Beats\winlogbeat"

3.2 Create Winlogbeat Configuration File
Create C:\Program Files\Elastic\Beats\winlogbeat\winlogbeat.yml with the following content:
```
winlogbeat.event_logs:
  - name: Application
    ignore_older: 72h
  - name: Security
    ignore_older: 72h
  - name: System
    ignore_older: 72h
  - name: Microsoft-Windows-Sysmon/Operational
    ignore_older: 72h
  - name: Microsoft-Windows-DNS-Client/Operational
    ignore_older: 72h
  - name: PowerShell/Operational
    ignore_older: 72h
  - name: Microsoft-Windows-WMI-Activity/Operational
    ignore_older: 72h
  - name: Microsoft-Windows-TerminalServices-LocalSessionManager/Operational
    ignore_older: 72h
  - name: Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational
    ignore_older: 72h

output.elasticsearch:
  hosts: ["http://192.168.58.245:9200"]   # Replace with your server IP
  username: "elastic"
  password: "UBA123"

setup.template.name: "winlogbeat"
setup.template.pattern: "winlogbeat-*"
setup.ilm.enabled: true
setup.ilm.policy_name: "uba-logs-policy"

logging.level: info
logging.to_files: true
logging.files:
  path: C:/ProgramData/winlogbeat/Logs
  name: winlogbeat
  keepfiles: 7
  permissions: 0644

processors:
  - add_host_metadata: ~
  - add_cloud_metadata: ~
  - add_locale: ~
```

Note: Replace 192.168.58.245 with your actual Elasticsearch server IP and adjust password if different.


3.3 Test the Configuration
cd "C:\Program Files\Elastic\Beats\winlogbeat"
.\winlogbeat.exe test config -c winlogbeat.yml
.\winlogbeat.exe test output -c winlogbeat.yml


3.4 Install and Start Winlogbeat as a Windows Service
.\install-service-winlogbeat.ps1
Start-Service winlogbeat

# Verify service is running
Get-Service winlogbeat

# Check initial logs
Get-Content "C:\ProgramData\winlogbeat\Logs\winlogbeat" -Tail 20

Step 4: Configure Firewall Rules on Client
Allow Winlogbeat to send logs to Elasticsearch:

New-NetFirewallRule -DisplayName "Winlogbeat Outbound to Elasticsearch" -Direction Outbound -Action Allow -Protocol TCP -RemotePort 9200

(Optional) Allow DNS over HTTPS for better website tracking:
New-NetFirewallRule -DisplayName "DNS over HTTPS" -Direction Outbound -Action Allow -Protocol TCP -RemotePort 443 -RemoteAddress 1.1.1.1,8.8.8.8

Step 5: Verification and Testing
5.1 On Client: Verify Events Are Being Collected

# Check if Winlogbeat is sending events
cd "C:\Program Files\Elastic\Beats\winlogbeat"
.\winlogbeat.exe -c winlogbeat.yml -e -once

5.2 On Elasticsearch Server: Check Incoming Logs
# Check total count
curl.exe -u elastic:UBA123 "http://localhost:9200/winlogbeat-*/_count"

# View latest events
curl.exe -s -u elastic:UBA123 "http://localhost:9200/winlogbeat-*/_search?size=5&sort=@timestamp:desc&pretty"


5.3 Generate Test Events
Open any application (e.g., Notepad, VS Code) → triggers Sysmon process creation (Event ID 1) and Security 4688.

Visit a website (e.g., google.com) → triggers DNS event (Event ID 3008) and network connection (Sysmon Event ID 3).

Run a PowerShell command: Write-Host "Test" → triggers PowerShell logs.

5.4 Query Specific Event Types

# Process creations
curl.exe -u elastic:UBA123 "http://localhost:9200/winlogbeat-*/_search?q=winlog.event_id:4688&size=10&pretty"

# Sysmon network connections
curl.exe -u elastic:UBA123 "http://localhost:9200/winlogbeat-*/_search?q=winlog.event_id:3&size=10&pretty"

# DNS queries
curl.exe -u elastic:UBA123 "http://localhost:9200/winlogbeat-*/_search?q=winlog.channel:*DNS*&size=10&pretty"


Step 6: Optional Enhancements
6.1 Enable File System Auditing for Specific Folders

# Example: Audit access to sensitive folder
$path = "C:\SensitiveData"
$acl = Get-Acl $path
$rule = New-Object System.Security.AccessControl.FileSystemAuditRule("Everyone", "Read,Write", "Success", "None", "None")
$acl.AddAuditRule($rule)
Set-Acl $path $acl

6.2 Enable Registry Auditing for Specific Keys
# Audit changes to startup registry
$key = "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
$acl = Get-Acl $key
$rule = New-Object System.Security.AccessControl.RegistryAuditRule("Everyone", "SetValue,CreateSubKey", "Success", "None", "None")
$acl.AddAuditRule($rule)
Set-Acl $key $acl

