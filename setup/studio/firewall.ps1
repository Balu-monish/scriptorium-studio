<#
Outbound firewall block for the writing apps (W9.2, QW9.1).

  Check (no admin needed):   powershell -ExecutionPolicy Bypass -File firewall.ps1 -Check
  Add or update the rules:   (admin PowerShell)  .\firewall.ps1 -Apply
  Remove the rules:          (admin PowerShell)  .\firewall.ps1 -Remove

-StudioDir is the folder with ScriptoriumStudio.exe (default: ..\..\dist\ScriptoriumStudio next to this script).
Rules are named "Scriptorium block: <program>". Re-run -Apply after installing LibreOffice, Krita or
Inkscape, after moving Studio, and after Windows or app updates (PLAN §10, monthly).
#>
param(
    [switch]$Apply,
    [switch]$Check,
    [switch]$Remove,
    [string]$StudioDir = (Join-Path $PSScriptRoot "..\..\dist\ScriptoriumStudio")
)

$ErrorActionPreference = "Stop"
$Prefix = "Scriptorium block: "

function Get-Programs {
    $studio = (Resolve-Path -LiteralPath $StudioDir -ErrorAction SilentlyContinue)
    $list = [ordered]@{}
    if ($studio) {
        $list["Scriptorium Studio"] = Join-Path $studio "ScriptoriumStudio.exe"
        $list["Studio web engine (Maps)"] = Join-Path $studio "_internal\PyQt6\Qt6\bin\QtWebEngineProcess.exe"
    } else {
        $list["Scriptorium Studio"] = $null
    }
    $pf = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }
    $candidates = [ordered]@{
        "LibreOffice"        = @("LibreOffice\program\soffice.exe", "LibreOffice\program\soffice.bin")
        "Krita"              = @("Krita (x64)\bin\krita.exe", "Krita\bin\krita.exe")
        "Inkscape"           = @("Inkscape\bin\inkscape.exe", "Inkscape\inkscape.exe")
    }
    foreach ($name in $candidates.Keys) {
        $found = @()
        foreach ($base in $pf) {
            foreach ($rel in $candidates[$name]) {
                $p = Join-Path $base $rel
                if (Test-Path -LiteralPath $p) { $found += $p }
            }
        }
        if ($found.Count -eq 0) { $list[$name] = $null }
        for ($i = 0; $i -lt $found.Count; $i++) {
            $key = if ($i -eq 0) { $name } else { "$name ($($i + 1))" }
            $list[$key] = $found[$i]
        }
    }
    return $list
}

function Get-Rules {
    Get-NetFirewallRule -DisplayName "$Prefix*" -ErrorAction SilentlyContinue
}

function Show-Check {
    $rules = @(Get-Rules)
    $blocked = @{}
    foreach ($r in $rules) {
        if ($r.Enabled -eq "True" -and $r.Direction -eq "Outbound" -and $r.Action -eq "Block") {
            $app = ($r | Get-NetFirewallApplicationFilter).Program
            $blocked[$app.ToLowerInvariant()] = $true
        }
    }
    $ok = $true
    foreach ($e in (Get-Programs).GetEnumerator()) {
        if (-not $e.Value) {
            Write-Host ("{0,-28} not installed" -f $e.Key)
        } elseif ($blocked.ContainsKey($e.Value.ToLowerInvariant())) {
            Write-Host ("{0,-28} BLOCKED   {1}" -f $e.Key, $e.Value)
        } else {
            Write-Host ("{0,-28} NOT BLOCKED   {1}" -f $e.Key, $e.Value)
            $ok = $false
        }
    }
    if ($ok) { Write-Host "QW9.1: every installed writing app is blocked." }
    else { Write-Host "QW9.1: FAIL. Run -Apply in an admin PowerShell." }
    return $ok
}

function Assert-Admin {
    $id = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not $id.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "Run this in an administrator PowerShell."
    }
}

if ($Remove) {
    Assert-Admin
    Get-Rules | Remove-NetFirewallRule
    Write-Host "Removed the Scriptorium rules."
} elseif ($Apply) {
    Assert-Admin
    foreach ($e in (Get-Programs).GetEnumerator()) {
        if (-not $e.Value) { continue }
        $name = $Prefix + $e.Key
        Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        New-NetFirewallRule -DisplayName $name -Direction Outbound -Action Block -Program $e.Value -Profile Any | Out-Null
        Write-Host ("Blocked {0}" -f $e.Value)
    }
    [void](Show-Check)
} else {
    if (-not (Show-Check)) { exit 1 }
}
