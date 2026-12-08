"""The runbook, ``docs/deployment.md`` at the repository's root, read as text (CallReady S3-4a, CR-07).

The runbook is the ordered procedure for the hosted stack: secrets, checks, the two accounts, the
backup, the restore, the scheduled commands and the phone's ways to the server. These tests hold it
to what the stack's README and ``deploy/ops.py`` hold, and to the rulings of S3-4a: every Docker
command names this stack; no ``config`` but ``--quiet`` (C-22, A2); no command removes a volume;
the registration switch is never written as a line; Benjamin's own steps are marked; and every
address in it is an example. CI runs these when the runbook changes (``.github/workflows/backend.yml``).
"""

import importlib.util
import ipaddress
import re
import sys
from pathlib import Path, PureWindowsPath

from django.conf import settings

BACKEND = Path(settings.BASE_DIR)
RUNBOOK = BACKEND.parent / "docs" / "deployment.md"
README = BACKEND / "deploy" / "README.md"
DEPLOY = BACKEND / "deploy"

# Read-only Docker listings a runbook line may run without $dc.
LISTINGS = ("docker ps", "docker volume ls", "docker image ls", "docker network ls", "docker images")
# Addresses the runbook may name: loopback, the documentation range, the emulator's alias and the
# range it lies in, the stack's own edge network, and "every interface".
ALLOWED_NETWORKS = [ipaddress.ip_network(net) for net in ("127.0.0.0/8", "192.0.2.0/24", "172.16.84.0/24")]
ALLOWED_ADDRESSES = {ipaddress.ip_address(a) for a in ("10.0.2.2", "10.0.0.0", "0.0.0.0")}


def text() -> str:
    return RUNBOOK.read_text(encoding="utf-8")


def code_lines() -> list[str]:
    """The lines inside fenced code blocks, stripped."""
    lines, inside = [], False
    for line in text().splitlines():
        if line.strip().startswith("```"):
            inside = not inside
            continue
        if inside:
            lines.append(line.strip())
    assert not inside, "an unclosed code block"
    return lines


def load_ops():
    spec = importlib.util.spec_from_file_location("callready_deploy_ops_for_runbook", DEPLOY / "ops.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_runbook_defines_dc_exactly_as_the_readme_does():
    definition = next(line for line in README.read_text(encoding="utf-8").splitlines() if line.startswith("$dc = "))
    assert definition in code_lines()


def test_every_docker_command_goes_through_dc_except_read_only_listings():
    commands = [line for line in code_lines() if line.startswith("docker ")]
    assert commands
    for command in commands:
        assert command.startswith(("docker @dc ",) + LISTINGS), command


def test_every_start_goes_through_ops_py_up():
    """`ops.py up` runs the pre-start check and then `up -d` in one process, and starts nothing if
    the check refuses (the security review of S3-4a, item S-M1). A raw `up` through $dc, in a command
    or in prose, would skip the check."""
    assert not re.search(r"docker @dc\w* up\b", text())
    assert "$dcLan" not in text()
    for start in ("ops.py up db", "ops.py up --lan"):
        assert start in text(), start
    assert re.search(r"ops\.py up$", text(), re.MULTILINE)


def test_the_session_listing_prints_names_only():
    """A value could be CALLREADY_DB_PASSWORD's (the audit of S3-4a, item A-11)."""
    listings = [line for line in text().splitlines() if "Get-ChildItem Env:" in line]
    assert listings
    for line in listings:
        assert line.rstrip().endswith("| Select-Object -ExpandProperty Name"), line


def test_config_appears_only_with_quiet():
    """A bare `config` prints the database password, and --environment every line of deploy/.env
    (C-22, A2). The ports come from `ops.py ports`, which prints nothing else."""
    for line in code_lines():
        if re.search(r"docker @dc(Lan)? config\b", line):
            assert line == "docker @dc config --quiet", line
    assert "ops.py ports" in text()


def test_no_command_removes_a_volume_and_down_never_takes_v():
    """Section 21 runs `down`, which removes the containers and the networks and keeps every volume.
    What this pins: no `down -v` or `--volumes`, no `volume rm` or `prune`, no `rm` or `kill`
    through $dc, and the sentence that forbids `-v`."""
    for line in code_lines():
        assert not re.search(r"\bdown\s+(-v|--volumes)\b", line), line
        assert not re.search(r"\bvolume\s+(rm|prune)\b", line), line
        assert not re.search(r"docker @dc(Lan)? (rm|kill)\b", line), line
    assert "Never add\n`-v`" in text() or "Never add `-v`" in text().replace("\n", " ")


def test_the_registration_switch_is_never_written_as_a_line():
    assert "REGISTRATION_OPEN" not in text()


def test_benjamins_own_steps_are_marked():
    body = text()
    assert "**(B)** marks a step that is Benjamin's own" in body
    for step in ("**(B) Generate `deploy\\.env`.**", "**(B) The provider keys.**",
                 "## 11. The two accounts (C-19, items 13 to 15) (B)",
                 "**(B) Register them, and read the hourly task's repetition back:**",
                 "**(B) On this machine, the old `deploy\\.env` is deleted first.**",
                 "**(B) The server:** add `localhost:8443`", "**An update:** a backup (section 18); **(B)** the pull;",
                 "**(B) Firefox installed first.**", "**(B) A Firefox profile for CallReady alone.**",
                 "## 12. Browser checks (C-21's S3-4a item 7) (B)",
                 "## 16. Opening the port to the home network (C-21's S3-4a item 3) (B)",
                 "**(B, elevated) One inbound rule"):
        assert step in body, step


def test_every_address_is_an_example():
    for match in re.finditer(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])", text()):
        address = ipaddress.ip_address(match.group(1))
        assert address in ALLOWED_ADDRESSES or any(address in net for net in ALLOWED_NETWORKS), address
    for address in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text()):
        assert address.endswith(("@example.com", "@example.org")), address


def test_every_ops_py_subcommand_the_runbook_names_exists():
    choices = load_ops().parser()._subparsers._group_actions[0].choices
    named = set(re.findall(r"ops\.py (\w[\w-]*)", text()))
    assert named and named <= set(choices), named - set(choices)


def test_the_restore_checks_the_provider_and_model_first_and_signs_everyone_out():
    body = text()
    section = body[body.index("## 19. Restore"): body.index("## 20.")]
    assert "D-131" in section
    assert "the target's AI provider and embedding model are the backup's" in section
    assert "If the provider or model\n   differ" in section
    assert "--check-only" in section
    assert "every device token and every session" in section
    assert re.search(r"needs Benjamin's\s+word", section)


def test_the_rulings_of_7_december_2026_are_stated():
    body = text()
    assert "never in the Windows certificate store" in body
    assert "Encryption is required before any copy leaves" in body
    assert "%LOCALAPPDATA%\\CallReady\\backups\\callready-hosted" in body
    assert "The 14 newest complete sets are kept" in body
    assert "The fallback, not in use, and not before S4-2 can test it" in body


def section(number: int) -> str:
    body = text()
    return body[body.index(f"## {number}."): body.index(f"## {number + 1}.")]


def flat(value: str) -> str:
    return " ".join(value.split())


def test_the_way_in_use_is_adb_reverse_tcp_8443_by_ruling_11():
    """Benjamin's ruling 8 of 7 December 2026 named wireless debugging with adb reverse as the first
    way, once he had tried it; his test of 8 December 2026 passed, and ruling 11 of that day (C-22)
    accepts `tcp:8443`, which listens on every interface of the phone. His phone's USB port is broken,
    so the way names no cable; the home Wi-Fi way stays built and shut."""
    fifteen = section(15)
    heading = re.search(r"\*\*The way in use: (.*?)\*\*", fifteen, re.DOTALL)
    assert heading
    assert flat(heading.group(1)) == "wireless debugging with `adb reverse`, the phone's side `tcp:8443`"
    assert "cable" not in heading.group(1).lower() and "usb" not in heading.group(1).lower()
    text15 = flat(fifteen)
    assert ("(Benjamin's ruling 8 of 7 December 2026, C-22, and his ruling 11 of 8 December 2026, C-22)"
            in text15)
    assert ('"I accept adb reverse tcp:8443 tcp:8443, which listens on every interface of the phone, as my '
            "phone's way in. The reverse is removed and Wireless debugging switched off after each session. "
            "The home Wi-Fi way stays built and shut, and no firewall rule is made. localhost stays in both "
            '.env lines."') in text15
    assert "`localhost` stays in `CALLREADY_SITE_ADDRESS` and `ALLOWED_HOSTS` on his instance" in text15
    assert "**Benjamin's test, 8 December 2026: seven checks, with the phone's browser.**" in fifteen
    assert "five checks" not in text()
    assert "**2. A cable, with `adb reverse`: not usable with Benjamin's phone.**" in fifteen
    assert "**4. A phone on home Wi-Fi: the fallback, not in use.**" in fifteen
    assert "while the reverse stands, the phone listens on port 8443 on every interface" in text15.lower()
    assert ("so the instruction is `& $adb reverse tcp:8443 tcp:8443`, with the exposure of check 3 accepted "
            "by Benjamin") in text15


def test_the_phone_test_is_recorded_check_by_check_and_the_hygiene_after_each_session_stays():
    """Benjamin's results of 8 December 2026, each as his observation (his complete summary), and
    the security review's after-session steps (S3-4a, round 2, W1)."""
    fifteen = section(15)
    record = fifteen[fifteen.index("seven checks, with the phone's browser"): fifteen.index("**What follows: the outcome**")]
    assert re.findall(r"^(\d)\. ", record, re.MULTILINE) == ["0", "1", "2", "3", "4", "5", "6"]
    record = flat(record)
    for fact in (
        "Android 16 on the phone; platform-tools 37.0.1 on this machine.",
        "that minimum is the security review's statement, not C-22's",
        "**Pass.** Over wireless debugging, `& $adb reverse tcp:8443 tcp:8443` was accepted and listed",
        '"Client sent an HTTP request to an HTTPS server"',
        '"This site can\'t provide a secure connection"',
        "**Screen locked:** the connection and the reverse both survived.",
        '"After the reconnect, the dead entry stayed listed as offline for a short while. While it was '
        "listed, adb reverse and adb reverse --list failed with 'more than one device/emulator'. It then "
        "cleared by itself: adb disconnect on it answered 'no such device'. How long it stayed was not "
        'measured, and this was seen once."',
        "both were lost, and adb did not reconnect by itself.",
        "`ss -ltn` on the phone showed `*:8443`, and the port answered at the phone's Wi-Fi address",
        "the test from outside the home network was not run",
        "**Does not apply today:** the phone runs Android 16, not 17.",
        "Windows showed no prompt. In his words: \"I am leaving those two rules off.\"",
        "**Pass.** After `& $adb reverse --remove-all` and `& $adb disconnect`, port 8443 at the phone's "
        "address refused. The phone's paired-devices list shows only this machine.",
    ):
        assert fact in record, fact
    text15 = flat(fifteen)
    for step in ("& $adb reverse --remove-all", "& $adb disconnect", "& $adb kill-server",
                 "Wireless debugging switched off",
                 "the phone is on the home Wi-Fi only, and its mobile data is switched off, until the test "
                 "from outside the home network (check 3) has been run once",
                 "Do not tick \"Always allow on this network\"", "never start adb with `-a`"):
        assert step in text15, step
    # The after-session block itself ends by stopping adb's server (C-25, ruling 3): "kill-server"
    # appears elsewhere in section 15 too, so the block's own lines are pinned.
    after = fifteen[fifteen.index("**(B) After each session**"):]
    start = after.index("```powershell")
    block = after[start: after.index("```", start + 3)]
    assert [line.strip() for line in block.splitlines()[1:] if line.strip()] == [
        '$adb = "$env:LOCALAPPDATA\\Android\\Sdk\\platform-tools\\adb.exe"',
        "& $adb reverse --remove-all",
        "& $adb disconnect",
        "& $adb kill-server",
    ]
    # A Wi-Fi drop: wait for the offline entry, never "disconnect it" as the fix.
    assert ("If the reverse answers \"more than one device/emulator\", the old entry is still listed as offline. "
            "Wait, and run `& $adb devices` again until it is gone") in text15
    assert "disconnect <address>" not in fifteen
    # The connect port is not the pairing port, and it changes after a reconnect.
    assert "**The connect port is not the pairing port.**" in text15
    assert "that port changes after a reconnect" in text15
    assert "& $adb pair <address>:<pairing port>" in fifteen and "& $adb connect <address>:<connect port>" in fifteen


def test_the_loopback_form_is_recorded_as_refused_and_is_never_an_instruction():
    """`adb reverse tcp:localhost:8443 tcp:8443` was refused on platform-tools 37.0.1 (Benjamin's test,
    check 3), whatever C-22 E5's reading of the source suggested."""
    fifteen = section(15)
    assert "\"Invalid source port: 'localhost:8443'\"" in flat(fifteen)
    assert "**The loopback-only form was refused, and is not an instruction.**" in fifteen
    for line in code_lines():
        assert "tcp:localhost" not in line, line
    assert "that form is the instruction" not in text()
    assert "tcp:localhost" not in flat(text()).split("## 15.")[0]


ADB_COMMAND = re.compile(r"(?<![\w$.\\/-])adb(?:\.exe)? +(?:pair|connect|disconnect|devices|reverse|kill-server|shell|install|version)\b")


def test_section_15_never_relies_on_adb_being_on_path():
    """On 8 December 2026 adb was not on PATH on this machine (Benjamin's note); every block defines
    `$adb` on its first line, as section 2 defines `$dc`, and every command calls `& $adb`. Prose may
    name the feature `adb reverse`, and quote Benjamin's words; it never gives `adb ...` as a command."""
    fifteen = section(15)
    assert "`%LOCALAPPDATA%\\Android\\Sdk\\platform-tools\\adb.exe`" in fifteen
    blocks = re.findall(r"```powershell\n(.*?)```", fifteen, re.DOTALL)
    adb_blocks = [block for block in blocks if "adb" in block]
    assert len(adb_blocks) >= 5
    for block in adb_blocks:
        lines = [line.strip() for line in block.strip().splitlines()]
        assert lines[0] == '$adb = "$env:LOCALAPPDATA\\Android\\Sdk\\platform-tools\\adb.exe"', block
        for line in lines[1:]:
            assert line.startswith("& $adb "), line
    for span in re.findall(r"`([^`\n]+)`", fifteen):
        if span != "adb reverse" and ADB_COMMAND.match(span):
            raise AssertionError(f"a command that needs adb on PATH: {span}")


def test_the_phone_test_is_done_outside_the_tick_by_rulings_9_and_11():
    body = text()
    head = flat(body[: body.index("Contents:")])
    assert ("**The phone test of section 15: done, 8 December 2026, and not part of that tick.** The tick did "
            "not wait for it; he runs it before S4-2 relies on that way (Benjamin's ruling 9 of 7 December "
            "2026, C-22). It passed, with the phone's browser, and he accepted `adb reverse tcp:8443 tcp:8443` "
            "as his phone's way in (his ruling 11 of 8 December 2026, C-22).") in head
    assert "section 1's reading of Docker Desktop's disk-image location" in head


def test_the_wifi_rules_profile_is_not_needed_now():
    sixteen = flat(section(16))
    assert ("**The profile: not needed now.** His phone test passed and he accepted the `adb reverse` way "
            "(C-22, ruling 11), so no rule is made. If the Wi-Fi way is ever opened, the profile is his to "
            "rule then") in sixteen
    assert "**switch the home network to Private.**" in sixteen
    assert "**keep the network Public, and give this rule `-Profile Public`**" in sixteen
    assert "on this machine Private would turn on 48 other inbound Allow rules" in sixteen
    # The undo removes the LAN address only; localhost stays for adb reverse (ruling 11).
    assert "Remove the LAN address only: `localhost` stays in both lines" in sixteen


NO_INBOUND_CLAIM = re.compile(r"(?i)nothing\s+is\s+opened|opens\s+nothing|opened\s+to\s+the\s+network")


def test_no_file_claims_that_adb_reverse_opens_nothing_to_the_network():
    """While a reverse stands, the phone listens on port 8443 on every interface (C-22, E5, source).
    What holds is that this machine needs no inbound rule for it."""
    files = [RUNBOOK, README, DEPLOY / ".env.example", DEPLOY / "compose.lan.yml", BACKEND / "README.md"]
    files += [path for path in (BACKEND / "apps" / "core" / "tests").glob("*.py") if path.name != Path(__file__).name]
    for path in files:
        assert not NO_INBOUND_CLAIM.search(path.read_text(encoding="utf-8")), path.name
    assert "This machine needs no inbound rule" in flat(text())


def test_docker_desktops_broad_rules_are_turned_off_before_the_first_start_and_checked_after_updates():
    """Benjamin's word of 7 December 2026 (C-22): his own step, elevated, before the real run's first
    start; it saves the rules' state, disables inbound Allow rules only, reads them back, and gives
    the command that restores them. Sections 16 and 21 turn rules off again without exporting them,
    so the saved file keeps the first state."""
    body = text()
    section_3 = section(3)
    assert "**(B, elevated) Docker Desktop's broad inbound rules off, before the first start**" in section_3
    assert r'Export-Csv "$env:LOCALAPPDATA\CallReady\docker-firewall-before.csv"' in section_3
    assert "Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' } | Disable-NetFirewallRule" in section_3
    assert "Enable-NetFirewallRule -Name $_.Name" in section_3
    assert "S3-4d confirms the rules are off before real data is loaded" in section_3
    assert "shows `Enabled : False`" in flat(section_3)
    assert body.index("## 3.") < body.index("ops.py up db")
    for later in (section(16), section(21)):
        assert "| Disable-NetFirewallRule" in later and "Export-Csv" not in later
        assert "section 3's file keeps the first state" in flat(later)
    assert "already off" in section(16)
    assert "After every Docker Desktop update," in section(21)


def test_every_block_that_uses_backend_defines_it_on_its_first_line():
    """Benjamin's finding of 8 December 2026: "the block loses $backend when moved to an elevated
    window". An elevated window is a new session, so each block stands alone."""
    blocks = re.findall(r"```powershell\n(.*?)```", text(), re.DOTALL)
    using = [block for block in blocks if "$backend" in block]
    assert len(using) >= 5
    for block in using:
        first = block.strip().splitlines()[0].strip()
        assert first == r'$backend = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\com.docker.backend.exe"', block


def test_no_firewall_read_back_is_a_table_that_a_normal_window_cuts_off():
    """His other finding of that day: the read-back "table truncates on a normal-width window"."""
    for line in code_lines():
        if "Get-NetFirewallRule" in line and "Format-" in line:
            assert "Format-List DisplayName, Enabled, Direction, Action, Profile" in line, line
    assert "Format-Table Name, DisplayName" not in text()


def test_the_two_accounts_come_before_the_browser_checks():
    """Benjamin's finding of 8 December 2026: the browser checks signed in before any account existed."""
    body = text()
    assert body.index("## 11. The two accounts") < body.index("## 12. Browser checks")
    twelve = flat(section(12))
    assert "once the root is trusted there (section 9) and the two accounts exist (section 11)" in twelve
    assert "sign in with one of section 11's accounts" in twelve


def test_the_browser_checks_point_to_the_readme_for_the_development_servers_and_their_own_account():
    twelve = flat(section(12))
    readme_headings = re.findall(r"^## (.+)$", (BACKEND / "README.md").read_text(encoding="utf-8"), re.MULTILINE)
    for heading in ("Running the application", "First-run accounts"):
        assert heading in readme_headings, heading
        assert f'`backend/README.md` says under "{heading}"' in twelve, heading
    assert "**The development database is a separate database**" in twelve
    assert "this step needs an account of its own there, made with `manage.py createsuperuser`" in twelve


def test_firefox_is_installed_first_and_the_profiles_clicks_are_marked_not_established():
    nine = flat(section(9))
    assert "installing it, from Mozilla, is Benjamin's own step" in nine
    assert "**The result must be** a Firefox profile named `CallReady`, used for CallReady alone" in nine
    assert "**The clicks are not established:**" in nine


def test_the_sections_are_numbered_in_order_and_the_contents_line_agrees():
    body = text()
    headings = re.findall(r"^## (\d+)\. (.+)$", body, re.MULTILINE)
    assert [int(number) for number, _ in headings] == list(range(1, 23))
    contents = flat(body[body.index("Contents:"): body.index("## 1.")]).removeprefix("Contents: ")
    entries = [entry.split(" ", 1) for entry in contents.split(" · ")]
    assert [int(number) for number, _ in entries] == list(range(1, 23))
    for (number, title), (_, heading) in zip(entries, headings):
        assert heading.split(" (")[0].startswith(title.split(" ")[0]) or title.split(" ")[0] in heading, (
            number, title, heading)
    assert entries[10][1] == "The two accounts" and entries[11][1] == "Browser checks"


def test_the_header_records_benjamins_steps_as_done_and_what_is_still_open():
    head = flat(text()[: text().index("Contents:")])
    assert "**Benjamin's own steps: done, 8 December 2026.**" in head
    assert "still to do" not in head
    for step in ("Docker Desktop's rules step (section 3)", "the real run of sections 3 to 10",
                 r"the real `deploy\.env` and its two keys (section 4)", "the Firefox profile (section 9)",
                 "the two accounts (section 11)", "browser checks (section 12)", "registering the tasks (section 17)"):
        assert step in head, step
    assert "the hourly one having run once with result 0 and a repetition of one hour" in head
    assert "So S3-4a's backlog line is ticked in that second commit." in head
    assert ('"The first nightly backup has not run yet. It is due at 03:30, and Docker Desktop must be running '
            'and you logged on at that time."') in head
    assert ('"Your real data still waits. S3-4d, the security check of this local setup, comes before you '
            'load your resume, job ads or contacts."') in head


def test_every_ruling_of_7_december_2026_cites_c22_and_no_default_is_called_a_ruling():
    """C-06's S3-3 rulings share the date, so S3-4a's name their record (the audit's item A-7)."""
    body = text()
    rulings = re.findall(r"ruling \d of\s+7 December 2026(.{0,7})", body)
    assert rulings and all(tail.startswith(", C-22") for tail in rulings), rulings
    assert "Benjamin's default" not in body
    assert re.search(r"a default taken\s+under Benjamin's go-ahead for S3-4a on 7 December 2026, C-22", body)


def test_every_ops_py_flag_the_runbook_uses_exists():
    subcommands = load_ops().parser()._subparsers._group_actions[0].choices
    used = 0
    for match in re.finditer(r"ops\.py (\w[\w-]*)([^\n`]*)", text()):
        options = {option for action in subcommands[match.group(1)]._actions for option in action.option_strings}
        for flag in re.findall(r"(?<!\S)(--[\w-]+)", match.group(2)):
            used += 1
            assert flag in options, (match.group(1), flag)
    assert used


def schedule_defaults() -> dict:
    script = (DEPLOY / "register_schedules.ps1").read_text(encoding="utf-8")
    return dict(re.findall(r'\[string\]\$(\w+) = "([^"]*)"', script))


def test_section_17s_tasks_and_times_are_the_schedule_scripts_defaults():
    defaults = schedule_defaults()
    prefix = defaults["TaskPrefix"]
    body = text()
    section = body[body.index("## 17."): body.index("## 18.")]
    rows = {name: when.strip() for name, when in re.findall(r"^\| `([^`]+)` \| ([^|]+) \|", section, re.MULTILINE)}
    assert rows == {
        f"{prefix} knowledge-gap aggregation": f"daily, {defaults['AggregateAt']}",
        f"{prefix} backup": f"daily, {defaults['BackupAt']}",
        f"{prefix} session clearing": f"daily, {defaults['ClearSessionsAt']}",
        f"{prefix} meeting summary retry": "every hour",
    }


def test_the_files_the_runbook_names_exist():
    for path in ("backend\\deploy\\ops.py", "backend\\deploy\\register_schedules.ps1", "backend\\deploy\\compose.lan.yml"):
        assert path.replace("\\", "/").split("/", 1)[1] and (BACKEND.parent / Path(*path.split("\\"))).is_file()
        assert path in text() or path.replace("\\", "/") in text() or PureWindowsPath(path).name in text(), path
