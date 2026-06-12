$ErrorActionPreference = "Stop"

$WinlogbeatConfig = "C:\Users\Niyizigihe 10\Desktop\winlog beat\winlogbeat-9.4.1-windows-x86_64\winlogbeat.yml"
$SysmonConfig = "C:\Users\Niyizigihe 10\Desktop\winlog beat\Sysmon\sysmonconfig-export.xml"

function Ensure-TextBlock {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Needle,
        [Parameter(Mandatory = $true)][string]$InsertBefore,
        [Parameter(Mandatory = $true)][string]$Block
    )
    if (-not (Test-Path -LiteralPath $Path)) {
        Write-Warning "[Config] Missing file: $Path"
        return
    }
    $content = Get-Content -LiteralPath $Path -Raw
    if ($content -match [regex]::Escape($Needle)) {
        return
    }
    if ($content -match [regex]::Escape($InsertBefore)) {
        $updated = $content -replace [regex]::Escape($InsertBefore), ($Block + "`r`n" + $InsertBefore)
        Set-Content -LiteralPath $Path -Value $updated -Encoding utf8
        Write-Host "[Config] Updated $Path with block: $Needle" -ForegroundColor Green
        return
    }
    Write-Warning "[Config] Could not find insertion marker in $Path for $Needle"
}

if (Test-Path -LiteralPath $WinlogbeatConfig) {
    Ensure-TextBlock -Path $WinlogbeatConfig -Needle "Microsoft-Windows-Kernel-PnP/Configuration" -InsertBefore "output.elasticsearch:" -Block @"
  - name: Microsoft-Windows-Kernel-PnP/Configuration

  - name: Microsoft-Windows-Partition/Diagnostic
"@
}

if (Test-Path -LiteralPath $SysmonConfig) {
    $sysmon = Get-Content -LiteralPath $SysmonConfig -Raw
    if ($sysmon -notmatch "<FileCreateTime onmatch=`"include`"") {
        $block = @"
	<RuleGroup name="UBA File Rename and Move Visibility" groupRelation="or">
		<FileCreateTime onmatch="include">
			<TargetFilename condition="begin with">C:\Users\</TargetFilename>
			<TargetFilename condition="begin with">E:\</TargetFilename>
			<TargetFilename condition="begin with">F:\</TargetFilename>
			<TargetFilename condition="begin with">G:\</TargetFilename>
			<TargetFilename condition="begin with">H:\</TargetFilename>
		</FileCreateTime>
	</RuleGroup>
"@
        $sysmon = $sysmon -replace "</EventFiltering>", ($block + "`r`n`r`n</EventFiltering>")
    }
    if ($sysmon -notmatch "<FileDelete onmatch=`"exclude`"") {
        $block = @"
	<RuleGroup name="UBA File Delete Visibility" groupRelation="or">
		<FileDelete onmatch="exclude">
			<TargetFilename condition="end with">.tmp</TargetFilename>
			<TargetFilename condition="end with">.temp</TargetFilename>
			<TargetFilename condition="end with">.etl</TargetFilename>
			<TargetFilename condition="contains">\AppData\Local\Temp\</TargetFilename>
			<TargetFilename condition="contains">\Windows\Prefetch\</TargetFilename>
		</FileDelete>
	</RuleGroup>
"@
        $sysmon = $sysmon -replace "</EventFiltering>", ($block + "`r`n`r`n</EventFiltering>")
    }
    Set-Content -LiteralPath $SysmonConfig -Value $sysmon -Encoding utf8
    Write-Host "[Config] Verified Sysmon file tracking rules in $SysmonConfig" -ForegroundColor Green
}
