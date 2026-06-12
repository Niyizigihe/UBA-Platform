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

Write-Host "Enabling UBA File and USB Activity Logging Prerequisites..." -ForegroundColor Cyan

# 1. Enable Native Audit Policies
$auditSubcategories = @(
    "File System",
    "Removable Storage",
    "File Share",
    "Detailed File Share",
    "Plug and Play Events"
)

foreach ($subcategory in $auditSubcategories) {
    Invoke-Safe -Label "Enabled audit policy: $subcategory" -Script {
        auditpol /set /subcategory:"$subcategory" /success:enable /failure:enable | Out-Null
    }
}

# 2. Enable Operational Channels
Invoke-Safe -Label "Enabled DriverFrameworks operational log (USB)" -Script {
    wevtutil sl Microsoft-Windows-DriverFrameworks-UserMode/Operational /e:true
}

# 3. Enable Command Line Auditing for Processes
Invoke-Safe -Label "Enabled Process Creation command-line auditing" -Script {
    New-Item -Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit" -Force | Out-Null
    Set-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit" -Name ProcessCreationIncludeCmdLine_Enabled -Value 1 -Type DWord
}

# 4. Set SACL Rules on common directories
Invoke-Safe -Label "Enabled file auditing on user folders" -Script {
    $targets = @(
        "$env:USERPROFILE\Desktop",
        "$env:USERPROFILE\Documents",
        "$env:USERPROFILE\Downloads",
        "$env:USERPROFILE\Pictures"
    )
    
    # We also want to monitor root of external drives but we only apply it to user folders 
    # to avoid overwhelming the system with Windows temp file modifications
    
    foreach ($target in $targets) {
        if (-not (Test-Path -LiteralPath $target)) {
            continue
        }
        $acl = Get-Acl -LiteralPath $target
        $inherit = [System.Security.AccessControl.InheritanceFlags]"ContainerInherit, ObjectInherit"
        $propagation = [System.Security.AccessControl.PropagationFlags]::None
        
        # We need to capture File creation, deletion and modification
        $rights = [System.Security.AccessControl.FileSystemRights]"CreateFiles, CreateDirectories, WriteData, AppendData, Delete, DeleteSubdirectoriesAndFiles"
        $auditFlags = [System.Security.AccessControl.AuditFlags]"Success, Failure"
        
        $rule = New-Object System.Security.AccessControl.FileSystemAuditRule("Everyone", $rights, $inherit, $propagation, $auditFlags)
        
        # Check if already applied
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

# 5. Restart Winlogbeat
Write-Host "Restarting Winlogbeat if installed"
$service = Get-Service -Name "winlogbeat" -ErrorAction SilentlyContinue
if ($service) {
    Restart-Service -Name "winlogbeat" -Force
    Write-Host "Winlogbeat restarted."
} else {
    Write-Host "Winlogbeat service not found. Install/start Winlogbeat after updating winlogbeat.yml."
}

Write-Host "UBA file and USB logging configuration complete." -ForegroundColor Cyan
