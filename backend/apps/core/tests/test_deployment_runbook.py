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
from pathlib import Path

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
                 "## 12. The two accounts (C-19, items 13 to 15) (B)",
                 "**(B) Register them, and read the hourly task's repetition back:**",
                 "**(B) On this machine, the old `deploy\\.env` is deleted first.**",
                 "**(B) The server:** add `localhost:8443`", "**An update:** a backup (section 18); **(B)** the pull;",
                 "**(B) A Firefox profile for CallReady alone.**",
                 "## 11. Browser checks (C-21's S3-4a item 7) (B)",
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
    assert "The fallback, and not before S4-2 can test it" in body


def test_the_first_way_used_is_wireless_debugging_with_adb_reverse_after_benjamins_test():
    """Benjamin's ruling 8 of 7 December 2026 (C-22): wireless debugging with adb reverse, once he has
    tried it on the phone; until then it rests on adb's source (E5). His phone's USB port is broken, so
    the ruling's sentence names no cable; the home Wi-Fi way is the fallback, built and shut."""
    body = text()
    section = body[body.index("## 15."): body.index("## 16.")]
    heading = re.search(r"\*\*The first way used: (.*?)\*\*", section, re.DOTALL)
    assert heading
    first = " ".join(heading.group(1).split())
    assert first == "wireless debugging with `adb reverse`, once Benjamin has tried it on his phone"
    assert "cable" not in first.lower() and "usb" not in first.lower()
    flat = " ".join(section.split())
    assert "this way rests on adb's source code (C-22, E5), not on documentation, and has not been tried on his phone" in flat
    assert "no firewall rule is made unless his test shows that `adb reverse` does not work" in flat
    assert "(Benjamin's ruling 8 of 7 December 2026, C-22)" in flat
    assert "**(B) Benjamin's test, before S4-2 relies on this way: seven checks,**" in section
    assert "five checks" not in body
    assert "**2. A cable, with `adb reverse`: not usable with Benjamin's phone.**" in section
    assert "**4. A phone on home Wi-Fi: the fallback.**" in section
    assert "while the reverse stands, the phone listens on port 8443 on every interface" in flat.lower()


def test_the_phone_test_has_checks_0_to_6_and_the_hygiene_after_each_session():
    """The security review of S3-4a, round 2 (W1)."""
    body = text()
    section = body[body.index("## 15."): body.index("## 16.")]
    flat = " ".join(section.split())
    numbers = re.findall(r"^(\d)\. ", section[section.index("seven checks"): section.index("**What follows.**")],
                         re.MULTILINE)
    assert numbers == ["0", "1", "2", "3", "4", "5", "6"]
    assert "that minimum is the security review's statement, not C-22's" in flat
    assert "The browser makes that GET only, and never signs in past the warning." in flat
    assert "`adb shell ip addr`" in flat and "`adb shell ss -ltn`" in flat and "`[address]:8443`" in flat
    assert ("Whether pairing and connecting work with `adb.exe`'s inbound rules turned off. On 7 December 2026 "
            "this machine already had two inbound Allow rules for `adb.exe` on the Public profile, TCP and UDP, "
            "any port, any address, made by Windows' first-listen prompt (`security-reviewer`, S3-4a), so "
            "Windows will not ask about it while they stand.") in flat
    assert "`phone-address:8443` refuses" in flat
    for step in ("`adb reverse --remove-all`", "`adb disconnect`", "Wireless debugging switched off",
                 "Do not tick \"Always allow on this network\"", "never start adb with `-a`"):
        assert step in flat, step
    assert ("If check 3 shows `tcp:localhost:8443` listening on the phone's loopback only, and check 1 passes "
            "through it, that form is the instruction") in flat
    assert "is used only with Benjamin's acceptance of that exposure" in flat


def test_the_phone_test_is_outside_the_tick_by_ruling_9():
    body = text()
    head = " ".join(body[: body.index("Contents:")].split())
    assert ("**Also his, and not part of that tick: the phone test of section 15.** The tick does not wait for "
            "it; he runs it before S4-2 relies on that way "
            "(Benjamin's ruling 9 of 7 December 2026, C-22). The first way used, which that test tries, is his "
            "ruling 8 of the same day (C-22).") in head
    assert "section 1's reading of Docker Desktop's disk-image location" in head


def test_the_wifi_rules_profile_waits_for_the_phone_test():
    body = text()
    section = " ".join(body[body.index("## 16."): body.index("## 17.")].split())
    assert ("Not decided: Benjamin rules only if his phone test shows that `adb reverse` does not work "
            "(C-22, ruling 8).") in section
    assert "on this machine Private would turn on 48 other inbound Allow rules" in section


NO_INBOUND_CLAIM = re.compile(r"(?i)nothing\s+is\s+opened|opens\s+nothing|opened\s+to\s+the\s+network")


def test_no_file_claims_that_adb_reverse_opens_nothing_to_the_network():
    """While a reverse stands, the phone listens on port 8443 on every interface (C-22, E5, source).
    What holds is that this machine needs no inbound rule for it."""
    files = [RUNBOOK, README, DEPLOY / ".env.example", DEPLOY / "compose.lan.yml", BACKEND / "README.md"]
    files += [path for path in (BACKEND / "apps" / "core" / "tests").glob("*.py") if path.name != Path(__file__).name]
    for path in files:
        assert not NO_INBOUND_CLAIM.search(path.read_text(encoding="utf-8")), path.name
    assert "This machine needs no inbound rule" in text()


def test_docker_desktops_broad_rules_are_turned_off_before_the_first_start_and_checked_after_updates():
    """Benjamin's word of 7 December 2026 (C-22): his own step, elevated, before the real run's first
    start; it saves the rules' state, disables inbound Allow rules only, reads them back, and gives
    the command that restores them."""
    body = text()
    section_3 = body[body.index("## 3."): body.index("## 4.")]
    assert "**(B, elevated) Docker Desktop's broad inbound rules off, before the first start**" in section_3
    assert "Export-Csv \"$env:LOCALAPPDATA\\CallReady\\docker-firewall-before.csv\"" in section_3
    assert "Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' } | Disable-NetFirewallRule" in section_3
    assert "Enable-NetFirewallRule -Name $_.Name" in section_3
    assert "S3-4d confirms the rules are off before real data is loaded" in section_3
    assert body.index("## 3.") < body.index("ops.py up db")
    section_16 = body[body.index("## 16."): body.index("## 17.")]
    # Section 16 names section 3's line in prose; it runs no Disable or Export of its own.
    assert "| Disable-NetFirewallRule" not in section_16 and "Export-Csv" not in section_16
    assert "not the\n   whole block, so that its file keeps the first state" in section_16
    assert "already off" in section_16
    section_21 = body[body.index("## 21."): body.index("## 22.")]
    assert "After every Docker Desktop update," in section_21


def test_the_header_lists_the_steps_still_benjamins():
    body = text()
    assert "**Benjamin's own steps, still to do**" in body
    for step in ("the real `deploy\\.env` and its two keys", "Docker Desktop's rules step", "the real run",
                 "the Firefox profile", "the browser checks", "the two accounts", "registering the tasks"):
        assert step in body[: body.index("Contents:")], step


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
        assert path in text() or path.replace("\\", "/") in text() or Path(path).name in text(), path
