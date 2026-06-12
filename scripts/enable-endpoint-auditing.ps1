$ErrorActionPreference = "Stop"

function Invoke-Safe {
    param(
        [Parameter(Mandatory = $true)][scriptblock]$Script,
        [Parameter(Mandatory = $true)][string]$Label
    )
    try {
        & $Script
        Write-Host "[Audit] $Label" -ForegroundColor Green
    } catch {
        Write-Warning "[Audit] Failed: $Label :: $($_.Exception.Message)"
    }
}

$auditSubcategories = @(
    "Logon",
    "Logoff",
    "Account Lockout",
    "Special Logon",
    "Other Logon/Logoff Events",
    "Credential Validation",
    "Kerberos Authentication Service",
    "Kerberos Service Ticket Operations",
    "Other Account Logon Events",
    "User Account Management",
    "Computer Account Management",
    "Security Group Management",
    "Distribution Group Management",
    "Application Group Management",
    "Other Account Management Events",
    "Process Creation",
    "Process Termination",
    "DPAPI Activity",
    "RPC Events",
    "Plug and Play Events",
    "Token Right Adjusted Events",
    "File System",
    "Registry",
    "Kernel Object",
    "SAM",
    "Application Generated",
    "Handle Manipulation",
    "File Share",
    "Detailed File Share",
    "Filtering Platform Packet Drop",
    "Filtering Platform Connection",
    "Other Object Access Events",
    "Removable Storage",
    "Central Policy Staging",
    "Authentication Policy Change",
    "Authorization Policy Change",
    "Filtering Platform Policy Change",
    "Other Policy Change Events",
    "Sensitive Privilege Use",
    "Non Sensitive Privilege Use",
    "Other Privilege Use Events",
    "Security State Change",
    "Security System Extension",
    "System Integrity",
    "IPsec Driver",
    "Other System Events"
)

foreach ($subcategory in $auditSubcategories) {
    Invoke-Safe -Label "Enabled audit policy: $subcategory" -Script {
        auditpol /set /subcategory:"$subcategory" /success:enable /failure:enable | Out-Null
    }
}

Invoke-Safe -Label "Enabled DNS client operational log" -Script {
    wevtutil sl Microsoft-Windows-DNS-Client/Operational /e:true
}

Invoke-Safe -Label "Enabled DriverFrameworks operational log" -Script {
    wevtutil sl Microsoft-Windows-DriverFrameworks-UserMode/Operational /e:true
}

Invoke-Safe -Label "Enabled Kernel-PnP configuration log" -Script {
    wevtutil sl Microsoft-Windows-Kernel-PnP/Configuration /e:true
}

Invoke-Safe -Label "Enabled Partition diagnostic log" -Script {
    wevtutil sl Microsoft-Windows-Partition/Diagnostic /e:true
}

Invoke-Safe -Label "Enabled Shell-Core operational log" -Script {
    wevtutil sl Microsoft-Windows-Shell-Core/Operational /e:true
}

Invoke-Safe -Label "Enabled PowerShell operational log" -Script {
    wevtutil sl Microsoft-Windows-PowerShell/Operational /e:true
}

Invoke-Safe -Label "Enabled classic Windows PowerShell log" -Script {
    wevtutil sl "Windows PowerShell" /e:true
}

Invoke-Safe -Label "Enabled PowerShell Script Block Logging" -Script {
    New-Item -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging" -Force | Out-Null
    Set-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging" -Name EnableScriptBlockLogging -Value 1 -Type DWord
}

Invoke-Safe -Label "Enabled PowerShell Module Logging" -Script {
    New-Item -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging" -Force | Out-Null
    Set-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging" -Name EnableModuleLogging -Value 1 -Type DWord
    New-Item -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging\ModuleNames" -Force | Out-Null
    New-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging\ModuleNames" -Name "*" -Value "*" -PropertyType String -Force | Out-Null
}

Invoke-Safe -Label "Enabled Process Creation command-line auditing" -Script {
    New-Item -Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit" -Force | Out-Null
    Set-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit" -Name ProcessCreationIncludeCmdLine_Enabled -Value 1 -Type DWord
}

Invoke-Safe -Label "Increased Security event log size" -Script {
    wevtutil sl Security /ms:134217728
}

Invoke-Safe -Label "Increased Sysmon event log size" -Script {
    wevtutil sl Microsoft-Windows-Sysmon/Operational /ms:134217728
}

Invoke-Safe -Label "Enabled file auditing on user folders" -Script {
    $targets = @(
        "$env:USERPROFILE\Desktop",
        "$env:USERPROFILE\Documents",
        "$env:USERPROFILE\Downloads",
        "$env:USERPROFILE\Pictures"
    )
    foreach ($target in $targets) {
        if (-not (Test-Path -LiteralPath $target)) {
            continue
        }
        $acl = Get-Acl -LiteralPath $target
        $inherit = [System.Security.AccessControl.InheritanceFlags]"ContainerInherit, ObjectInherit"
        $propagation = [System.Security.AccessControl.PropagationFlags]::None
        $rights = [System.Security.AccessControl.FileSystemRights]"CreateFiles, CreateDirectories, WriteData, AppendData, Delete, DeleteSubdirectoriesAndFiles, ReadData, ReadAttributes, WriteAttributes"
        $auditFlags = [System.Security.AccessControl.AuditFlags]"Success, Failure"
        $rule = New-Object System.Security.AccessControl.FileSystemAuditRule("Everyone", $rights, $inherit, $propagation, $auditFlags)
        $exists = $false
        foreach ($existing in $acl.Audit) {
            if ($existing.IdentityReference -eq "Everyone" -and $existing.FileSystemRights.ToString().Contains("Delete")) {
                $exists = $true
                break
            }
        }
        if (-not $exists) {
            $acl.AddAuditRule($rule)
            Set-Acl -LiteralPath $target -AclObject $acl
        }
    }
}

Write-Host "[Audit] Endpoint audit prerequisites applied." -ForegroundColor Cyan
