# C-22: the local deployment runbook, backup and restore (S3-4a)

Date: 2026-12-07
Researched by: `docs-researcher` for S3-4a
Status: Research for S3-4a by `docs-researcher`, sections A to G. "Benjamin's rulings", "What S3-4a built" and "The proving run", at the end, were added by the orchestrator on 7 December 2026, and "Benjamin's own steps and his phone test" on 8 December 2026
Affects: CR-07; C-20, C-21; S3-4a, S3-4d, S4-2. The research (A to G) installed, started and changed nothing, ran no command on this machine and wrote no file but this note. The proving run, at the end, ran on a throwaway stack on this machine

## What was asked

S3-4a writes the runbook for the Compose stack on Benjamin's Windows 11 machine: the local run, the backup job with one proved restore, the scheduled commands, and how the phone reaches the local server. The runbook will state how Docker Compose, Docker Desktop, Windows Defender Firewall, Caddy, three browsers, Android, PostgreSQL with pgvector and Windows PowerShell behave. Each question below is answered from current official documentation, with its source, its date or version, and a quotation or close paraphrase. Where the documentation is silent, the answer says so.

The versions the repository pins: `caddy:2.11.9-alpine` and `pgvector/pgvector:0.8.7-pg16-trixie` (`backend/deploy/compose.yml`); `minSdk = 29`, `targetSdk = 37` (`android/app/build.gradle.kts`). C-21 recorded Docker 29.9.3 and Compose v5.7.0 on this machine on 5 December 2026.

## How this was read

- Every page was read on 7 December 2026. Where a page shows a date or version, it is given with the finding and in Sources.
- Quotations are short and exact. Where documentation was silent and source code of the pinned or current version was read, the finding is marked "(source)". Source code is the project's own behaviour, not its documentation.
- A few points rest on community posts or a search excerpt. Each is marked so, and none is treated as confirmed.
- Addresses in examples use the documentation range 192.0.2.x. That range is not a private range, so it is not itself a "local network" address in Android's sense (E4); a real home address would be.

## A. Docker Compose

**Which Compose.** Docker Desktop's release notes list 4.101.0, released 30 November 2026, as the latest, bundling Docker Engine v29.10.1 and Docker Compose v5.8.1. The Compose reference pages read below carry no version or date. The CLI is the `docker compose` plugin.

### A1. `ports` across several `-f` files

- **Appended, not replaced.** Docker's merge page: for `ports`, `expose`, `external_links`, `dns`, `dns_search` and `tmpfs`, "Compose concatenates both sets of values." By contrast, single-value options such as `image` and `command`: "the new value replaces the old value." (https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/, no date.)
- **The specification's rule.** `ports` is a "unique resource" whose key is `{ip, target, published, protocol}`: "Compose appends new entries that do not violate a uniqueness constraint", and entries sharing that key are merged. (Compose Specification, `13-merge.md`, main branch.)
- **So** an override file that adds `192.0.2.10:8443:8443` keeps the base file's `127.0.0.1:8443:8443`; the container publishes both. An override cannot narrow or remove a base file's port by listing a different one.
- **Replacing instead.** The specification documents two tags: "`!override` allows you to fully replace an attribute, bypassing the standard merge rules", and `!reset` sets an attribute to its type's default or null. Neither page read gives the Compose version that first supported them.
- **`up -d` again without the second file.** `docker compose up`: if a service's "configuration or image was changed after the container's creation, `docker compose up` picks up the changes by stopping and recreating the containers" (https://docs.docker.com/reference/cli/docker/compose/up/). That a removed port mapping counts as a configuration change, so the container is recreated with the base file's ports only, is inferred; the page does not name ports. `--no-recreate` ("If containers already exist, don't recreate them") would leave the running container, and its extra port, as it was.

### A2. What `docker compose config` prints

- **The options** (https://docs.docker.com/reference/cli/docker/compose/config/, no version):
  - `-q`, `--quiet`: "Only validate the configuration, don't print anything".
  - `--no-interpolate`: "Don't interpolate environment variables".
  - `--no-env-resolution`: "Don't resolve service env files".
  - `--environment`: "Print environment used for interpolation."
  - `--variables`: "Print model variables and default values."
  - `--format`: "Format the output. Values: [yaml | json]".
  - `--hash`: "Print the service config hash, one per line."
- **Values from `env_file`.** The page does not say in words that `env_file` contents are written into the printed `environment`. The flag `--no-env-resolution` implies that by default they are. Not stated; to be seen once.
- **Values from `compose.yml`'s own `environment` are interpolated by default**, as `--no-interpolate` exists to stop it. In this stack `compose.yml` interpolates the database password into the server's `DATABASE_URL` and the database's `POSTGRES_PASSWORD`, so by the flag descriptions a plain `config` prints that password, with or without `--no-env-resolution`.
- **`--environment` prints the interpolation environment.** The interpolation page ranks "Variables from your shell environment" above the project directory's `.env` (https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/). The project directory here is `backend\deploy`, whose `.env` is also the server's `env_file`, so by that rule `--environment` would print every line of `deploy\.env`, `SECRET_KEY` and the provider keys included. Inferred from the two pages; not run.
- **No documented flag prints resolved ports while leaving secrets out.** `--no-interpolate` leaves the bind-address variables unresolved too. `--format json` gives structured output that a script could filter to the proxy's `ports`; the page documents the format, not any filtering.
- **`config --quiet` as run.** C-21 ("Also run") recorded on Compose 5.7.0 that it checks only what `compose.yml` requires: it exits 1 naming an empty `CALLREADY_DB_PASSWORD` or `CALLREADY_SITE_ADDRESS`, and exits 0 with `SECRET_KEY` empty in `deploy/.env`.

### A3. `pause` and `unpause`

- **`docker compose pause`:** "Pauses running containers of a service. They can be unpaused with `docker compose unpause`." Nothing about `exec`, `run` or restarts (https://docs.docker.com/reference/cli/docker/compose/pause/).
- **What pausing is.** `docker container pause` "suspends all processes in the specified containers. On Linux, this uses the freezer cgroup", and "the process is unaware, and unable to capture, that it is being suspended" (https://docs.docker.com/reference/cli/docker/container/pause/).
- **`exec` into a paused container fails, documented.** "If the container is paused, then the `docker exec` command fails with an error", shown as `Error response from daemon: Container mycontainer is paused, unpause the container before exec`, exit status 1 (https://docs.docker.com/reference/cli/docker/container/exec/). `docker compose exec` is "the equivalent of `docker exec` targeting a Compose service" (https://docs.docker.com/reference/cli/docker/compose/exec/).
- **`run --rm` of the same service while it is paused: not documented.** `compose run` starts "new containers with configuration defined by that of the service" and, for services configured with links, first checks whether the linked service is running; `--no-deps` stops that. The page says nothing about a paused container of the same service or a paused dependency (https://docs.docker.com/reference/cli/docker/compose/run/).
- **A paused container after Docker Desktop or the daemon restarts: not documented.** The restart-policy page says of `unless-stopped`: "when the container is stopped (manually or otherwise), it isn't restarted even after Docker daemon restarts", and of a manually stopped container under `always`, it "is restarted only when Docker daemon restarts". It does not mention paused containers (https://docs.docker.com/engine/containers/start-containers-automatically/).

### A4. How an `env_file` line is read

The rules are on the container specification page, "Env_file format" (https://docs.docker.com/reference/compose-file/container-spec/, no date):

- "Lines beginning with `#` are processed as comments and ignored." "Blank lines are ignored."
- **Inline comments.** "Inline comments for unquoted values must be preceded with a space"; the example `VAR=VAL# not a comment` gives `VAL# not a comment`. "Inline comments for quoted values must follow the closing quote." C-21 saw exactly this on Compose 5.7.0 (`True # hosted` read as `True`, `True#hosted` kept whole).
- **Quotes.** "Single-quoted (`'`) values are used literally"; `VAR='$OTHER'` gives `$OTHER`. "Unquoted and double-quoted (`"`) values have Interpolation applied." Double quotes support "`\n`, `\r`, `\t`, and `\\`".
- **`$VAR` inside a value** is interpolated when the value is unquoted or double-quoted; the interpolation page says "Both braced (`${VAR}`) and unbraced (`$VAR`) expressions are supported". `format: raw` passes values without interpolation, so quotes and `$` stay as written. Which variables a reference inside an `env_file` value resolves against (the shell, the project `.env`, earlier lines of the same file) is not stated.
- **`VAR=`** "the variable value is an empty string."
- **`export NAME=value`: not documented** on any Docker page read. Compose's parser strips it (source: `compose-go/dotenv/parser.go`, `exportRegex = regexp.MustCompile(`^export\s+`)`).
- **A bare `NAME` with no `=`: the documentation contradicts itself.**
  - The container specification: "`=VAL` may be omitted, in such cases the variable is unset."
  - The precedence page's table (https://docs.docker.com/compose/how-tos/environment-variables/envvars-precedence/): rows 8 and 9 put a bare `VALUE` in `env_file`, explained as set "to replicate `VALUE` from the local environment". With `VALUE=1.4` in the shell the container gets 1.4; with none in the shell it gets the project `.env`'s 1.3.
  - Compose's parser looks the name up and sets it only if found (source: `value, ok := lookupFn(key)` ... `if ok { out[key] = value }`). The lookup function is supplied by the caller and was not traced.
  - So whether a bare name passes the shell's value through is not settled by the documentation. C-21's S3-4a item 12 runs it.
- **`env_file` against `environment`.** "When both `env_file` and `environment` are set for a service, values set by `environment` have precedence." `compose.yml` relies on this for `CALLREADY_HOSTED` and `DEBUG`.

### A5. A published port naming a host address the host does not have

- **Not documented.** Docker's port-publishing page shows publishing to a specific host address ("Map port `8080` on the Docker host IP `192.168.1.100`") and says nothing about an address the host lacks, whether the container then fails to start, or whether only that mapping fails (https://docs.docker.com/engine/network/port-publishing/). Docker Desktop's networking pages say nothing either.
- Community posts (not official) report a "cannot assign requested address" error when binding a specific address (forums.docker.com, "Bind: cannot assign requested address"). Not confirmed for Docker Desktop on Windows; to be tested once with an address the machine does not hold.

## B. Docker Desktop for Windows and Windows Defender Firewall

### B1. The inbound rules Docker Desktop creates

- **Not documented.** No Docker page read names, describes or dates firewall rules created by the installer, by the privileged service or by Docker Desktop at run time:
  - The networking page says only "Host firewalls can permit or deny inbound connections by filtering on `com.docker.backend`", "To restrict VM or container networking apply rules to `com.docker.backend.exe` (Windows)", and "Use Windows Defender Firewall or enterprise endpoint firewalls for control" (https://docs.docker.com/desktop/features/networking/).
  - The Windows permission page lists what `com.docker.service` does (the hosts file, the Hyper-V VM, the VHDX, health checks) and nothing about the firewall (https://docs.docker.com/desktop/setup/install/windows-permission-requirements/).
  - The install page names no firewall rule (https://docs.docker.com/desktop/setup/install/windows-install/).
  - The release notes from 4.80.0 to 4.101.0, and the parts of the older notes read, have no line about Windows firewall rules.
- **Microsoft's general statement:** "It's common for the app or the app installer itself to add this firewall rule"; and if a user answers No to the first-listen prompt, "block rules are created. Two rules are typically created, one each for TCP and UDP traffic" (https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules, updated 8 October 2026).
- **Community posts, not official,** describe two `com.docker.backend` entries in Windows Defender Firewall, one for Private and one for Public (forums.docker.com threads listed in Sources).
- **What is on record for this machine** is C-21's observation of 6 December 2026 (S3-4a item 3): two Docker Desktop inbound rules that allowed any port from any address on the Public profile. When such rules are created or re-created (install, update, first publish) is not established.

### B2. A port Docker Desktop publishes on 127.0.0.1, seen from other hosts

- **Docker's statements:** with the localhost address, "only the Docker host can access the published container port", and "In a `nat` mode network, publishing a port to an address on the loopback interface means remote hosts cannot access it." One documented exception, for Docker Engine: "In releases older than 28.0.0, hosts within the same L2 segment (for example, hosts connected to the same network switch) can reach ports published to localhost." (port-publishing page, above.) The engine shipped with Docker Desktop 4.101.0 is 29.10.1.
- **Docker Desktop:** "Docker Desktop's backend process listens on the specified host port", and the port can be limited to "`127.0.0.1` (`localhost`)". Docker Desktop 4.88.0 (24 August 2026) "added `[::1]` loopback listener alongside `127.0.0.1`" under its "'Localhost by default' or 'Localhost only' settings".
- **No documented condition** was found under which a 127.0.0.1 port published by Docker Desktop on Windows is reachable from another host.
- **Containers on the same machine are a separate path.** C-21 (S3-4d item 5) records that the server container reached a port the host publishes on loopback through `host.docker.internal`. Docker's how-to says that name "Resolves to the internal IP address of your host" and does not say whether loopback-only services are reachable through it (https://docs.docker.com/desktop/features/networking/networking-how-tos/).

### B3. `New-NetFirewallRule` and rule precedence

- **The parameters** (https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule, NetSecurity module, updated 14 May 2025):
  - `-LocalAddress` and `-RemoteAddress`: "Specifies that network packets with matching IP addresses match this rule." Single addresses, subnets, ranges; `-RemoteAddress` also takes keywords such as `LocalSubnet`.
  - `-Program`: "the path and file name of the program for which the rule allows traffic", a full path.
  - `-Profile`: "The rule is active on the local computer only when the specified profile is currently active." "Only one profile is applied at a time." Default `Any`.
- **AND, as far as documented.** "Some parameters are used to specify the conditions that must be matched for the rule to apply, such as the *LocalAddress* and *RemoteAddress* parameters." The page does not use the word AND or say "all"; that every condition must match is the plain reading, not a quotation.
- **Precedence** (Windows Firewall rules page, updated 8 October 2026):
  1. "Explicitly defined allow rules take precedence over the default block setting."
  2. "Explicit block rules take precedence over any conflicting allow rules."
  3. "More specific rules take precedence over less specific rules, except if there are explicit block rules as mentioned in 2." Its example: an IP range against a single host address, "rule 2 takes precedence".
  - "Windows Firewall doesn't support weighted, administrator-assigned rule ordering."
  - "you should make sure that there are no other explicit block rules that could inadvertently overlap, thus preventing the traffic flow you wish to allow."
- **What follows, by reading:**
  - A narrower Allow rule does not override an explicit Block rule (rule 2).
  - Nothing in the page makes a narrower Allow restrict a broader Allow. An Allow rule only allows, so a broad Allow that matches still admits the traffic. This is inference: the page's rule 3 does not say which actions its two example rules have.
  - The one documented way past a Block is `-OverrideBlockRules`, which requires the traffic to be "authenticated by using a separate IPsec rule" and, inbound, accounts in `-RemoteUser`.

### B4. Where the WSL 2 disk image is, and the setting that moves it

- "By default, Docker Desktop stores the data for the WSL 2 engine at `C:\Users\[USERNAME]\AppData\Local\Docker\wsl`." "If you want to change the location, go to `Settings -> Resources -> Advanced` page from the Docker Dashboard." (https://docs.docker.com/desktop/features/wsl/, no date.)
- The setting is "Disk image location": "Specify the location of the Linux volume where containers and images are stored." (https://docs.docker.com/desktop/settings-and-maintenance/settings/.)
- At install, `--wsl-default-data-root=<path>` "Specifies the default location for the WSL distribution disk." (install page.)
- **Named volumes inside it.** Docker's volumes page says a volume is "stored within a directory on the Docker host" (`/var/lib/docker/volumes/...`) and does not mention Docker Desktop (https://docs.docker.com/engine/storage/volumes/). That Docker Desktop's volumes live in the WSL 2 disk follows from the engine running in that Linux VM; it is not stated in words.
- **The documented way to copy a volume out** is a throwaway container with `--volumes-from` and a bind mount, running `tar` (same volumes page). "A Docker data volume persists after you delete a container", and "Volume removal is a separate step."

### B5. The Docker CLI from a Task Scheduler task that runs only when the user is logged on

- **The task side is documented.** "Run only when user is logged on" corresponds to `TASK_LOGON_INTERACTIVE_TOKEN`: "User must already be logged on. The task will be run only in an existing interactive session." The alternative, `TASK_LOGON_S4U`, runs "in a non-interactive desktop", and "there is no access to either the network or to encrypted files" (https://learn.microsoft.com/en-us/windows/win32/api/taskschd/ne-taskschd-task_logon_type, updated 22 February 2024).
- **Docker Desktop's side is not documented.** No Docker page read says the CLI may or may not be used from a scheduled task. Docker Desktop "does not start automatically after installation"; the setting "Start Docker Desktop when you sign in to your computer" is off by default (settings page).
- **What the CLI returns when Docker Desktop is not running: not documented.** Community posts (not official) quote `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`. The exit code is not established. To be tested once with Docker Desktop quit.

## C. Caddy 2.11

### C1. `local_certs`, IP addresses, `localhost`, and no server name

- **IP addresses and `localhost` get local certificates.** "Caddy serves IP addresses and local/internal hostnames over HTTPS using self-signed certificates", examples `localhost` and `127.0.0.1` (automatic HTTPS page, Markdown source). The Caddyfile concepts page: a bare IP such as `127.0.0.1` gets "HTTPS, with a locally-trusted IP certificate". `local_certs` "Causes all certificates to be issued internally by default".
- **`default_sni`:** "Sets a default TLS ServerName for when clients do not use SNI in their ClientHello." Syntax `default_sni <name>`: one value (global options page, Markdown source).
- **`fallback_sni`** (marked experimental): "If configured, the fallback becomes the TLS ServerName in the ClientHello if the original ServerName doesn't match any certificates in the cache."
- **Which certificate is presented with no server name** is not on the documentation pages. Caddy's certificate library (CertMagic, `handshake.go`, master; source) does this in `getCertificateFromCache`:
  1. "if SNI is empty, prefer matching IP address": the IP of the connection's local address (`localIPFromConn`).
  2. Then `DefaultServerName`, which is `default_sni`.
  3. Then `FallbackServerName`.
- **Inside this stack** the connection's local address is the proxy container's own address on the `edge` network (`172.16.84.10` in `compose.yml`). A client that connects to `https://192.0.2.10:8443/` or `https://10.0.2.2:8443/` sends no server name, and no certificate is cached for `172.16.84.10`. So only the one name `default_sni` gives can be served to such clients. C-21's smoke check 3 saw the handshake end, with no certificate, at `https://127.0.0.1:8443` when `default_sni` was unset.
- **A name sent as SNI** (for example `localhost` or `callready.localhost`) selects its own certificate; `default_sni` is not consulted.

### C2. Several addresses in one site block

- "separated with spaces and commas (at least one space is necessary)" (concepts page). So `callready.localhost:8443, 192.0.2.10:8443, localhost:8443` is valid syntax.
- **Caveats documented:**
  - "An address must be unique; you cannot specify the same address more than once."
  - Host matching: "only requests with a matching `Host` header will be honored"; "If the address is `localhost`, requests to `127.0.0.1` won't match".
  - "By default, sites bind on all network interfaces" (inside the container; what reaches it is decided by Compose's published ports).
  - When a request matches several site blocks, the most specific address wins and requests "don't cascade into other blocks".
- **Not documented:** whether the addresses of one block share one certificate or each get their own (C-21 found the same gap). Each IP-addressed client still sends no server name, so C1's limit applies whichever it is.

### C3. The `pki` option

From the global options page (Markdown source) and the CA source of v2.11.9 (`modules/caddypki/ca.go`, `maintain.go`):

- **A root, or a root and an intermediate, made outside Caddy can be supplied.** Under `pki { ca [<id>] { ... } }`, `root { format cert key }` is "A key pair (certificate and private key) to use as the root for the CA. If not specified, one will be generated and managed automatically." `intermediate { format cert key }` reads the same. `format` is `pem_file` only.
- **The root's key may be left out** when a signed intermediate is supplied: under the root's `key`, "If you're providing a signed intermediate certificate and don't want to—or can't—provide the key, for example because it's stored on a hardware key, you can omit it."
- **Name constraints: no option.** The `pki` section names `name`, `root_cn`, `intermediate_cn`, `intermediate_lifetime`, `maintenance_interval`, `renewal_window_ratio`, `root` and `intermediate`, and nothing about X.509 name constraints. The CA's configuration struct in v2.11.9 has no such field (source). Caddy cannot be told to put name constraints on the root or intermediate it generates. A supplied intermediate is used as given; whether Caddy refuses to issue a leaf for a name outside that intermediate's constraints is not established.
- **Lifetimes:**
  - The root lasts 3,600 days: `intermediate_lifetime` "must be less than the lifetime of the root cert (`3600d` or 10 years)"; source `defaultRootLifetime = 24 * time.Hour * 30 * 12 * 10`. C-21 recorded the generated root as valid from 5 December 2026 to 13 October 2036.
  - The intermediate lasts 7 days by default (source `defaultIntermediateLifetime = 24 * time.Hour * 7`; C-21 quotes the page's "`7d`").
  - A leaf lasts 12 hours by default (C-21, finding 3).
- **Renewal:**
  - `maintenance_interval`: "The duration of how often to check if intermediate (and root, when applicable) certificates need renewal" (default 10 minutes, source).
  - `renewal_window_ratio`: the fraction of lifetime that must remain before renewal is tried (default 0.2, source).
  - **The root is never renewed.** `maintain.go` maintains the root only "if it's not manually provided in the config", and then only logs `root certificate expiring soon (FIXME: ROOT RENEWAL NOT YET IMPLEMENTED)` (source).
  - **A Caddy-generated intermediate is renewed** by re-signing with the current root.
  - **A supplied intermediate is not maintained:** "only maintain the intermediate if it's not manually provided in the config" (source). Whoever supplies it renews it.

### C4. Where the local authority's root and key are stored

- The automatic HTTPS page: the certificates are stored in the data directory at "pki/authorities/local", and the root key is "persisted to storage with limited permissions".
- The source (`ca.go`, v2.11.9) names the storage keys under `pki/authorities/<id>`: `root.crt`, `root.key`, `intermediate.crt`, `intermediate.key`.
- In the image the data directory is `/data/caddy` (C-21, finding 3), so the files are `/data/caddy/pki/authorities/local/root.crt` and `root.key`, in the `caddy_data` volume. C-21's S3-2a run listed all four files there, owned by root, mode 600, in a folder of mode 700.

## D. Browsers on Windows 11

### D1. Firefox

- **The certificate store is per profile.** Mozilla's certificate-verification page: "the user may import their own trust anchors", and "These are stored in the profile's cert9.db file." (https://wiki.mozilla.org/SecurityEngineering/Certificate_Verification, last modified 13 April 2022.) Mozilla's support article on profiles describes `cert9.db` as storing "all your security certificate settings and any SSL certificates you have imported into Firefox"; that is from a search excerpt, because the support site would not render when fetched.
- **Firefox reads the Windows store by default.** Firefox 120 release notes: "Firefox now imports user-added TLS trust anchors (e.g., certificates) from the operating system root store. This will be enabled by default on Windows, macOS, and Android", and it "can be turned off in settings (Settings → Privacy & Security → Certificates)".
  - The setting's preference is `security.enterprise_roots.enabled`; Mozilla's policy templates name it as the equivalent of the `ImportEnterpriseRoots` policy, which makes Firefox "Trust certificates that have been added to the operating system certificate store by a user or administrator" (https://mozilla.github.io/policy-templates/).
  - Mozilla's older wiki page (last modified 24 August 2021) names only machine-wide locations (`HKLM\SOFTWARE\Microsoft\SystemCertificates`). Whether today's Firefox also reads the current user's root store (`Cert:\CurrentUser\Root`) is not stated on any page read.
- **The reverse direction.** No Mozilla page read says that importing a root into a Firefox profile writes it anywhere but that profile's `cert9.db`. That an import affects neither Windows nor other browsers follows from the per-profile store; no page says it in those words.

### D2. Chrome and Edge

- **Chrome trusts roots added to the Windows store by default.** The Chrome Root Store FAQ (last updated 14 November 2025): for TCP-based TLS the verifier "considers local trust decisions for both adding and removing trust", and on Windows it consumes certificates added to the Local Machine and Current User stores, Trusted Root included. The policy `CAPlatformIntegrationEnabled`, "Use user-added TLS certificates from platform trust stores for server authentication", defaults to true, Chrome 131 and later (Chromium policy definition, source of the policy page). The Chrome Root Store and verifier were "enabled by default in Chrome 108" on Windows.
- **Chrome's own certificate manager.** The FAQ: the Chrome Certificate Manager gives "a simple and common interface for modifying trust (e.g., adding certificates, constraining certificates, or removing certificates)", at `chrome://certificate-manager`, "on Chrome 134 and up". The policy `CACertificateManagementAllowed` (Chrome 132 and later) lets users "import, remove, and edit trust settings" of user-imported CA certificates when unset.
- **Per profile or per installation: not documented.** Chromium's source stores user-configured TLS certificates in a database whose `storage_dir` "will generally be in the Profile directory" (`components/server_certificate_database/server_certificate_database.h`, main; source). No documentation page read says that a root imported in `chrome://certificate-manager` is per profile, that it is trusted without the Windows store, or that the import is available by default to an unmanaged user. To be checked once in the browser.
- **Edge.** Since Edge 112 on Windows and macOS the trust list and verifier ship with the browser, and "the browser queries the underlying platform for—and trusts—locally installed roots that users and/or enterprises installed" (https://learn.microsoft.com/en-us/deployedge/microsoft-edge-security-cert-verification, updated 15 June 2026). No Edge-only way to trust a root was found in Microsoft's documentation.

### D3. Name constraints on a self-signed root (trust anchor)

- **The standard leaves it optional.** RFC 5280, section 6.2: "Implementations that use self-signed certificates to specify trust anchor information are free to process or ignore such information." Section 4.2.1.10: the extension "MUST be used only in a CA certificate", "Conforming CAs MUST mark this extension as critical", and "Name constraints are not applied to self-issued certificates" (except the last in the path). An IPv4 constraint is eight octets, address and mask.
- **Chrome enforces them, since Chrome 112.** The policy `EnforceLocalAnchorConstraintsEnabled`: "X.509 certificates may encode constraints, such as Name Constraints, in extensions in the certificate. RFC 5280 specifies that enforcing such constraints on trust anchor certificates is optional." "Starting in" Chrome 112, "such constraints in certificates loaded from the platform certificate store will now be enforced." It was a temporary opt-out, "planned to be removed in" Chrome 118 (Chromium policy definition at 125.0.6422.5). At the main branch the file no longer exists at that path.
- **Edge enforces them, always since Edge 128.** The same policy for Edge: "From Microsoft Edge 112, such constraints in certificates loaded from the platform certificate store will now be enforced." "This policy was removed in Microsoft Edge version 128. Starting with that version, constraints in trust anchors are always enforced." (Microsoft Learn, updated 3 November 2026.) Edge's verification page adds that IP-address name constraints "must contain eight octets for IPv4" and that an empty "excluded" list is invalid.
- **Both Chrome statements concern roots loaded from the platform store.** Whether constraints on a root imported into Chrome's own certificate manager are enforced is not stated.
- **Firefox: no official statement found.** Mozilla's NSS-era bugs (856060, 743700) record that root name constraints were not enforced then. In today's mozilla::pkix, `PathBuildingStep::Check` calls `CheckNameConstraints` with any potential issuer's name constraints, a trust anchor included (source, `pkixbuild.cpp`, mozilla-central tip). That Firefox enforces a root's own constraints is inferred from that code, not documented.
- **Windows (schannel and CryptoAPI): not established.** No Microsoft page read says whether name constraints on a trusted root are applied. curl.exe on this machine uses Schannel (C-21).
- **Android: not established.** Android's `TrustAnchor` class takes name constraints as a separate optional parameter, "intended to be used as additional constraints when validating an X.509 certification path"; it does not say whether the constraints extension inside the trusted certificate is applied (https://developer.android.com/reference/java/security/cert/TrustAnchor).

## E. Android

Read with C-20, "While the server is local". Only what C-20 lists as not verified, or does not cover, is answered here.

### E1. `adb reverse` with an emulator

- **Not documented.** developer.android.com's adb page documents only `adb forward`. The adb manual in AOSP lists `reverse --list | [--no-rebind] REMOTE LOCAL | --remove REMOTE | --remove-all`, "Reverse socket connection", and says nothing about emulators, wireless (TCP/IP) connections, or what happens on disconnect (https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md). The emulator networking page as fetched carries only its capability table. To be tested on the emulator.

### E2. SNI for `localhost` and for an IP-literal host

- **Conscrypt sends SNI for `localhost` and for names with a dot, never for an IP literal** (source: `AddressUtils.isValidSniHostname`, Conscrypt master):
  - `// Must be a FQDN that does not have a trailing dot.`
  - `return (asciiEqualsIgnoreCase(sniHostname, "localhost") || sniHostname.indexOf('.') != -1) && !isLiteralIpAddress(sniHostname) && ...`
  - So `callready.localhost` and `localhost` are sent. `10.0.2.2`, `127.0.0.1`, `192.0.2.10` and IPv6 literals are not, as RFC 6066 requires. A dotless name other than `localhost` is not sent.
  - Which Conscrypt release first exempted `localhost`, and which Android releases carry it, is not established.
- **OkHttp sets no server name itself on Android 10 and later.** Its `Android10SocketAdapter.configureTlsExtensions` takes a `hostname` parameter and does not use it; it sets session tickets and ALPN only (source, OkHttp master). The name therefore comes from the platform socket, that is, from Conscrypt's rule above. Neither Conscrypt nor OkHttp documents this in prose.

### E3. Network security configuration

- **An IP literal in `<domain>`.**
  - The documentation's `<domain>` entry gives only `example.com` and `includeSubdomains`. It names numeric addresses only in the Android 17 localhost configuration: "a numerical IP address and `InetAddress.isLoopback()` is `true` (for example, `127.0.0.1` or `[::1]`)" (https://developer.android.com/privacy-and-security/security-config, no date shown).
  - The platform matches by plain string (source: `ApplicationConfig.getConfigForHostname`, AOSP main): the hostname is lower-cased and its trailing dot removed, then compared for an exact match, or as a subdomain when `includeSubdomains` is set. There is no special handling of IP addresses or `localhost`.
  - So `<domain>10.0.2.2</domain>` would match the host string `10.0.2.2` by the code. Not documented; test.
- **`<debug-overrides>` applies to every domain.** "Trust anchors specified in `debug-overrides` are added to all other configurations, and certificate pinning is not performed when the server's certificate chain uses one of these debug-only trust anchors. If android:debuggable is "false", then this section is completely ignored." `overridePins` defaults to true inside `debug-overrides`.
- **Certificate transparency with a user or bundled CA** (the app targets 37):
  - "Starting with Android 17 (API level 37), certificate transparency is enabled by default." "Certificate transparency verification isn't performed on connections that use custom trust anchors."
  - For each `domain-config`: "1. If `certificateTransparency` is enabled, enable the verification. 2. If any trust-anchors is `"user"` or inline (i.e., `"@raw/cert.pem"`), disable the verification. 3. Otherwise, rely on the inherited configuration."
  - The Android 17 localhost configuration "Doesn't enforce certificate transparency (CT)" and "Delegates to `<base-config>` for trust anchors".
  - **A CA added only through `<debug-overrides>`: not stated in the documentation.** In the platform's parser, a `@raw` or `user` certificate source sets `disableCT = true` on its entry, and `addDebugAnchorsIfNeeded` copies the debug entries, flag included, into the platform default, the base config and every domain config (source: `XmlConfigSource.java`, AOSP main). Where the flag is read was not traced. So a debug-override CA is expected, by the source, to be exempt from CT. Test on an Android 17 image.
- **Encrypted Client Hello**, new on the same page: for apps targeting 37, `domainEncryption` defaults to `"enabled"`, which uses ECH when the server publishes a configuration "and enable ECH GREASE otherwise", and only if the networking library has adopted ECH. Noted only because it changes the ClientHello the local proxy receives; nothing found says it affects a local server.

### E4. The local network permission

- **The name and the rule.** `ACCESS_LOCAL_NETWORK`, "Protection level: dangerous", in the `NEARBY_DEVICES` group. "Starting in Android 17 (API level 37), local network protections are enforced for apps targeting Android 17 or higher." Without it, "TCP Connections will typically result in a **timeout error**" (https://developer.android.com/privacy-and-security/local-network-permission).
- **What counts as local, defined on its own page** (https://developer.android.com/privacy-and-security/local-network-definition): "an IP network that utilizes a broadcast-capable network interface, such as Wi-Fi or Ethernet, but excludes cellular (WWAN) or VPN connections". The listed ranges:
  - IPv4: 169.254.0.0/16 (link local), 100.64.0.0/10 (CGNAT), 10.0.0.0/8, 172.16.0.0/12 and 192.168.0.0/16 (RFC 1918);
  - IPv6: link-local, directly connected routes, stub networks, multiple subnets;
  - multicast (224.0.0.0/4, ff00::/8) and 255.255.255.255.
- **Loopback.** 127.0.0.0/8 and ::1 are not in the list, and neither page names loopback, either as included or as exempt.
- **`adb reverse`.** The app connects to the phone's own `127.0.0.1` or `localhost` (C-20). By the definition that is not a listed range. Not stated in words.
- **The emulator's 10.0.2.2** lies inside the listed 10.0.0.0/8. Whether the emulator's virtual interface counts as "broadcast-capable" for this rule is not stated. Test on an API 37 image.
- **A LAN address** on home Wi-Fi (a 192.168.0.0/16, 10.0.0.0/8 or 172.16.0.0/12 address) is in the definition, so the permission applies.
- **Exceptions documented:** the device's DNS server on port 53, and Output Switcher. None concerns this app.

### E5. `adb reverse` over wireless debugging (added 7 December 2026, after Benjamin said his phone's USB port is broken)

Read on 7 December 2026; C-20 and E1 had left this open. "(source)" marks adb's or Android's code on the main branch, with the file's blob. That is the code's behaviour, not documentation. Nothing was run.

- **Nothing documented restricts reverse forwarding to USB, and no document says either way.**
  - developer.android.com's adb page and "Run apps on a hardware device" do not mention `adb reverse`. The adb manual (1.0.41) and the client's help list `reverse` with no condition on the connection. No platform-tools release note ties reverse to a transport.
  - Of a device paired for wireless debugging, the adb page says only: "You can now use your device wirelessly similar to how you would with a USB connection."
  - AOSP's developer notes describe the service without naming a transport: `reverse:` "implements the 'adb reverse' feature, i.e. the ability to reverse socket connections from a device to the host", where "<local> corresponds to the socket on the device and <remote> corresponds to the socket on the host" (`docs/dev/services.md`). `SERVICES.TXT` is no longer at the repository root on main (404).
- **The source carries a reverse over whichever connection asked for it, USB or wireless.**
  - **adbd** (source): `} else if (android::base::ConsumePrefix(&name, "reverse:")) {` then `return reverse_service(name, transport);`. `reverse_service` calls `handle_forward_request(str.c_str(), transport, s[1])` (`daemon/services.cpp`, blob 152603cb), which installs the listener with that same `transport` (`adb.cpp`, blob a2406761). The path checks only trade-in mode: no transport type, no root, no further authorisation.
  - A connection accepted on the listener goes back on that transport: `s->transport = listener->transport;` then `connect_to_remote(s, listener->connect_to);` (`adb_listeners.cpp`, blob c24016fb).
  - **The computer's side** (source): `adb reverse` sends `host_prefix = "reverse:"` to the device chosen by `-s`, `-d` (USB), `-e` (TCP) or `ANDROID_SERIAL`, and checks no transport type (`client/commandline.cpp`, blob 5cd3ab66). The adb server records each `reverse:forward:` per connection ("Track reverse:forward commands, so that info can be used to develop an 'allow-list'"). It accepts a stream the device opens only if `IsReverseConfigured` matches it (`transport.cpp`, blob 3c27f0dd; `sockets.cpp`, blob 9a24ff08). Neither checks the transport type. Platform-tools 33.0.3 (August 2022): "Reject unexpected reverse forward requests."
  - **Wireless debugging is TLS over TCP:** "adbd listens on a TCP server socket" on a port "picked at random", and it "is not the same as the legacy `tcpip` socket" (`docs/dev/adb_wifi.md`). In `transport.cpp` such a device is a TCP device with `use_tls`.
  - **The reverse case was fixed and tested over TCP in 2018** (source, commit). AOSP commit 44899eeb (Josh Gao, 13 April 2018): "adb: fix `adb reverse` when adbd has multiple transports. Plumb the transport that we received the adb reverse request on through to reverse_service, instead of trying to get a unique transport on devices that have multiple active transports (e.g. a device with USB (even unplugged) connected via TCP)."
    - Its test: "`echo foo | nc -l 12345 & adb reverse tcp:12345 tcp:12345; adb shell nc localhost 12345` on a device connected via TCP".
    - A follow-up, 3346339f (6 August 2019): "adb: fix transport acquisition for forward, reverse."
    - Both predate Android 11, the first release with wireless debugging. That every phone offering wireless debugging carries them is inferred from the dates.
  - **So:** yes, by the source and by a commit's test over plain TCP. No document says so, and no test of the TLS case was seen.
- **Where it listens on the phone, and where it connects on the computer** (source). This settles two of C-20's open items, as far as source can.
  - **The phone: every interface.** In `socket_spec_listen` (`socket_spec.cpp`, blob 5f0cb3f0):
    - `#if ADB_HOST` / `if (hostname.empty() && gListenAll) {` / `#else` / `if (hostname.empty()) {` / `#endif` / `result = network_inaddr_any_server(port, SOCK_STREAM, error);`.
    - That calls libcutils' `socket_inaddr_any_server`, commented "open listen() port on any interface". It binds `in6addr_any` and sets no `IPV6_V6ONLY` (`libcutils/socket_inaddr_any_server_unix.cpp`, blob 27c5333f).
  - **So while `adb reverse tcp:8443 tcp:8443` stands,** the phone accepts port 8443 on its Wi-Fi address as well as on loopback, and carries each connection to the computer.
    - The server's allow-list matches only the computer-side target (`tcp:8443`), not who connected on the phone.
    - The same holds over USB whenever the phone is on Wi-Fi. It bears on C-20's "nothing is opened to the network" for the USB way.
    - Whether anything on Android drops such inbound connections is not documented. Not tested.
  - **A host in REMOTE.**
    - The same function sends `} else if (tcp_host_is_local(hostname)) {` to `network_loopback_server(...)`, and `tcp_host_is_local` is `return hostname.empty() || hostname == "localhost";`.
    - adbd's `handle_forward_request` checks only that both parts are non-empty and that the target does not start with `*`. The client does not check either.
    - So, by the source, `adb reverse tcp:localhost:8443 tcp:8443` would listen on the phone's loopback only. Not documented: the manual and help give only `tcp:PORT` for reverse. Not tested.
  - **The computer: 127.0.0.1 only.** The server opens the device's stream through `socket_spec_connect` (`services.cpp`, blob 1c9ed70d), and an empty host goes to `network_loopback_client` (`socket_spec.cpp`). On Windows that sets `addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);`, tries once, and has no IPv6 (`sysdeps_win32.cpp`, blob a2f7dab5). The stack publishes 127.0.0.1:8443.
- **When it goes away** (source; the documentation is silent).
  - **A reverse lasts as long as the adb connection that made it.**
    - `install_listener` registers `transport->AddDisconnect(&listener->disconnect);`. `listener_disconnect`, "Called as a transport disconnect function", erases the listener (`adb_listeners.cpp`).
    - `handle_offline` ends with `close_all_sockets(t);` and `t->RunDisconnects();` (`adb.cpp`).
  - **So it must be issued again** after any drop of the connection, `adb disconnect`, `adb kill-server`, wireless debugging switched off, or a phone restart. No code that re-applies one was found in `adb.cpp`, `sockets.cpp`, `transport.cpp` or `adb_listeners.cpp`.
  - **The adb server reconnects by itself.** Platform-tools 28.0.1 (September 2018): "Upon disconnection, adb will attempt to reconnect for up to 60 seconds before abandoning a connection." On the phone a reconnect is a new transport. So, by the source, the reverse is gone even when `adb devices` lists the phone again. `adb reverse --list` asks the phone.
  - **What switches wireless debugging off** (source: `AdbDebuggingManager.java`, frameworks/base, blob dcb25c24):
    - "Wifi disabled. Disabling adbwifi."
    - "Network disconnected. Disabling adbwifi."
    - "Detected wifi network change. Disabling adbwifi.", when the access point's BSSID changes.
    - A BSSID that cannot be read, and a network not in the trusted list.
    - "The TLS server disconnected while we had wireless debugging enabled. Let's disable it."
    - The trusted list ("always allow") is kept by BSSID.
  - **Android 17's ADB Wi-Fi 2.0.**
    - The adb page: "the device will automatically connect to the workstation when the device connects to a wireless debugging trusted network".
    - The announcement (9 September 2026): the daemon "re-enables itself once running on a user-allowed network". It needs Android 17, platform-tools 37.0.0 and Android Studio Quail 3.
    - Neither mentions forwards. By the source above, an automatic reconnect still leaves no reverse.
  - **Screen lock, Doze and Wi-Fi power saving:** nothing read says whether they drop the connection. Test.
- **Authorisation, root and low ports** (source).
  - **Only an online connection runs services.** `if (!t->online || p->msg.arg0 == 0) {` rejects an incoming open, and adbd marks a connection online after `adbd_auth_verified` (`adb.cpp`).
    - For wireless debugging the trust comes from pairing: "If the device was previously paired, TLS authentication will automatically succeed" (`adb_wifi.md`).
    - So an unauthorised or offline device takes no reverse.
  - **No root needed.** On a user build adbd runs `minijail_change_uid(jail.get(), AID_SHELL);`. It keeps only `CAP_SETUID`, `CAP_SETGID` and `CAP_SYS_NICE` in its bounding set, and clears its effective and permitted sets (`daemon/main.cpp`, blob 931b1702). The reverse path has no root check.
  - **Ports below 1024: not documented.** adbd keeps no `CAP_NET_BIND_SERVICE`, so a phone-side port below 1024 is expected to fail with "cannot bind listener". The kernel's threshold for unprivileged ports was not checked. 8443 is above it.
- **What wireless debugging needs on the network** (documentation unless marked).
  - **The phone** must run "Android 11 (API level 30) or higher for phone", and "your workstation and device are connected to the same wireless network" (adb page). The phone's version is not recorded (C-20). The `adb tcpip 5555` way needs "an *initial* connection over physical USB", so it is out.
  - **The phone listens and the computer connects out.**
    - Pairing: "take note of the IP address, port number, and pairing code displayed on the device", then `adb pair ipaddr:port`.
    - The connection port is a different, random one (above). The manual's `connect HOST[:PORT]`: "Connect to a device via TCP/IP".
    - The reverse travels inside that computer-to-phone connection, and the computer's own leg goes to 127.0.0.1. So, as the protocol is read, no inbound TCP connection reaches the computer. No page says "no inbound rule is needed" in words.
  - **mDNS.** The adb page: "adb relies on mDNS to automatically discover and connect to paired devices". The services are `_adb-tls-pairing._tcp` and `_adb-tls-connect._tcp` (`adb_wifi.md`).
    - mDNS serves auto-connect and Android Studio's discovery. `adb pair` and `adb connect` with the address and port read off the phone do not need it (`adb_wifi.md`'s command-line example).
    - mDNS answers reach the computer as UDP on port 5353. Whether Windows Defender Firewall lets them reach adb.exe by default is not established. A Microsoft networking blog post (4 April 2022, updated 9 November 2023) names built-in inbound "mDNS (UDP-In)" rules on all three profiles, without their default state or program scope. No page read mentions a firewall prompt for adb.exe.
  - **The network itself.** The Android 10 section warns: "not all access points are suitable. You might need to use an access point whose firewall is configured properly to support `adb`." The Android 11 section has no such line. No page read mentions routers that isolate Wi-Fi clients from each other.
- **Local network protection (E4).**
  - The app's socket goes to the phone's own 127.0.0.1 or `localhost`, which is not a listed range.
  - The hop across the Wi-Fi is adbd's connection. adbd is a system daemon, not an app with a target SDK.
  - The permission page frames every rule as an app's, and names neither loopback nor adb.
  - That the app needs no `ACCESS_LOCAL_NETWORK` for this way is inferred, not stated. Test if the phone runs Android 17.
- **Installing without a cable: documented.**
  - The adb page: "Android 11 (API level 30) and higher support deploying and debugging your app wirelessly ... without ever needing to physically connect your device via USB". `adb install path_to_apk` installs "on an emulator or connected device".
  - Android Studio: "select **Pair Devices Using Wi-Fi** from the run configurations menu", or pair from Device Manager, by QR code or six-digit code. "After pairing, you can attempt to deploy your app to your device" (Run apps on a hardware device).
  - Everything before pairing is done on the phone. Tap Build number seven times for Developer options. On Android 16 and later the switch is "Settings > System > Developer options > Wireless debugging" (Developer options page).
  - Platform-tools 37.0.3 (November 2026) adds `adb pair --qr`, a QR code in the terminal.
- **Community reports** (not official; none confirmed).
  - **Meta developer forum, 2 March 2021.** On a Quest 1 headset, `adb reverse` over Wi-Fi failed with "adb: error: more than one device/emulator". The poster traced it to adbd's older `reverse_service` passing `kTransportAny`, and cited Google bug 37066218, one of the two bugs commit 44899eeb names. That was an old adbd on a headset, not Android 11 or later on a phone.
  - **omnileaf issue 361, 9 October 2026:** "A forward left over from an earlier session, or one dropped when wireless debugging reconnects, isn't replaced" (an `adb reverse tcp:1420`). No versions given.
  - **Setu issue 14, 4 December 2026.** A Pixel 7 on lossy home Wi-Fi, with platform-tools 35.0.1, kept going `offline` (a TLS disconnect and reconnect "14 times in 8 minutes").
    - `adb reverse` answered `adb.exe: error: closed`, and the app under test could not reach its server.
    - Over USB the same checks all passed. The Android version is not stated.
  - **Detour pull request 256, 9 October 2026.** It re-applies `adb reverse` on each `adb track-devices` update, because a reverse "is lost whenever the cable is pulled or the adb server restarts". It skips wireless devices.
  - **No report was found** that `adb reverse` over wireless debugging fails as such on Android 14, 15, 16 or 17. The reports found are of dropped connections, with the reverse gone afterwards, which is what the source predicts.
- **To be seen once on the phone.** Each step is Benjamin's.
  1. Pair, connect, run `adb reverse tcp:8443 tcp:8443` and `adb reverse --list`. Then make one connection from the phone to its own port 8443 (the 2018 commit used `adb shell nc localhost <port>`), and one request from the debug build.
  2. Lock the screen for several minutes, toggle Wi-Fi, and run `adb kill-server`. After each, run `adb devices` and `adb reverse --list`.
  3. With the reverse in place:
     - list the phone's listening sockets through `adb shell`;
     - try port 8443 at the phone's Wi-Fi address, from the computer or another device on the home network. An answer means the phone's Wi-Fi side is open, as the source says;
     - repeat both with `tcp:localhost:8443` as REMOTE.
  4. On Android 17: whether the app reaches 127.0.0.1 without `ACCESS_LOCAL_NETWORK`.
  5. Whether Windows asks about adb.exe the first time, and whether discovery works with no new rule.

## F. PostgreSQL 16 with pgvector 0.8.x

### F1. `pg_dump --format=custom` to standard output, `pg_restore` from standard input

- **Reading from standard input is documented.** pg_restore's `filename`: "If not specified, the standard input is used." (https://www.postgresql.org/docs/16/app-pgrestore.html.)
- **Writing to standard output.** pg_dump's `-f`: "This parameter can be omitted for file based output formats, in which case the standard output is used. It must be given for the directory output format however." The page does not label custom format "file based" in words; only directory format is excluded (https://www.postgresql.org/docs/16/app-pgdump.html).
- **Options with a non-seekable input:**
  - `--jobs`: "The input must be a regular file or directory (not, for example, a pipe or standard input). Also, multiple jobs cannot be used together with the option `--single-transaction`." Documented as not working.
  - `--single-transaction` (`-1`): "wrap the emitted commands in `BEGIN`/`COMMIT`", "either all the commands complete successfully, or no changes are applied", and it "implies `--exit-on-error`". No restriction on standard input is documented.
  - `--exit-on-error` (`-e`): "Exit if an error is encountered while sending SQL commands to the database. The default is to continue and to display a count of errors at the end". No restriction documented.
  - `--list` (`-l`): "List the table of contents of the archive." No restriction documented. The custom-format reader loads the header and table of contents first, before any data block (source: `pg_backup_custom.c`, REL_16_STABLE), so a listing needs no seeking.
- **What a non-seekable archive costs** (source, `pg_backup_custom.c`):
  - When pg_dump's output cannot be seeked, the data offsets are not written back into the table of contents: "If possible, re-write the TOC in order to update the data offset information. This is not essential, as pg_restore can cope in most cases without it".
  - Reading without offsets or without seeking, pg_restore skips forward over block headers. A request for a block already passed fails with "could not find block ID %d in archive -- possibly due to out-of-order restore request, which cannot be handled due to non-seekable input file".
  - Parallel restore from standard input or a non-seekable file is refused.
  - A dump written by a process whose standard output is a pipe (for example through `docker compose exec`) is therefore an archive without data offsets, even once it sits in a file. That is a reading of the source, not documentation.
- **`docker compose exec` allocates a terminal by default.** "Disable pseudo-TTY allocation. By default 'docker compose exec' allocates a TTY." (`-T`, `--no-tty`; compose exec page.) What a terminal does to binary output is not stated there.

### F2. Restoring `CREATE EXTENSION vector` and `vector(1024)` columns into an empty database

- **What the dump holds and needs.** "pg_dump knows that it should not dump the individual member objects of the extension — it will just include a `CREATE EXTENSION` command in dumps". "Note however that you must have the extension's control, script, and other files available when loading such a dump into a new database." (https://www.postgresql.org/docs/16/extend-extensions.html.)
- **Who may create it.** pgvector's `vector.control` (master, `default_version = '0.8.7'`) sets neither `superuser` nor `trusted`. Its whole content is `comment`, `default_version`, `module_pathname` and `relocatable = true`. PostgreSQL: with `superuser` at its default `true`, "only superusers can create the extension or update it to a new version (but see also `trusted`, below)"; `trusted` is "not the default". So `CREATE EXTENSION vector` during a restore needs a superuser.
- **Ownership.** pg_restore's `--no-owner`: the `ALTER OWNER` or `SET SESSION AUTHORIZATION` statements "will fail unless the initial connection to the database is made by a superuser (or the same user that owns all of the objects in the script)".
- **An empty target.** "To make an empty database without any local additions, copy from `template0` not `template1`" (pg_restore notes).
- **Version match: not documented.** Neither page says which extension version a dump records or what happens when the target has a different pgvector. `CREATE EXTENSION` installs `default_version` when none is named, and "can follow update chains automatically". pgvector's README documents upgrading with `ALTER EXTENSION vector UPDATE` per database and mentions neither pg_dump nor pg_restore.
- **Indexes.** No HNSW or IVFFlat index exists in this repository's migrations: a search of `backend/apps` for `HnswIndex`, `IvfflatIndex`, `hnsw` and `ivfflat` found none. The vector columns come from `VectorField` in `documents/0002_content_chunks.py` and `retrieval/0004_fr19_knowledge_gaps.py`, and the extension from `core/0001_pgvector_extension.py` (`VectorExtension()`). For any later HNSW index, pgvector's README warns that builds are "significantly faster when the graph fits into `maintenance_work_mem`" and that a notice appears when it no longer fits.

### F3. The official postgres image's defaults

- **Local connections inside the container are trusted.** Docker Hub's postgres page (16.16 listed): "The PostgreSQL image sets up `trust` authentication locally so you may notice a password is not required when connecting from `localhost` (inside the same container)." `initdb`'s `--auth` default is `trust` ("Do not use `trust` unless you trust all local users on your system. `trust` is the default for ease of installation"; https://www.postgresql.org/docs/16/app-initdb.html). The image's entrypoint passes no `--auth` and appends `host all all all <method>` for other hosts (source, `docker-library/postgres`, `16/trixie/docker-entrypoint.sh`); with no `POSTGRES_HOST_AUTH_METHOD` that method is scram-sha-256 on PostgreSQL 14 and later. The page says "localhost"; that the Unix socket is included follows from `initdb`'s default for `local` lines, not from the image's page.
- **`POSTGRES_USER` is a superuser.** "This variable will create the specified user with superuser power and a database with the same name."
- **Only on an empty data directory:** "the Docker specific variables will only have an effect if you start the container with a data directory that is empty".
- **In this stack** the server's `DATABASE_URL` uses `CALLREADY_DB_USER`, which is also `POSTGRES_USER`. The application therefore connects as a superuser. Fact from `compose.yml`, recorded for S3-5 item 3.
- **pgvector's unsuffixed `pg16` tag** is bookworm: the README lists "`pg16-bookworm`, `0.8.7-pg16-bookworm`, `pg16`, `0.8.7-pg16`" together. This settles C-21's open item 11. The stack pins `-trixie`.

## G. Windows PowerShell 5.1 and binary output

- **Documented: Windows PowerShell corrupts redirected binary output.** about_Redirection for 5.1: "PowerShell doesn't support the redirection of binary data. If you redirect byte-stream data, PowerShell treats the data as strings. This redirection results in corrupted data." (https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_redirection?view=powershell-5.1, updated 29 September 2025.)
- **What `>` writes in 5.1.**
  - about_Character_Encoding (5.1): "`Out-File` and the redirection operators `>` and `>>` create UTF-16LE"; "Beginning in PowerShell 5.1, the redirection operators (`>` and `>>`) call the `Out-File` cmdlet."
  - Out-File (5.1): `-Encoding` "The default value is `unicode`", that is "UTF-16 with the little-endian byte order".
  - The 5.1 about_Redirection page also carries the sentence "the redirection operators use `UTF8NoBOM` encoding". That contradicts the two pages above and appears to come from the 7.x text.
- **Pipes between native commands in 5.1.** "The automatic variable `$OutputEncoding` affects the encoding PowerShell uses to communicate with external programs" (about_Character_Encoding, 5.1). The 5.1 pages read do not describe a byte-for-byte pipe.
- **PowerShell 7.4 changed it.** "Beginning in PowerShell 7.4, PowerShell preserves the byte-stream data when redirecting the **stdout** stream of a native command to a file or when piping byte-stream data to the **stdin** stream of a native command." It does not hold "when redirecting **stderr** output to **stdout**", where "the combined streams are treated as string data" (about_Redirection, 7.5 view, updated 29 September 2025).
- **Which PowerShell the runbook's commands and a scheduled task would use on this machine** (Windows PowerShell 5.1 or PowerShell 7.4 or later) is not recorded in the repository.

## Not established

1. **Compose:**
   - whether a removed port mapping counts as a changed configuration on `up -d` (inferred yes, not stated);
   - whether `config` writes `env_file` values into its output (implied by `--no-env-resolution`);
   - a flag that prints resolved ports without secrets (none documented);
   - `run --rm` while the service or its dependency is paused;
   - a paused container's state after a daemon or Docker Desktop restart;
   - `export` in `env_file` (parser source only);
   - which environment a `$VAR` inside an `env_file` value resolves against;
   - a bare `NAME` in `env_file` (two Docker pages contradict each other);
   - a published port on an address the host lacks.
2. **Docker Desktop and Windows:**
   - which firewall rules Docker Desktop creates, with what names and profiles, and when (install, update, first publish);
   - what the CLI returns, and with which exit code, when Docker Desktop is not running;
   - whether the CLI works from a scheduled task (only the task side is documented);
   - Docker Desktop's port-binding settings ("Localhost by default", "Localhost only") are named in release notes and not described on the settings page read.
3. **Windows Firewall:** that rule conditions combine as AND is the plain reading of "conditions that must be matched", not a quoted statement. That a broad Allow is not limited by a narrower Allow is inference.
4. **Caddy:**
   - whether several addresses in one block share a certificate;
   - whether Caddy refuses to issue outside a supplied intermediate's name constraints;
   - the certificate chosen without SNI comes from CertMagic's source, not Caddy's documentation.
5. **Browsers:**
   - whether Firefox reads the current user's Windows root store as well as the machine's;
   - whether a root imported in `chrome://certificate-manager` is per profile, is trusted without the Windows store, and is available by default to an unmanaged user (source says the store is in the profile);
   - an Edge-only trust store;
   - whether Chrome enforces constraints on a root imported into its own manager (the documented enforcement is for platform-store roots);
   - Firefox's enforcement of a root's name constraints (source suggests yes; no statement);
   - Windows schannel's and Android's (no statement found).
6. **Android:**
   - `adb reverse` with an emulator, over wireless debugging, and after a disconnect;
   - which Conscrypt release sends SNI for `localhost`, and which Android releases carry it;
   - an IP literal in `<domain>` (string match by source; not documented);
   - certificate transparency for a CA added only through `<debug-overrides>` (source suggests exempt; not documented);
   - whether `ACCESS_LOCAL_NETWORK` applies to loopback, to `adb reverse`, and to the emulator's 10.0.2.2. 10.0.0.0/8 is listed; whether the emulator's interface counts is not stated; loopback is not listed.
   - (E5) that `adb reverse` works over wireless debugging. It rests on the source and on a 2018 commit's test over plain TCP; no document says it, and it has not been run on this phone;
   - (E5) that the phone-side listener binds every interface, so that port 8443 on the phone's Wi-Fi address reaches the computer while a reverse stands, over USB as well as wireless. Also that `tcp:localhost:PORT` as REMOTE binds the phone's loopback only. Both are source only, untested; whether Android drops such inbound connections is not documented;
   - (E5) that a reverse is gone after every reconnect, including adb's own automatic one and Android 17's auto-connect. Source only; no code that re-applies one was found;
   - (E5) whether screen lock, Doze or Wi-Fi power saving drops the wireless connection; and that a change of access point (BSSID) turns wireless debugging off is from framework source only;
   - (E5) whether Windows Defender Firewall admits mDNS answers to adb.exe by default, or prompts for it. `adb pair` and `adb connect` with a typed address and port do not need mDNS;
   - (E5) ports below 1024 on a user build: expected to fail, inferred from adbd's capabilities;
   - (E5) that the app needs no `ACCESS_LOCAL_NETWORK` for 127.0.0.1 carried by `adb reverse` (inferred).
7. **PostgreSQL:**
   - whether custom format is "file based" for writing to standard output (documented only as "not directory");
   - the pgvector version a dump records and what a different target version does;
   - that a dump written through a pipe lacks data offsets, and that pg_restore "can cope in most cases without it", are read from source;
   - whether the image's trust covers the Unix socket in words.
8. **PowerShell:** which PowerShell runs the runbook and the scheduled task on this machine. The 5.1 about_Redirection page contradicts itself on encoding.

## Sources

Every page below was read on 7 December 2026. Where a page shows a date or version, it is given; the others show none.

Docker Compose and Docker:

- Docker Desktop release notes (4.101.0 of 30 November 2026, Engine v29.10.1, Compose v5.8.1; 4.88.0 of 24 August 2026): https://docs.docker.com/desktop/release-notes/
- Merge rules for several Compose files: https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/
- Compose Specification, merge: https://github.com/compose-spec/compose-spec/blob/main/13-merge.md
- `docker compose config`: https://docs.docker.com/reference/cli/docker/compose/config/
- `docker compose up`: https://docs.docker.com/reference/cli/docker/compose/up/
- `docker compose pause`: https://docs.docker.com/reference/cli/docker/compose/pause/
- `docker container pause`: https://docs.docker.com/reference/cli/docker/container/pause/
- `docker container exec`: https://docs.docker.com/reference/cli/docker/container/exec/
- `docker compose exec`: https://docs.docker.com/reference/cli/docker/compose/exec/
- `docker compose run`: https://docs.docker.com/reference/cli/docker/compose/run/
- Restart policies: https://docs.docker.com/engine/containers/start-containers-automatically/
- Container specification (`env_file`, its format, `environment`): https://docs.docker.com/reference/compose-file/container-spec/
- Interpolation and `.env` syntax: https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/
- Setting environment variables: https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/
- Environment variable precedence (rows 8 and 9): https://docs.docker.com/compose/how-tos/environment-variables/envvars-precedence/
- compose-go `.env` parser (source): https://raw.githubusercontent.com/compose-spec/compose-go/main/dotenv/parser.go
- Port publishing: https://docs.docker.com/engine/network/port-publishing/
- Docker Desktop networking: https://docs.docker.com/desktop/features/networking/
- Docker Desktop networking how-tos: https://docs.docker.com/desktop/features/networking/networking-how-tos/
- Docker security FAQ, networking and VMs: https://docs.docker.com/security/faqs/networking-and-vms/
- Windows permission requirements: https://docs.docker.com/desktop/setup/install/windows-permission-requirements/
- Install on Windows (`--wsl-default-data-root`): https://docs.docker.com/desktop/setup/install/windows-install/
- Docker Desktop settings (Disk image location, start at sign-in): https://docs.docker.com/desktop/settings-and-maintenance/settings/
- WSL 2 backend (data location): https://docs.docker.com/desktop/features/wsl/
- Volumes (backup and restore with `--volumes-from`): https://docs.docker.com/engine/storage/volumes/
- Community posts, not official: https://forums.docker.com/t/bind-cannot-assign-requested-address/12230; https://forums.docker.com/t/can-someone-tell-me-what-docker-is-trying-to-do-through-windows-firewall/98108; https://forums.docker.com/t/windows-defender-firewall-has-blocked-some-features-of-this-app/96881; https://forums.docker.com/t/docker-desktop-for-windows-stuck-on-starting-the-docker-engine/135928 (the `dockerDesktopLinuxEngine` pipe error)

Microsoft:

- Windows Firewall rules (precedence, prompts, profiles): https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules (updated 8 October 2026)
- `New-NetFirewallRule`: https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule (updated 14 May 2025)
- `TASK_LOGON_TYPE`: https://learn.microsoft.com/en-us/windows/win32/api/taskschd/ne-taskschd-task_logon_type (updated 22 February 2024)
- Security contexts for tasks: https://learn.microsoft.com/en-us/windows/win32/taskschd/security-contexts-for-running-tasks (updated 12 May 2025)
- Edge TLS certificate verification: https://learn.microsoft.com/en-us/deployedge/microsoft-edge-security-cert-verification (updated 15 June 2026)
- Edge policy `EnforceLocalAnchorConstraintsEnabled`: https://learn.microsoft.com/en-us/deployedge/microsoft-edge-browser-policies/enforcelocalanchorconstraintsenabled (updated 3 November 2026)
- about_Redirection, 5.1: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_redirection?view=powershell-5.1 (updated 29 September 2025)
- about_Redirection, 7.5: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_redirection?view=powershell-7.5 (updated 29 September 2025)
- about_Character_Encoding, 5.1: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_character_encoding?view=powershell-5.1 (updated 29 September 2025)
- Out-File, 5.1: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/out-file?view=powershell-5.1 (updated 16 June 2026)
- "mDNS in the Enterprise", Microsoft networking blog (E5; "mDNS (UDP-In)" rules): https://techcommunity.microsoft.com/blog/networkingblog/mdns-in-the-enterprise/3275777 (4 April 2022, updated 9 November 2023)

Caddy (2.11.9):

- Global options (`default_sni`, `fallback_sni`, `local_certs`, `skip_install_trust`, `pki`, `strict_sni_host`): https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/caddyfile/options.md
- Automatic HTTPS (local HTTPS, storage, hostname requirements): https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/automatic-https.md
- Caddyfile concepts (addresses): https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/caddyfile/concepts.md
- The CA (source, v2.11.9): https://raw.githubusercontent.com/caddyserver/caddy/v2.11.9/modules/caddypki/ca.go and https://raw.githubusercontent.com/caddyserver/caddy/v2.11.9/modules/caddypki/maintain.go
- CertMagic handshake (source, master): https://raw.githubusercontent.com/caddyserver/certmagic/master/handshake.go
- The PKI JSON reference, https://caddyserver.com/docs/json/apps/pki/certificate_authorities/, is drawn by script and carried no field text when fetched

Browsers and X.509:

- Firefox 120 release notes: https://www.firefox.com/en-US/firefox/120.0/releasenotes/
- Mozilla, certificate verification (profile `cert9.db`): https://wiki.mozilla.org/SecurityEngineering/Certificate_Verification (last modified 13 April 2022)
- Mozilla, adding a root to Firefox: https://wiki.mozilla.org/CA/AddRootToFirefox (last modified 24 August 2021)
- Mozilla policy templates (`Certificates`, `ImportEnterpriseRoots`): https://mozilla.github.io/policy-templates/
- Mozilla support, "Setting Up Certificate Authorities (CAs) in Firefox" and "Profiles": https://support.mozilla.org/en-US/kb/setting-certificate-authorities-firefox and https://support.mozilla.org/en-US/kb/profiles-where-firefox-stores-user-data. Neither rendered when fetched, directly or through a rendering service; the `cert9.db` sentence is from a search excerpt
- Mozilla bugs 856060 and 743700 (NSS-era root constraints): https://bugzilla.mozilla.org/show_bug.cgi?id=856060 and https://bugzilla.mozilla.org/show_bug.cgi?id=743700
- mozilla::pkix path building (source, mozilla-central tip): https://hg-edge.mozilla.org/mozilla-central/raw-file/tip/security/nss/lib/mozpkix/lib/pkixbuild.cpp
- Chrome Root Store FAQ: https://chromium.googlesource.com/chromium/src/+/main/net/data/ssl/chrome_root_store/faq.md (last updated 14 November 2025)
- Chromium policy definitions (source of chromeenterprise.google's policy pages, which are drawn by script): `CAPlatformIntegrationEnabled.yaml` and `CACertificateManagementAllowed.yaml` under https://chromium.googlesource.com/chromium/src/+/main/components/policy/resources/templates/policy_definitions/CertificateManagement/ ; `EnforceLocalAnchorConstraintsEnabled.yaml` at https://chromium.googlesource.com/chromium/src/+/125.0.6422.5/components/policy/resources/templates/policy_definitions/Miscellaneous/EnforceLocalAnchorConstraintsEnabled.yaml
- Chromium server certificate database (source): https://chromium.googlesource.com/chromium/src.git/+/main/components/server_certificate_database/server_certificate_database.h
- RFC 5280, sections 4.2.1.10, 6.1.1 and 6.2: https://www.rfc-editor.org/rfc/rfc5280.html

Android:

- adb: https://developer.android.com/tools/adb
- adb manual (AOSP): https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md
- Emulator networking (capability table only, as fetched): https://developer.android.com/studio/run/emulator-networking
- Network security configuration: https://developer.android.com/privacy-and-security/security-config
- Local network permission: https://developer.android.com/privacy-and-security/local-network-permission
- Local network definition: https://developer.android.com/privacy-and-security/local-network-definition
- `Manifest.permission.ACCESS_LOCAL_NETWORK`: https://developer.android.com/reference/android/Manifest.permission#ACCESS_LOCAL_NETWORK
- `TrustAnchor`: https://developer.android.com/reference/java/security/cert/TrustAnchor
- Network security configuration (source, AOSP main): https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/security/net/config/ApplicationConfig.java and https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/security/net/config/XmlConfigSource.java
- Conscrypt `AddressUtils` (source, master): https://raw.githubusercontent.com/google/conscrypt/master/common/src/main/java/org/conscrypt/AddressUtils.java
- OkHttp `Android10SocketAdapter` (source, master): https://raw.githubusercontent.com/square/okhttp/master/okhttp/src/androidMain/kotlin/okhttp3/internal/platform/android/Android10SocketAdapter.kt
- For E5, the adb page above again: the sections on connecting over Wi-Fi, fixing wireless connection issues, the Android 10 and lower way, port forwarding and installing an app.
- Run apps on a hardware device (Pair Devices Using Wi-Fi): https://developer.android.com/studio/run/device
- Developer options (Build number, Wireless debugging): https://developer.android.com/studio/debug/dev-options
- SDK Platform-Tools release notes (37.0.3 of November 2026; 33.0.3 of August 2022; 28.0.1 of September 2018): https://developer.android.com/tools/releases/platform-tools
- ADB Wi-Fi 2.0 announcement (9 September 2026): https://developer.android.com/blog/posts/introducing-fast-and-reliable-wireless-debugging-with-android-debug-bridge-adb-wi-fi-2-0
- adb developer notes (AOSP, main; the `docs/dev` listing showed commit aa505138): https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/dev/services.md and https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/dev/adb_wifi.md. `SERVICES.TXT` at the repository root answered 404
- adb source (AOSP, main), under https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/ : `daemon/services.cpp` (blob 152603cb), `adb.cpp` (a2406761), `adb_listeners.cpp` (c24016fb), `socket_spec.cpp` (5f0cb3f0), `services.cpp` (1c9ed70d), `sockets.cpp` (9a24ff08), `transport.cpp` (3c27f0dd), `client/commandline.cpp` (5cd3ab66), `sysdeps.h` (e973e0ef), `sysdeps_win32.cpp` (a2f7dab5), `daemon/main.cpp` (931b1702)
- libcutils `socket_inaddr_any_server` (source, AOSP main, blob 27c5333f): https://android.googlesource.com/platform/system/core/+/refs/heads/main/libcutils/socket_inaddr_any_server_unix.cpp
- `AdbDebuggingManager` (source, AOSP main, blob dcb25c24): https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/adb/AdbDebuggingManager.java
- AOSP commits 44899eeb (13 April 2018) and 3346339f (6 August 2019): https://android.googlesource.com/platform/system/core/+/44899eeb53eb6260c20891723709ab38ed246349 and https://android.googlesource.com/platform/system/core/+/3346339fcb89e3346eca8b49839aeb3f3826a6c2. Google bug 37066218, which the first names, did not render without signing in
- Community posts, not official (E5): https://communityforums.atmeta.com/discussions/dev-quest/quest-1-adb-bug-cannot-adb-reverse-over-wifi-tcpip/853003 (2 March 2021); https://github.com/omnileaf/omnileaf/issues/361 (9 October 2026); https://github.com/SumukhaK/Setu/issues/14 (4 December 2026); https://github.com/rwadada/Detour/pull/256 (9 October 2026)

PostgreSQL and pgvector:

- pg_restore 16: https://www.postgresql.org/docs/16/app-pgrestore.html
- pg_dump 16: https://www.postgresql.org/docs/16/app-pgdump.html
- Packaging related objects into an extension, 16: https://www.postgresql.org/docs/16/extend-extensions.html
- initdb 16: https://www.postgresql.org/docs/16/app-initdb.html
- Custom archive format (source, REL_16_STABLE): https://raw.githubusercontent.com/postgres/postgres/REL_16_STABLE/src/bin/pg_dump/pg_backup_custom.c
- Official postgres image (16.16 listed): https://hub.docker.com/_/postgres
- The image's entrypoint (source): https://raw.githubusercontent.com/docker-library/postgres/master/16/trixie/docker-entrypoint.sh
- pgvector control file and README (0.8.7): https://raw.githubusercontent.com/pgvector/pgvector/master/vector.control and https://raw.githubusercontent.com/pgvector/pgvector/master/README.md

Repository files read:

- `docs/decisions/2026-12-05-C-20-hosting-priced.md` and `docs/decisions/2026-12-05-C-21-proxy-and-container-findings.md`
- `backend/deploy/compose.yml`, `backend/deploy/Caddyfile`, `backend/deploy/README.md`
- `android/app/build.gradle.kts` (SDK levels)
- `backend/apps/*/migrations/` (search for vector indexes and the extension)

## Benjamin's rulings (7 December 2026)

Added by the orchestrator. `django-backend` designed the runbook, the backup job and the restore before building anything, reading the code and the records and changing nothing, and brought back the choices below. Benjamin ruled on each by dialog or in his own words, in the order given. The research above was running while he made the first five; where a finding bears on a ruling, the ruling says so.

1. **The local root certificate is Caddy's own, trusted narrowly** (C-21, S3-4a item 4). It is imported only into a dedicated Firefox profile used for CallReady alone, and bundled in the phone's debug build. It never goes into the Windows certificate store (item 8). The alternative put to him was a new root limited to the instance's names; by D3 above, limits placed on a root itself are documented as enforced only by Chrome and Edge, and by C3 Caddy has no setting for them. Firefox is the browser because its store belongs to its profile (D1); nothing documents that a root imported into Chrome's own certificate manager is trusted without the Windows store (D2).
2. **The runbook records all three ways the phone reaches the server; the home Wi-Fi way is built and kept shut.** The files it needs are built and tested, and `security-reviewer` reviews a device token crossing home Wi-Fi on paper. The port is not opened and no firewall rule is made until S4-2 can test it, because the app cannot reach any server before then. As he ruled it, USB with `adb reverse` was the first way used, since it opens nothing to the network; E5 later showed that this holds for this machine and not for the phone (ruling 8). **Later the same day he said that his phone's USB port is broken, carrying neither charge nor data, so the cable way is out for the real phone,** and with it installing a build by cable. He asked for that to be recorded here, for the runbook's "first way used" to be rewritten, and for `docs-researcher` to check whether `adb reverse` works over wireless debugging (E5 above) before he ruled on the firewall (ruling 8).
3. **The LAN address is added beside 127.0.0.1, not put in its place** (C-21, S3-4a item 3, which has a dated note). Read literally, the item replaced the loopback binding of the HTTPS port, which would have stopped the browser on this machine. The plain-HTTP port stays on 127.0.0.1 always, and no port is ever published on every interface. By A1 above, ports from a second Compose file are added to the first file's.
4. **Backups go to `%LOCALAPPDATA%\CallReady\backups`, the 14 newest sets are kept, and they are not encrypted while they stay on this machine.** Encryption is required before any copy leaves the machine (S3-4c). S3-4d reviews the local copies before real data is loaded. While Docker Desktop's disk image stays in its default place, the folder is on the same disk as the database, so a disk failure loses both until S3-4c.
5. **The throwaway stack of the proving run may be removed without asking again,** by the label-check procedure of his S3-2a ruling: at first twice, once between the backup and the restore and once at the end; then, after the reviews' first round changed the backup and the restore and they had to be proved again, any further removal in S3-4a on the same terms. The orchestrator stops only if the check shows something unexpected, and reports the lists afterwards.
6. **Docker Desktop's two broad inbound firewall rules are disabled by a step of his own in the runbook, before real data.** `security-reviewer` read the rules in S3-4a: both are enabled on the Public profile and allow any port from any address to Docker Desktop's backend program, so only the 127.0.0.1 binding and the pre-start check stand in front of them. The step saves the rules' state first and gives the command that restores it. S3-4d confirms they are off before real data is loaded. The alternatives put to him were to decide at S3-4d or to leave them enabled.
7. **S3-4a's build is committed with its backlog line left unticked, and the line is ticked in a second commit after his own steps.** The line includes steps only he can take: the real `deploy/.env` with the two provider keys, the Docker rules step, the real run, the Firefox profile and the browser checks, the two accounts, and registering the scheduled tasks.
8. **The firewall rule for the home Wi-Fi way.** He ruled in two parts, after the research on `adb reverse` over wireless debugging (E5 above). First, the first way used for his phone is wireless debugging with `adb reverse`, once he has tried it on the phone: E5 lists five checks, which are his own steps. Until then the way rests on adb's source code and not on documentation, and has not been tried on his phone. It needs no inbound firewall rule on this machine. By E5, while the reverse is up the phone listens on the port on every interface, so the reason ruling 2 gave for the cable way, that it opens nothing to the network, does not hold for `adb reverse` by cable or without one; and the reverse must be issued again whenever the connection drops. The home Wi-Fi way stays built and shut as the fallback. Second, the profile of the firewall rule for the home Wi-Fi way is decided only if that way is needed. C-21's item 3 words the rule on the Private profile. `security-reviewer` and `requirements-auditor` each read this machine's network as Public in S3-4a, on which a Private-profile rule does nothing. The reviewer counted 48 other inbound Allow rules that switching the network to Private would turn on, and recommends keeping the network Public with the rule limited to the HTTPS port, the phone's address, this machine's LAN address and Docker's program. Before the research Benjamin had said that if `adb reverse` did not work, the Wi-Fi rule would be the phone's only local way in and he would choose Private. The runbook's step names both options and is not decided.
9. **The phone test is not one of the steps that S3-4a's backlog tick waits for.** He runs it before S4-2 relies on that way. The backlog line asks that the runbook record how the phone reaches the server, and the app cannot reach any server before S4-2. He ruled this after the audit's second round found the runbook attributing it to him before he had said it. Reading Docker Desktop's disk-image location, a step of his in the runbook's section 1, is not one of ruling 7's steps either: by the orchestrator's reading, not his ruling, it belongs to S3-4d's review.
10. **After both reviews failed a second round: fix, `security-reviewer` confirms the fix of the backup defect alone, then commit.** The audit's second round failed on three sentences, and the security review's on a defect the first round's fixes had introduced ("What S3-4a built", below) and on additions to the phone checks. There was no third audit round: the orchestrator applied the auditor's replacement sentences.
11. **`adb reverse tcp:8443 tcp:8443` is his phone's way in (8 December 2026, after his phone test).** In his words: "I accept adb reverse tcp:8443 tcp:8443, which listens on every interface of the phone, as my phone's way in. The reverse is removed and Wireless debugging switched off after each session. The home Wi-Fi way stays built and shut, and no firewall rule is made. localhost stays in both .env lines." So the profile of the home Wi-Fi rule (ruling 8) needs no ruling: if that way is ever opened, it is his to rule then.

**Taken by the orchestrator as defaults under his go-ahead for S3-4a, from the builder's recommendations and the two reviews, and reported to him:**

- A backup holds the database, the uploaded files and the server's logs, which include the audit log. It leaves out the outbox, the proxy's two volumes, which hold the authority's key (C-21, S3-4a item 5), and `deploy/.env`. Since the reviews' first round it also leaves out the rows of the session table and the device-token table, which are live credentials.
- The server is paused while a backup is taken.
- The three scheduled commands run as tasks on the host that call into the running server container, with Django's checks kept.
- A restore deletes every device token and every session.
- The backup, restore and scheduling tool is one Python script that uses the standard library only, because Windows PowerShell 5.1 corrupts a native command's redirected binary output (G above).
- The runbook advises against loading the demo set into the local instance that will hold real data. The choice stays Benjamin's when he runs it.
- Every finding of the two reviews' two rounds was fixed in the ticket, the security review's observations included, because this instance will hold real data.

## What S3-4a built (7 December 2026)

Built by `django-backend`. This section rests on its reports, on the two reviews and on the files in the tree; the orchestrator ran none of it except where it says so. No route, schema or migration changed, by the builder's `makemigrations --check --dry-run` and the auditor's reading.

- **The runbook, `docs/deployment.md`.** "(B)" marks a step that is Benjamin's own: his secrets and passwords, the firewall, a certificate store, registering scheduled tasks. "(VM)" marks what changes at S3-4c. Its header lists the steps still to be taken by him and where the proving run differed from it on purpose.
- **`backend/deploy/ops.py`,** Python's standard library only, kept out of the image. Its subcommands are `make-env`, `ports`, `up`, `unpause`, `backup`, `verify`, `restore` and `run`. Every Docker call names the project `callready-hosted` and the Compose file, each Compose subcommand it uses has one fixed form, and it has no `down`, `rm`, `stop`, `restart`, `kill`, `volume` or `prune`: it removes no volume and no network, and the only containers it removes are its own one-off `run --rm` containers and, through `up -d`, a container Compose recreates because its configuration changed (run 11c). On the host, `backup` deletes complete sets older than the newest 14, and unfinished sets an earlier run left.
  - `make-env` writes `deploy/.env` from the example with a new database password and `SECRET_KEY`, prints neither, and refuses if the file exists.
  - **The pre-start check,** run by `ports` and by `up`. It refuses when a `CALLREADY_` or `COMPOSE_` variable is set in the session, which every subcommand that calls Docker now refuses before it runs anything; when a line of `deploy/.env` is a bare name, starts with `export`, holds a `$` outside single quotes, holds a quote that does not close on its line, is written `NAME: value`, sets the registration switch, or sets `VOYAGE_BASE_URL`, `FLM_BASE_URL`, a `COMPOSE_` name or a `CSRF_TRUSTED_ORIGINS` that is not empty; when one of the three values pasted into the Caddyfile is not in its safe form; and when anything is published beyond 127.0.0.1, unless the LAN file is in use. It prints the published ports and, as a warning, the names of variables that `.env.example` does not have. It never prints a value. `backup` and `restore` run its `deploy/.env` part too, before any Docker call, because both start one-off containers that read that file; `security-reviewer` asked for this when it confirmed the fix of the backup defect. It exists because a bare `docker compose config` prints the database password (A2), and it is how C-21's S3-4a item 9 is met.
  - `up` runs that check and then starts the stack, in one process, so nothing is started between the check and the start. The runbook starts the stack no other way. It was added after `security-reviewer` found that the runbook ran the check before the first start only, and not before the `up -d` of sections 8, 16 (undo), 19 and 21.
  - `backup` pauses the server and, inside the pause, records a fingerprint of the instance, dumps the database in PostgreSQL's custom format without the rows of the session and device-token tables, and copies the uploaded files and the logs. It reads the dump back in full, records a hash of each file in a manifest, and applies the retention. It refuses a destination inside a checkout or under a OneDrive folder. Each step inside the pause has a time limit. A marker file marks the pause, and `up`, `run` and `unpause` free a paused server once no marker younger than 105 minutes exists. The fingerprint is taken with Django's checks skipped, so that no call to the provider is made inside the pause. A backup fails, keeping no set, when its fingerprint names another database than the database container's own or counts another number of tables than the dump lists.
  - `verify` and `restore` refuse a set whose manifest does not list exactly its three files or does not carry its own folder's name, a set with a file whose hash differs, and a set whose dump does not match the database name and the table counts its manifest records. `security-reviewer`'s second round had made a set that could never be restored, by setting `CALLREADY_DB_NAME` in the session: the fingerprint, taken in a one-off container since the first fix round, followed the variable, and the dump did not; the backup and `verify` both called the set whole. The session refusal above and these checks are the fix.
  - `restore` refuses, writing nothing, when the server container is anything but absent, created or exited, when the target is not empty, or when the target's AI provider, embedding model or vector width differs from the backup's (D-131). It checks every member of each tar and extracts a new tar it writes from the checked members, never the set's own. Its order is: the database, then `after_restore`, the embedding check, the row counts, the uploaded files, the logs, the count of stored files, and `migrate`. The runbook's section on restoring says what has been written when each step fails.
  - `run` runs one of the three scheduled commands in the server container.
- **Two management commands** in `backend/apps/core/management/commands/`. `deployment_fingerprint` prints the provider, the embedding model, the vector widths, the applied migrations and row counts, and no address, file name or secret. `after_restore` deletes every device token and every session and needs `--confirm`.
- **`backend/deploy/register_schedules.ps1`** registers four tasks: the backup daily at 03:30, `aggregate_knowledge_gaps` daily at 02:00, `clearsessions` daily at 04:00 and `retry_meeting_summaries` hourly. It stores no password. The test suite never runs it (D-107).
- **`backend/deploy/compose.lan.yml`** adds the LAN address beside the loopback mapping of the HTTPS port (ruling 3), and `backend/deploy/Caddyfile` gained one line for `default_sni`, empty unless the Wi-Fi way is in use (C1).
- **Tests,** none of which starts Docker: `test_deployment_commands.py`, `test_hosted_operations.py`, `test_hosted_schedule_script.py` and `test_deployment_runbook.py` in `backend/apps/core/tests/`, and additions to `test_hosted_deployment_files.py`. No endpoint was added, so no dual-role case is owed.

**Choices the builder made that no ruling covers:** a backup takes a lock file, treated as stale after 6 hours; a leftover unfinished set is deleted by the next backup; a restore puts the old logs in their own folder and not over the current ones; a restore refuses a target with an older PostgreSQL major version, and a backup whose rows were embedded by another model than the target's; the dump is written to a pipe and restored from one (F1); the tasks' time limits are 120, 50, 120 and 30 minutes, and the steps inside a backup's pause may take 95 minutes in all; the manifest's format is 3, and a set in an earlier format, which only the proving run made, is refused; `after_restore` is run with Django's checks skipped, so that it runs on a database the start-up checks would refuse; the copy of the root certificate is a `.pem` file under `%LOCALAPPDATA%\CallReady`, because Windows opens a `.crt` file in a viewer that offers to install it.

## The proving run (7 December 2026)

Run by `django-backend` on a throwaway `callready-hosted` stack on this machine: loopback only, secrets made by `make-env`, no provider keys, two synthetic accounts on `example.com`, and the demo set loaded without indexing. Its logs were kept outside the repository and are not committed; the runbook cites them by run number. The backup and the restore were proved three times: before the reviews (runs 01 to 23), again after the first fix round changed them (runs 24 to 31), and a last time with the code as committed (runs 33 to 37). The orchestrator saw the builder's reports, the reviewers' reports and the output of its own removals, and made one request of its own, named below.

- **The image** was rebuilt in 5 to 6 seconds with the dependency layers cached.
- **The first migrate** ran with empty provider keys and reported only the warning that the provider is not configured. The fingerprint then showed the `anthropic` provider, `voyage-4` and a width of 1024 in both vector columns.
- **Through the proxy:** `GET /api/auth/lockout-policy` said `"registration_open": false`, `POST /api/auth/register` answered the 403 with `registration_closed`, and plain HTTP answered 308. No `Strict-Transport-Security` header was sent: the builder's first log shows a filtered set of headers, the orchestrator's own request to the restored throwaway stack printed every header and none of that name, and the builder's run 24 printed them unfiltered with the same result. This is the check C-21 lists for S3-4d as item 6, run here on the throwaway stack.
- **`REGISTRATION_OPEN` in `deploy/.env` (C-21, S3-4a item 12).** With `REGISTRATION_OPEN=True` and the whole stack up, the server's restart count reached six in about 25 seconds, and its log held `hosted.E007`. Each of these lines was refused with `hosted.E007`: `=True`, `=yes`, `="true"`, `='yes'`, `export REGISTRATION_OPEN=1`, and `=True # a comment`. For these the server did not refuse and registration stayed closed: `=True#no-space`, the lower-case name `registration_open=true`, and `='$NAME'` in single quotes. Since the fix round the pre-start check refuses the switch in `deploy/.env` before the server is started at all.
- **A session variable reaches the server through `deploy/.env`.** A bare `REGISTRATION_OPEN` line, and a value `$NAME`, each took the value from the PowerShell session on Compose 5.7.0: refused with `hosted.E007` when the session held a true value, and closed when it held none. That settles for this machine the contradiction A4 records. It holds for any setting written that way, which is why the pre-start check now refuses such lines; run 25a showed it refusing a bare name, an `export` line and a `$` value, each before anything was started.
- **The pause (A3).** `exec` into the paused server failed with exit 1, a one-off `run --rm` of the same service worked, and a request through the proxy got no reply within 5 seconds. With the fingerprint taken inside the pause, the second backup paused the server for at most 7.8 seconds, with no provider keys set; with Django's checks skipped for the fingerprint, as now built, a later backup paused it for at most 6.6 seconds (run 33d).
- **The home Wi-Fi mechanism,** with 127.0.0.2 standing in for a LAN address so that nothing left loopback: the proxy published the third mapping, `https://127.0.0.2:8443` answered with the certificate `default_sni` chose, and starting the stack again without the LAN file took the mapping away (A1's open point). No firewall rule was made and no LAN address was bound.
- **Bad sets refused (run 25f).** A set whose manifest lists no files, a set whose manifest carries another name, and a set whose tar holds a bad header followed by a link were each refused by `verify` and by `restore --check-only` before any Docker call. `security-reviewer` had shown in the first round that the first passed `verify`, and that GNU tar extracts what follows a bad header at which Python's reader stops.
- **The restore refused twice and wrote nothing each time (runs 16 and 17, before the fix round):** with `AI_PROVIDER=flm`, and with `VOYAGE_MODEL=voyage-4-lite`, which has the same width, so the start-up check alone would only have warned. After each the database held no table and the media and logs volumes were empty. The refusal for another provider was shown again with the code as committed, on an empty target, which stayed empty (run 35b). The one for another model of the same width was not run again on the stack; the fake-runner tests cover it.
- **The restore, in the order as now built (runs 27 to 31).** Into new volumes it took 28 seconds. The dump held no session or device-token rows, so `after_restore` deleted none. It matched the state captured before the backup: the row count and a checksum of the rows of each of the 34 other tables, the name and SHA-256 of the 6 uploaded files, and the embedding model of the stored vectors (5 synthetic chunks and 1 knowledge-gap entry, made for this run). Through the proxy a new sign-in answered 200, the device token and the session cookie from before the backup each answered 401, and the 6 downloads had the hashes they had before. The first restore (runs 18 to 21), in the earlier order and from a dump that held those rows, deleted 1 device token and 3 sessions and matched in the same way.
- **The backup defect of the second security round, on the stack (runs 33a to 33d).** With `CALLREADY_DB_NAME=postgres` set in the session, `backup`, `ports`, `up`, `unpause`, `verify`, `restore --check-only` and `run` were each refused with nothing run: no destination folder, no pause marker, and no pause of the server in Docker's own events. A normal backup then verified, its manifest recording the same database name twice and 36 tables in the dump and in the fingerprint; sets in the earlier formats were refused.
- **The restore with the code as committed (runs 34 to 37).** A new backup paused the server for at most 6.0 seconds and verified; its manifest is in format 3 and equals the capture taken just before it in every field. After the orchestrator's removal, the restore into new volumes took 29 seconds, deleted no device token and no session because the dump held none, and matched the capture: every field of the fingerprint but the two credential tables' counts, the row count and row checksum of each of the 34 other tables, and the name and SHA-256 of the 6 uploaded files. Through the proxy a new sign-in answered 200, the device token and the session cookie issued before the backup each answered 401, the 6 downloads had their earlier hashes, registration was closed, plain HTTP answered 308, and no `Strict-Transport-Security` header was sent.
- **A new proxy volume makes a new root certificate.** After the first restore the old root no longer verified the server, and after the second the new root differed from the old one, so whatever trusts the root must be given the new one.
- **Removals.** The orchestrator removed the throwaway stack by the label check of ruling 5: four times: between the first backup and the first restore; after the reviews' first round, before the second restore; after their second round, before the last restore; and at the end, before S3-4a was committed. Each time the check listed three containers, six volumes and two networks under `callready-hosted`, as the builder's inventory did, and nothing of the `callready` project or of the other checkouts was touched. After the last removal the orchestrator deleted the throwaway `deploy/.env`, the scratch copies of the synthetic passwords, tokens, certificates and backup sets, the reviewer's scratch folder, and the empty `%LOCALAPPDATA%\CallReady` folder that the proving backups had made for their pause marker. The builder's logs, which the runbook cites by run number, were kept outside the repository.

**Not run, and marked "not established" in the runbook:** Benjamin's own steps (ruling 7); anything on a phone; binding an address the machine does not hold (A5); a paused container across a restart of Docker Desktop; what the Docker command returns with Docker Desktop stopped; whether a Docker Desktop update turns its firewall rules back on (B1).

## Benjamin's own steps and his phone test (8 December 2026)

Added by the orchestrator. Benjamin followed `docs/deployment.md` on his real instance, guided by another session, and reported to this one. What follows is his report unless it says the orchestrator saw it.

### His steps (ruling 7)

- **He reported all of them done:** the fresh-start check and Docker Desktop's rules step, `make-env` and the two provider keys, the real run, the Firefox profile and the browser checks, the two accounts, and registering the tasks.
- **What the orchestrator saw on 8 December 2026,** reading and changing nothing: the three `callready-hosted` containers up, with only the proxy publishing, on 127.0.0.1 ports 8443 and 8080; the six volumes; four scheduled tasks registered, the hourly one having run once with result 0 and a repetition of one hour; and his root `.pem` copy and the saved firewall-rule file under `%LOCALAPPDATA%\CallReady`. It did not read `deploy/.env`, the accounts, or the firewall rules themselves.
- **So S3-4a's backlog line is ticked in the ticket's second commit.**
- **Still open, in his words:** "The first nightly backup has not run yet. It is due at 03:30, and Docker Desktop must be running and you logged on at that time." And: "Your real data still waits. S3-4d, the security check of this local setup, comes before you load your resume, job ads or contacts." [8 December 2026, S3-4d: the second is closed by C-25. Benjamin started the backup task by hand and `ops.py verify` called its set whole; the first scheduled nightly run was still to come.]

### The phone test (the runbook's section 15), with the phone's browser

- **Check 0.** Android 16; platform-tools 37.0.1.
- **Check 1: pass.** `adb reverse tcp:8443 tcp:8443` over wireless debugging was accepted and listed, and `https://localhost:8443/api/auth/lockout-policy` in the phone's browser showed `"registration_open":false` past the certificate warning. Without `https://` typed out, the phone got "Client sent an HTTP request to an HTTPS server". Before `localhost` was added to `CALLREADY_SITE_ADDRESS` and `ALLOWED_HOSTS`, it got "This site can't provide a secure connection".
- **Check 2.** Screen locked: the connection and the reverse both survived. Wi-Fi off and on: both were lost; Wireless debugging switched itself off and had to be turned on again; the connect port changed; reconnecting needed no new pairing. After the reconnect, the dead entry stayed listed as offline for a short while; while it was listed, `adb reverse` and `adb reverse --list` failed with "more than one device/emulator"; it then cleared by itself, and `adb disconnect` on it answered "no such device". How long it stayed was not measured, and this was seen once. `adb kill-server`: both were lost, and adb did not reconnect by itself.
- **Check 3.** With `tcp:8443`, `ss -ltn` on the phone showed `*:8443`, and the port answered at the phone's Wi-Fi address from this PC. The loopback form was refused: `adb reverse tcp:localhost:8443 tcp:8443` gave "Invalid source port: 'localhost:8443'". So that form does not exist on this adb, although E5 read adb's source as allowing it. The phone has no global IPv6 address on Wi-Fi and has two on mobile-network interfaces. The test from a device outside the home network was not run.
- **Check 4.** It does not apply today: the phone runs Android 16, not 17. The app's own request still waits for S4-2's debug build.
- **Check 5: pass.** With both `adb.exe` inbound rules disabled, connect, reverse, the phone's page and pairing all worked, and Windows showed no prompt. He is leaving those two rules off.
- **Check 6: pass.** After `adb reverse --remove-all` and `adb disconnect`, port 8443 at the phone's address refused. The phone's paired-devices list shows only this PC.
- **His decision** is ruling 11.

So E5's two source readings were tested on one phone: `adb reverse` works over wireless debugging, and while the reverse stands the phone listens on every interface. Its third, that `tcp:localhost:PORT` binds the phone's loopback only, could not be tried, because adb refused the form. `security-reviewer` asked in S3-4a to see check 3's result before S4-2 relies on this way; that is C-21's item for S4-2.

### Gaps he found in the runbook, corrected in the second commit

- **Section 3:** the block lost `$backend` when it was moved to an elevated window, and its read-back table was cut off in a window of normal width.
- **Section 9:** it assumed Firefox was installed; he had to install it.
- **Section 11, the browser checks:** it never said how to start the development servers, or that the development database is separate and needs its own account; and it signed in before section 12 had made the accounts. The accounts are now section 11 and the browser checks section 12.
- **Section 15:** adb is not on PATH on this machine, but under the Android SDK's platform-tools folder; and the connect port is not the pairing port, and changes after a reconnect.
