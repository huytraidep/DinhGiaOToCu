[CmdletBinding()]
param([string]$PythonPath)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $PythonPath) { $PythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe' }
$PythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
& $PythonPath -c 'import pandas, sklearn, bs4'
if ($LASTEXITCODE -ne 0) { throw 'Install requirements.txt in the selected Python environment first.' }
if ((Get-TimeZone).Id -ne 'SE Asia Standard Time') {
    throw 'Set the Windows timezone to (UTC+07:00) Bangkok, Hanoi, Jakarta before installing the 07:00 schedule.'
}
$taskScript = Join-Path $projectRoot 'scripts\update_data.py'
$updateRoot = Join-Path $projectRoot 'data\updates'
$sha = [System.Security.Cryptography.SHA256]::Create()
try { $pathHash = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($projectRoot))).Replace('-', '').Substring(0, 8) }
finally { $sha.Dispose() }
$taskName = "CarPrice-DailyUpdate-0700-$pathHash"
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing -and $existing.Description -ne "Car price updates for $projectRoot") {
    throw 'A different task already uses this name. No task was changed.'
}
$action = New-ScheduledTaskAction -Execute $PythonPath -Argument ('-X utf8 "{0}" --if-due' -f $taskScript) -WorkingDirectory $projectRoot
$triggers = @(
    # 07:00 la gio chinh. Cac gio sau chi tai du lieu neu chua thanh cong sau 07:00.
    foreach ($updateHour in 7..23) {
        New-ScheduledTaskTrigger -Daily -At ('{0:00}:00' -f $updateHour)
    }
    New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name)
)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 10) -ExecutionTimeLimit (New-TimeSpan -Hours 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description "Car price updates for $projectRoot" -Force | Out-Null
$registered = Get-ScheduledTask -TaskName $taskName
$info = Get-ScheduledTaskInfo -TaskName $taskName
New-Item -ItemType Directory -Path $updateRoot -Force | Out-Null
@{ task_name = $taskName; time = '07:00'; retry_hours = @(8..23); timezone = 'Asia/Ho_Chi_Minh'; requires_login = $true; installed_at = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $updateRoot 'schedule.json') -Encoding UTF8
Write-Output "Registered: $($registered.TaskName)"
Write-Output "Next run (Windows local time): $($info.NextRunTime)"
Write-Output 'Checks every hour from 07:00 to 23:00; downloads only until the first successful update after 07:00.'
Write-Output 'Keep the computer on, connected to the internet and signed in. Missed runs will be retried after sign-in.'
