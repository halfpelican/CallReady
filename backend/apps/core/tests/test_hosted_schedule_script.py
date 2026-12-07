"""``backend/deploy/register_schedules.ps1`` registers the hosted stack's four tasks (CallReady S3-4a).

C-21's S3-4a item 6: ``retry_meeting_summaries`` hourly, ``aggregate_knowledge_gaps`` daily and the
clearing of expired sessions daily, for the Compose instance; and the backup, daily (Benjamin's
ruling 4 of 7 December 2026, C-22). Registering is Benjamin's own step.

**The suite never runs the script** (D-107's note: a first test of the older schedule scripts ran
one with ``Register-ScheduledTask`` replaced, and the real command registered a task). As
``apps/core/tests/test_schedule_scripts.py`` does, PowerShell's own parser finds two statements and
only those are evaluated: the assignment to ``$settings``, after refusing any command in it but
``New-ScheduledTaskSettingsSet`` and ``New-TimeSpan``; the assignment to ``$tasks``, after refusing
any command in it at all, with stand-in values for the script's parameters; and the script's two
functions, after refusing any command in them, called with stand-in paths. None of them registers,
changes or starts a task. The text tests check the rest.

The PowerShell tests run only where Windows PowerShell is found; CI's Linux runner skips them and
runs the text tests.
"""

import json
import re
import shutil
import subprocess
import sys
import importlib.util
from pathlib import Path

import pytest
from django.conf import settings

DEPLOY = Path(settings.BASE_DIR) / "deploy"
SCRIPT = DEPLOY / "register_schedules.ps1"
POWERSHELL = shutil.which("powershell.exe") if sys.platform == "win32" else None
needs_powershell = pytest.mark.skipif(POWERSHELL is None, reason="needs Windows PowerShell")

READER = r"""
param([string]$Script)
$ErrorActionPreference = 'Stop'
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Script, [ref]$null, [ref]$errors)
if ($errors.Count -gt 0) { throw "The script does not parse: $($errors[0].Message)" }
function Assignments([string]$name) {
    @($ast.FindAll({
        param($node)
        $node -is [System.Management.Automation.Language.AssignmentStatementAst] -and
        $node.Left -is [System.Management.Automation.Language.VariableExpressionAst] -and
        $node.Left.VariablePath.UserPath -eq $name
    }, $true))
}
function Commands($node) {
    @($node.FindAll({ param($n) $n -is [System.Management.Automation.Language.CommandAst] }, $true))
}
$settingsAssignments = Assignments 'settings'
if ($settingsAssignments.Count -ne 1) { throw "Expected one assignment to `$settings, found $($settingsAssignments.Count)." }
foreach ($call in Commands $settingsAssignments[0]) {
    if ($call.GetCommandName() -notin @('New-ScheduledTaskSettingsSet', 'New-TimeSpan')) {
        throw "Not evaluated: it calls $($call.Extent.Text)"
    }
}
$taskAssignments = Assignments 'tasks'
if ($taskAssignments.Count -ne 1) { throw "Expected one assignment to `$tasks." }
if ((Commands $taskAssignments[0]).Count -ne 0) { throw 'Not evaluated: $tasks calls a command.' }
$registrations = @($ast.FindAll({
    param($node)
    $node -is [System.Management.Automation.Language.CommandAst] -and
    $node.GetCommandName() -eq 'Register-ScheduledTask'
}, $true))
if ($registrations.Count -ne 1) { throw "Expected one Register-ScheduledTask, found $($registrations.Count)." }
if ($registrations[0].Extent.Text -notmatch '-Settings\s+\$settings\b') { throw 'Register-ScheduledTask is not passed $settings.' }
$called = @(Commands $ast | ForEach-Object { $_.GetCommandName() } | Where-Object { $_ } | Sort-Object -Unique)

$functions = @()
foreach ($definition in $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true)) {
    if ((Commands $definition).Count -ne 0) { throw "Not evaluated: function $($definition.Name) calls a command." }
    Invoke-Expression $definition.Extent.Text
    $functions += $definition.Name
}
function Try-FolderPath([string]$Path) { try { Get-FolderPath $Path 'folder' } catch { 'refused' } }
$folders = [pscustomobject]@{
    trailing = Try-FolderPath 'C:\stand-in\logs\'
    plain = Try-FolderPath 'C:\stand-in\logs'
    root = Try-FolderPath 'C:\'
}
$under = [pscustomobject]@{
    inside = Test-Under 'C:\Users\u\OneDrive\CallReady' 'C:\Users\u\OneDrive'
    same = Test-Under 'C:\Users\u\OneDrive' 'C:\Users\u\OneDrive\'
    sibling = Test-Under 'C:\Users\u\OneDriveX\b' 'C:\Users\u\OneDrive'
    unset = Test-Under 'C:\Users\u\b' ''
}

$TaskPrefix = 'P'; $BackupAt = '03:30'; $AggregateAt = '02:00'; $ClearSessionsAt = '04:00'; $Keep = 14
$fullDestination = 'C:\stand-in\backups'; $LogDirectory = 'C:\stand-in\logs'
Invoke-Expression $taskAssignments[0].Extent.Text
$task = @{ LimitMinutes = 50 }
Invoke-Expression $settingsAssignments[0].Extent.Text
[pscustomobject]@{
    settings = [pscustomobject]@{
        DisallowStartIfOnBatteries = $settings.DisallowStartIfOnBatteries
        StopIfGoingOnBatteries = $settings.StopIfGoingOnBatteries
        StartWhenAvailable = $settings.StartWhenAvailable
        MultipleInstances = "$($settings.MultipleInstances)"
    }
    tasks = @($tasks | ForEach-Object { [pscustomobject]@{ Name = $_.Name; Trigger = $_.Trigger; At = $_.At; Arguments = @($_.Arguments) } })
    called = $called
    functions = @($functions | Sort-Object)
    folders = $folders
    under = $under
} | ConvertTo-Json -Depth 5 -Compress
"""


def script_text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def evaluated(tmp_path_factory):
    reader = tmp_path_factory.mktemp("reader") / "reader.ps1"
    reader.write_text(READER, encoding="utf-8")
    result = subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(reader), str(SCRIPT)],
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def load_ops():
    spec = importlib.util.spec_from_file_location("callready_deploy_ops_for_schedules", DEPLOY / "ops.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@needs_powershell
def test_each_task_runs_on_battery_catches_up_and_never_overlaps(evaluated):
    assert evaluated["settings"] == {
        "DisallowStartIfOnBatteries": False,
        "StopIfGoingOnBatteries": False,
        "StartWhenAvailable": True,
        "MultipleInstances": "IgnoreNew",
    }


@needs_powershell
def test_the_four_tasks_and_their_times(evaluated):
    tasks = {task["Name"]: task for task in evaluated["tasks"]}

    assert set(tasks) == {"P backup", "P meeting summary retry", "P knowledge-gap aggregation", "P session clearing"}
    assert (tasks["P backup"]["Trigger"], tasks["P backup"]["At"]) == ("Daily", "03:30")
    assert tasks["P meeting summary retry"]["Trigger"] == "Hourly"
    assert (tasks["P knowledge-gap aggregation"]["Trigger"], tasks["P knowledge-gap aggregation"]["At"]) == ("Daily", "02:00")
    assert (tasks["P session clearing"]["Trigger"], tasks["P session clearing"]["At"]) == ("Daily", "04:00")


@needs_powershell
def test_every_task_runs_an_ops_py_command_that_ops_py_accepts(evaluated):
    ops = load_ops()
    commands = []
    for task in evaluated["tasks"]:
        arguments = ops.parser().parse_args(task["Arguments"])
        commands.append((arguments.command, getattr(arguments, "name", None)))
        assert arguments.log_dir == Path("C:\\stand-in\\logs")
    assert sorted(commands, key=str) == sorted([
        ("backup", None), ("run", "retry_meeting_summaries"), ("run", "aggregate_knowledge_gaps"),
        ("run", "clearsessions"),
    ], key=str)
    backup = next(task for task in evaluated["tasks"] if task["Arguments"][0] == "backup")
    assert backup["Arguments"][1:5] == ["--destination", "C:\\stand-in\\backups", "--keep", "14"]


@needs_powershell
def test_the_script_registers_and_starts_nothing_else(evaluated):
    """The only task cmdlets the script calls: building, and one registration per task. Starting or
    removing a task is printed for Benjamin, never run."""
    task_cmdlets = {name for name in evaluated["called"] if "ScheduledTask" in name}
    assert task_cmdlets == {"New-ScheduledTaskAction", "New-ScheduledTaskTrigger", "New-ScheduledTaskSettingsSet",
                            "Register-ScheduledTask"}


def test_the_script_takes_no_password():
    text = script_text().lower()
    for credential in ("-password", "get-credential", "securestring", "-user ", "-userid"):
        assert credential not in text, credential


def test_the_script_runs_ops_py_isolated_with_the_venvs_windowless_interpreter():
    """pythonw.exe has no console, so a task with an interactive token opens no window each run
    (Python's documentation; not shown in a registered task), and -I keeps PYTHON* variables and the
    user's folders off the path (the security review's C-11)."""
    text = script_text()

    assert '".venv\\Scripts\\pythonw.exe"' in text
    assert 'Join-Path $deploy "ops.py"' in text
    assert '-Argument ("-I " + ($quoted -join " "))' in text
    assert re.search(r'CallReady\\backups\\callready-hosted', text)


def test_the_destination_is_refused_inside_the_checkout_and_under_each_onedrive_folder():
    """ops.py refuses both too; the script refuses before it registers anything (C-7)."""
    text = script_text()

    assert "Test-Under $fullDestination $repository" in text
    assert "@($env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial)" in text
    assert "Test-Under $fullDestination $oneDrive" in text


@needs_powershell
def test_a_folder_loses_its_trailing_backslash_and_a_drive_root_is_refused(evaluated):
    """A backslash before an argument's closing quote would escape the quote (the security review's
    C-11)."""
    assert evaluated["functions"] == ["Get-FolderPath", "Test-Under"]
    assert evaluated["folders"] == {"trailing": "C:\\stand-in\\logs", "plain": "C:\\stand-in\\logs",
                                    "root": "refused"}


@needs_powershell
def test_under_compares_whole_folder_names_and_ignores_an_unset_root(evaluated):
    assert evaluated["under"] == {"inside": True, "same": True, "sibling": False, "unset": False}


def test_the_default_keep_is_fourteen_and_matches_ops_py():
    ops = load_ops()
    assert re.search(r"\[int\]\$Keep = 14\b", script_text())
    assert ops.DEFAULT_KEEP == 14
