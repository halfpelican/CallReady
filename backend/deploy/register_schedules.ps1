<#
.SYNOPSIS
Registers the hosted stack's four scheduled tasks in Windows Task Scheduler (CallReady S3-4a, CR-07).

.DESCRIPTION
C-21's S3-4a item 6: the commands the server needs on a schedule are set up for the Compose
instance, and nothing in the stack runs them. This script registers four tasks for the current
Windows user. Each runs deploy\ops.py with this checkout's .venv interpreter, isolated (-I), and
ops.py runs the command in the running server container (docker compose exec) or, for the backup,
makes one backup set:

  <prefix> backup                      daily at -BackupAt (03:30)   ops.py backup
  <prefix> meeting summary retry       every hour                    ops.py run retry_meeting_summaries
  <prefix> knowledge-gap aggregation   daily at -AggregateAt (02:00) ops.py run aggregate_knowledge_gaps
  <prefix> session clearing            daily at -ClearSessionsAt (04:00) ops.py run clearsessions

The backup is scheduled away from the others: it pauses the server for the copy, and a command sent
to a paused container fails (C-22, A3); ops.py run skips its command while a backup holds the pause,
and the next run tries again. The retry is hourly (D-125), the aggregation daily (D-107), and the
clearing of expired sessions daily (C-02). Each task appends to its own log in -LogDirectory,
through ops.py's --log-dir.

Registering is Benjamin's own step (docs/deployment.md, "Scheduled commands"). Running the script
again replaces the four tasks, which is how a time is changed.

No password is asked for or stored, so a task runs while this user is logged on (C-22, B5: an
interactive token). A console program run that way would open a window each time; the tasks run
pythonw.exe, Python's interpreter without a console, and ops.py starts Docker with no window
(Python's documentation; not shown in a registered task). Docker Desktop must be running: a task
that finds it stopped fails, and its log says so.

The settings below ask Task Scheduler to start a missed run when the machine is next on, to start
on battery and keep going when unplugged (D-107's note of 15 November 2026), and never to start a
second run of a task while one is going. That Task Scheduler then does so is Microsoft's account of
those settings, not shown here. The hourly task's trigger leaves out -RepetitionDuration; that this
means "repeat indefinitely" is not established, so the runbook has its repetition read back after
registering (docs/deployment.md, section 17).

.PARAMETER BackupDestination
The folder backup sets go to. Default %LOCALAPPDATA%\CallReady\backups\callready-hosted
(Benjamin's ruling 4 of 7 December 2026, C-22). Refused inside this checkout or under a OneDrive
folder; ops.py refuses both too.

.PARAMETER LogDirectory
The folder the four logs are appended to. Default %LOCALAPPDATA%\CallReady\logs.

.PARAMETER Keep
How many complete backup sets to keep. Default 14 (Benjamin's ruling 4 of 7 December 2026, C-22).

.PARAMETER TaskPrefix
The start of each task's name. Default "CallReady hosted".

.EXAMPLE
.\backend\deploy\register_schedules.ps1
#>
[CmdletBinding()]
param(
    [string]$BackupDestination = (Join-Path $env:LOCALAPPDATA "CallReady\backups\callready-hosted"),
    [string]$LogDirectory = (Join-Path $env:LOCALAPPDATA "CallReady\logs"),
    [ValidateRange(1, 999)]
    [int]$Keep = 14,
    [string]$BackupAt = "03:30",
    [string]$AggregateAt = "02:00",
    [string]$ClearSessionsAt = "04:00",
    [string]$TaskPrefix = "CallReady hosted"
)

$ErrorActionPreference = "Stop"

$deploy = $PSScriptRoot
$backend = Split-Path -Parent $deploy
$repository = Split-Path -Parent $backend
$python = Join-Path $backend ".venv\Scripts\pythonw.exe"
$ops = Join-Path $deploy "ops.py"
foreach ($required in @($python, $ops, (Join-Path $deploy ".env"))) {
    if (-not (Test-Path $required)) {
        throw "Not found: $required. Run this from the checkout that serves the stack, once its .venv and deploy\.env exist."
    }
}

# A folder as a full path with no trailing backslash: a backslash before the closing quote of an
# argument would escape the quote.
function Get-FolderPath([string]$Path, [string]$What) {
    $full = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    if ($full.Length -le 2) { throw "The $What $Path is a drive's root. Name a folder." }
    return $full
}

function Test-Under([string]$Path, [string]$Root) {
    if (-not $Root) { return $false }
    $parent = [System.IO.Path]::GetFullPath($Root).TrimEnd('\')
    return $Path.Equals($parent, [System.StringComparison]::OrdinalIgnoreCase) -or
        $Path.StartsWith($parent + '\', [System.StringComparison]::OrdinalIgnoreCase)
}

$fullDestination = Get-FolderPath $BackupDestination "backup destination"
$LogDirectory = Get-FolderPath $LogDirectory "log directory"
if (Test-Under $fullDestination $repository) {
    throw "The backup destination $fullDestination is inside the checkout $repository. A backup is never kept there."
}
foreach ($oneDrive in @($env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial)) {
    if (Test-Under $fullDestination $oneDrive) {
        throw "The backup destination $fullDestination is under OneDrive. A backup stays unencrypted on this machine only."
    }
}
New-Item -ItemType Directory -Force -Path $LogDirectory | Out-Null

$tasks = @(
    @{ Name = "$TaskPrefix backup"; Trigger = "Daily"; At = $BackupAt; LimitMinutes = 120
       Arguments = @("backup", "--destination", $fullDestination, "--keep", "$Keep", "--log-dir", $LogDirectory)
       Description = "CR-07: one backup set of the database, the uploaded files and the logs (S3-4a)." },
    @{ Name = "$TaskPrefix meeting summary retry"; Trigger = "Hourly"; At = ""; LimitMinutes = 50
       Arguments = @("run", "retry_meeting_summaries", "--log-dir", $LogDirectory)
       Description = "FR-16: retry queued meeting summaries in the hosted stack (NFR-20, D-125)." },
    @{ Name = "$TaskPrefix knowledge-gap aggregation"; Trigger = "Daily"; At = $AggregateAt; LimitMinutes = 120
       Arguments = @("run", "aggregate_knowledge_gaps", "--log-dir", $LogDirectory)
       Description = "FR-19: one knowledge-gap aggregation cycle a day in the hosted stack (D-107)." },
    @{ Name = "$TaskPrefix session clearing"; Trigger = "Daily"; At = $ClearSessionsAt; LimitMinutes = 30
       Arguments = @("run", "clearsessions", "--log-dir", $LogDirectory)
       Description = "C-02: clear expired sessions in the hosted stack, daily." }
)

foreach ($task in $tasks) {
    # -I first: isolated mode, so no PYTHON* variable and no folder of the user's is put on the path.
    # Each argument in double quotes, so a path with a space stays one argument.
    $quoted = @($ops) + $task.Arguments | ForEach-Object { '"' + ($_ -replace '"', '\"') + '"' }
    $action = New-ScheduledTaskAction -Execute $python -Argument ("-I " + ($quoted -join " ")) -WorkingDirectory $deploy
    if ($task.Trigger -eq "Hourly") {
        # -RepetitionDuration is left out; whether that repeats without end is not established
        # (the runbook reads the repetition back after registering).
        $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 60)
    } else {
        $trigger = New-ScheduledTaskTrigger -Daily -At $task.At
    }
    # Asked of Task Scheduler: start a missed run when the machine is next on, start on battery and
    # keep going when unplugged, and never start a second run while one is going.
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes $task.LimitMinutes) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $task.Name -Action $action -Trigger $trigger -Settings $settings `
        -Description $task.Description -Force | Out-Null
    Write-Output "Registered '$($task.Name)'."
}

Write-Output "Logs: $LogDirectory. Backups: $fullDestination, the $Keep newest kept."
Write-Output "Read the hourly task's repetition back: (Get-ScheduledTask -TaskName '$TaskPrefix meeting summary retry').Triggers.Repetition"
Write-Output "Run one now:   Start-ScheduledTask -TaskName '<name>'"
Write-Output "Remove one:    Unregister-ScheduledTask -TaskName '<name>' -Confirm:`$false"
