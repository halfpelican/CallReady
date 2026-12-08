# C-20: hosting priced: one VM against the managed alternative (S3-1)

Date: 2026-12-05
Decided by: Benjamin, on 5 December 2026, as to the design only (C-03, "Addition, S3-1"). Researched by `docs-researcher`
Status: Findings. Benjamin settled the design on 5 December 2026 and deferred the provider, region and machine size to go-live; see "Benjamin's decision" below and C-03
Affects: CR-07, C-03, S3-1 to S3-6 (S3-4 is now S3-4a to S3-4d). No code changes. No cloud resource, account or project was created, and gcloud was not run

## What was asked

S3-1, as C-03's "What settles it" section sets it: price C-03's choice against the managed alternative C-03 names, from current official pricing, for one user, in an Australian region.

- **Option A (C-03):** one small VM running Docker Compose with three containers: Django behind a production WSGI server, PostgreSQL 16 + pgvector, and an HTTPS reverse proxy that gets its certificate automatically.
- **Option B:** Cloud Run for Django, Cloud SQL for PostgreSQL 16 with pgvector, Cloud Storage for files and backups, plus the HTTPS, secrets and scheduling pieces it needs.
- **Context only:** a few price points from other providers.
- **Fit:** the limits that could rule an option out or add work.
- **Hostname:** what a hostname costs for each option.

## Benjamin's decision (5 December 2026)

Benjamin read these findings and ruled the same day. The ruling is recorded in C-03, "Addition, S3-1"; this section says how it bears on the rest of this note.

- **The design is settled:** one VM running Docker Compose, option A's shape.
- **No provider, region or machine size is chosen, and nothing is provisioned.** He runs the same Compose setup on his own machine until he goes live. The recommendation below, an e2-medium in Melbourne, is not taken up: he has already used Google Cloud's trial, so the credit does not apply, and at about US$39 a month that VM is too expensive for him.
- **Three things are checked again before go-live, with current prices (S3-4b):** whether a VM smaller than 4 GB is enough once sync is capped at one in flight per user, and what it costs in Sydney or Melbourne; the flat-rate VM's backup and firewall details; and whether a private link between the phone and his own machine could replace a public server for syncing, and what that would mean for CR-07.
- **What CR-07 means until go-live** is stated in C-03's addition: it is not met and not claimed until the deploy (S3-4c) and the security pass (S3-5).

The backlog's S3-4 was split after this note was written. Where the sections below say S3-4, read:

- **S3-2's points apply now,** to the Compose setup on his machine.
- **S3-4a, now:** the runbook, the local run, the host's scheduled commands, and a local backup with one restore.
- **S3-4d, before go-live:** `security-reviewer` checks the local setup before real data goes into the local instance.
- **S3-4c, at go-live:** the machine, the firewall, the network tier, the domain and its record, the storage bucket and the snapshot schedule. The server is deployed empty or with the synthetic demo set, and one restore from its own backups is proved.
- **S3-5's list waits for go-live.**
- **S3-6, after S3-5:** the local database and media are restored onto the server, unless Benjamin starts empty. Where a section below says "before real data goes in (S3-6)", this is the order meant.

## How the prices were read

- **Where the Australian figures come from.** Google's pricing pages draw their regional tables with script. As fetched, they carried either no figures or the default region's (Iowa, us-central1), and Compute Engine's general-purpose pricing page was over the 10 MB fetch limit. So every Australian figure comes from Google's own SKU catalogue (`https://cloud.google.com/skus`), filtered by SKU name. The catalogue lists the list price per region.
- **How the pages were read.** The catalogue and several pricing pages were read through a public text-rendering service (`r.jina.ai`) that runs the page's script. The figures are the pages' own, and each source below is cited by its Google URL.
- **What the prices are.** All Google prices are USD list prices, on demand, before tax. "Prices shown on Google Cloud SKUs don't include taxes", and "Google Cloud usage by customers in Australia is subject to 10% GST". Add 10% to every Google total in this note.
- **A month is 730 hours,** Google's own convention.
- **Exchange rate: AUD = USD / 0.6604.** That is 0.6604 USD per AUD, the Reserve Bank of Australia's rate for 4 December 2026. It was the latest on the RBA's exchange-rates page when read on Saturday 5 December 2026.
- **Every page was read on 5 December 2026.** Most show no last-updated date. Where a page gives one, it is in Sources.

## The workload assumed

Every figure below rests on these assumptions. Change one and the lines it drives change.

| Assumption | Value | Drives |
|---|---|---|
| Hours | 730 a month, always on (the VM, a warm Cloud Run instance, Cloud SQL) | compute |
| Database | 2 GiB: PostgreSQL 16 + pgvector at 1024 dimensions | Cloud SQL storage and backups; the dumps |
| Uploaded files | 5 GiB in total; one file up to 50 MiB (`MAX_UPLOAD_BYTES`) | disk, bucket |
| Data used on the VM's disk | about 15 GiB: OS, images, database, files | boot disk, snapshots |
| Outbound traffic | 3 GiB a month: the web app, sync replies, downloads, and requests to Anthropic and Voyage. Their replies are inbound, and inbound is free | egress |
| Requests | about 10,000 a month | Cloud Run requests |
| Cloud Run active time | about 15,000 instance-seconds a month at 1 vCPU and 2 GiB: ordinary requests, asks of tens of seconds, uploads and cold starts | Cloud Run, request-based billing |
| Scheduled commands | about 790 runs a month of about 30 s each: `retry_meeting_summaries` hourly (D-125), `aggregate_knowledge_gaps` daily (D-107), a session clean-up daily, a backup nightly | Cloud Run jobs |
| Backups kept | 7 daily snapshots, 14 nightly dumps of about 0.3 GiB compressed, and one copy of the uploaded files | snapshots, bucket |
| Sync reply at the account limits | more than 1 GB of memory for one request (C-12, "Known and accepted"). Stage 3 is to allow one in flight per user and set a cap for the whole server (C-12, "For later tickets") | machine size; Cloud Run's memory and response limits |

## Option A priced: one VM with Docker Compose (C-03)

### Unit prices (SKU catalogue)

| Item | Sydney (australia-southeast1) | Melbourne (australia-southeast2) |
|---|---|---|
| E2 vCPU ("E2 Instance Core") | $0.03095064 per vCPU-hour | $0.026308 per vCPU-hour |
| E2 memory ("E2 Instance Ram") | $0.00414759 per GiB-hour | $0.003525 per GiB-hour |
| Balanced persistent disk | $0.135 per GiB-month | $0.135 per GiB-month |
| Standard persistent disk | $0.054 per GiB-month | $0.054 per GiB-month |
| Snapshot storage ("Storage PD Snapshot") | $0.062 per GiB-month | $0.065 per GiB-month |
| Cloud Storage, Standard class | $0.023 per GiB-month | $0.023 per GiB-month |
| External IPv4 address in use on a standard VM | $0.005 per hour (a global SKU) | the same |
| Internet egress, Premium Tier, to any destination except China | $0.19 per GiB for the first 1,024 GiB | the same |
| Internet egress, Standard Tier | first 200 GiB a month free, then $0.12 per GiB | the same |

- **Melbourne's E2 rates are about 15% below Sydney's.**
- **E2 is offered in all three zones of each region.**

### Machine sizes

| Machine | vCPU | Memory | Sydney, per month | Melbourne, per month |
|---|---|---|---|---|
| e2-small | 2 shown to the OS, 0.5 vCPU of CPU time | 2 GB | $17.35 | $14.75 |
| e2-medium | 2 shown to the OS, 1 vCPU of CPU time | 4 GB | $34.70 | $29.50 |
| e2-standard-2 | 2 | 8 GB | $69.41 | $59.00 |

- **How each price is worked out.** e2-standard-2 is 2 times the vCPU rate plus 8 times the memory rate, times 730 hours. The shared-core e2-small and e2-medium are worked out the same way, from their fractional vCPU (0.5 and 1.0) and their documented memory.
- **The shared-core prices are my arithmetic.** The documentation says shared-core types "have a predefined price that includes both vCPUs and memory", and that price could not be read for Australia (see "What could not be verified").
- **Bursting.** A shared-core vCPU can burst to 100% "for short periods": 60 s on e2-small and 120 s on e2-medium, at no extra charge.
- **No discount for running all month.** E2 is not on the list of machine series that get sustained use discounts.

**The smallest safe size is e2-medium.**

- **e2-small cannot hold the load.** Its 2 GB would have to hold the OS, PostgreSQL, Waitress with 24 threads (D-85), the proxy, and a sync reply that needs more than 1 GB at the limits (C-12).
- **e2-medium can hold one such reply,** in 4 GB, provided Stage 3 builds the cap of one sync in flight per user and a small cap for the whole server, as C-12 already asks.
- **e2-standard-2 leaves room** for two or three such replies at once, and for growth.
- **e2-micro (1 GB) is out.**
- **This is an estimate, not a measurement.** It rests on C-12's figures. S3-2 and S3-5 measure. [6 December 2026, S3-2b: measured on Benjamin's laptop through the proxy, at the account limits with every optional text empty and nothing linked: the reply is 108,814,001 bytes, and with S3-2b's changes one sync peaked at about 1.32 GB in the server process and 1.42 to 1.51 GB for its container. Not yet measured on e2-medium. See C-12, "Addition, S3-2b" and "What S3-2b built".]

### Monthly total at e2-medium

All figures in USD unless marked AUD.

| Line | Sydney | Melbourne | Basis |
|---|---|---|---|
| VM, e2-medium | 34.70 | 29.50 | above |
| Boot disk, 30 GiB balanced persistent disk | 4.05 | 4.05 | 30 x 0.135 |
| Static external IPv4 address, in use | 3.65 | 3.65 | 730 x 0.005. See the IPv4 note below |
| Snapshots: daily, 7 kept, stored in the disk's own region | 1.12 | 1.17 | about 18 GiB stored: one full copy of 15 GiB plus six increments |
| Nightly dump and file copy to a Cloud Storage bucket in the same region | 0.24 | 0.24 | about 10 GiB x 0.023, with soft-deleted copies; operations under 1 cent |
| Egress, 3 GiB, Premium Tier | 0.57 | 0.57 | 3 x 0.19. Standard Tier makes this 0 |
| **Total, USD** | **44.33** | **39.18** | |
| Total, AUD | 67.13 | 59.33 | / 0.6604 |

### Monthly total by machine size

The lines other than the VM add $9.63 in Sydney and $9.68 in Melbourne.

| Machine | Sydney, USD | Sydney, AUD | Melbourne, USD | Melbourne, AUD |
|---|---|---|---|---|
| e2-small | 26.98 | 40.85 | 24.43 | 36.99 |
| e2-medium | 44.33 | 67.13 | 39.18 | 59.33 |
| e2-standard-2 | 79.04 | 119.69 | 68.68 | 104.00 |

- **What the totals leave out:** GST (add 10%) and the hostname (below).
- **A standard persistent disk instead of a balanced one** saves $2.43 a month. It is slower, so it is not advised for a database.

### Notes that change these figures

- **The external IPv4 address is charged even while in use:** $0.005 an hour ($3.65 a month) on a standard VM, and $0.0025 an hour on a Spot VM. A static address reserved but not attached costs $0.01 an hour.
- **Two official sources disagree about the address's free allowance.**
  - The network pricing page says "Both static and ephemeral IP addresses assigned to standard VM instances are offered with a free tier. This free usage is limited to one hour per month per account."
  - The SKU catalogue shows the first tier of "External IP Charge on a Standard VM" as free "for 0 month to 1 month, per 1 month per account".
  - If the catalogue is right, one VM's address costs nothing. The tables budget the charge.
- **Free tier and credit.**
  - **New accounts get "$300 in free Welcome credit which is valid for 90 days".** That covers the first three months of option A at any size above. [Correction, 5 December 2026: Benjamin has already used Google Cloud's trial, so this credit does not apply to him.]
  - **The always-free VM is not offered in Australia.** It is one e2-micro, in us-west1, us-central1 or us-east1 only. The 30 GB-months of standard disk are listed with that same VM offer, and Cloud Storage's free 5 GB is "US regions only".
  - **The free egress excludes Australia:** 1 GB "from North America to all region destinations (excluding China and Australia)".
  - **So for an Australian VM the always-free tier gives nothing** except Standard Tier's 200 GiB of egress.
- **Snapshots leave Australia by default.** "If your source disk is in australia-southeast1, the default snapshot storage location is in the asia multi-region." A snapshot stored in another region also incurs network charges. Set the snapshot location to the disk's own region; the tables assume that.
- **Cloud Storage soft delete is on by default.** "Soft delete is enabled by default for all buckets that support it, with a default retention duration of 7 days", and "Soft-deleted objects continue to accrue storage charges until their retention period expires." It is included in the 10 GiB above.

### Hostname and HTTPS for option A

The proxy can get a public certificate only for a name. Caddy, for example, serves HTTPS automatically when:

- "your domain's A/AAAA records point to your server";
- ports 80 and 443 are open from outside;
- its data directory is writable and persistent.

It then gets certificates from Let's Encrypt or ZeroSSL and "keeps all managed certificates renewed". For a bare IP address it serves a self-signed certificate.

The choices for the name:

- **A registered domain (advised).** At Porkbun a .com costs $11.81 a year to register and the same to renew: about $0.98 a month, or AUD 17.88 a year. A .au costs $12.67 a year and a .com.au $13.70 at the regular price. WHOIS privacy is included. This is one registrar's own price list, and others differ.
- **A free dynamic-DNS name, such as a DuckDNS subdomain.** It is free, but the name belongs to a third party, whose page makes no statement about reliability. The phone's server address is set in build configuration, so a change of name later means a new build of the app.
- **A certificate for the bare IP address.** Only Let's Encrypt's `shortlived` profile (160 hours) allows IP identifiers, and its page does not say IP certificates are generally available. Not advised.

## Option B priced: Cloud Run + Cloud SQL + Cloud Storage

The prices are the same in Sydney and Melbourne. Both are Cloud Run Tier 2 regions, and the Cloud SQL and Cloud Storage SKUs read identically for both.

### Unit prices (SKU catalogue and pricing pages)

| Item | Price |
|---|---|
| Cloud Run, request-based billing, Tier 2, vCPU while serving | $0.0000336 per vCPU-second |
| Cloud Run, request-based billing, Tier 2, memory while serving | $0.0000035 per GiB-second |
| Cloud Run, request-based billing, Tier 2, idle minimum instance | $0.0000035 per vCPU-second and $0.0000035 per GiB-second |
| Cloud Run, requests | $0.40 per million; one rate, not split by tier |
| Cloud Run, instance-based billing (australia-southeast1 and -2) | $0.0000216 per vCPU-second, $0.0000024 per GiB-second |
| Cloud Run jobs (australia-southeast1 and -2) | $0.0000216 per vCPU-second, $0.0000024 per GiB-second |
| Cloud Run free tier, request-based billing | 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests a month |
| Cloud Run free tier, instance-based billing | 240,000 vCPU-seconds and 450,000 GiB-seconds a month |
| How the free tier is applied | "applied as a spending based discount using Tier 1 pricing", and "aggregated across projects by billing account". Worth at most $6.02 a month on request-based billing and $5.22 on instance-based billing; the Tier 1 rates and the arithmetic are below the table |
| Cloud SQL for PostgreSQL, db-f1-micro (shared vCPU, 0.614 GB) | $0.0142 an hour ($10.37 a month) |
| Cloud SQL for PostgreSQL, db-g1-small (shared vCPU, 1.7 GB) | $0.0473 an hour ($34.53 a month) |
| Cloud SQL for PostgreSQL, Enterprise edition, smallest dedicated type, db-custom-1-3840 | $0.0558 per vCPU-hour + $0.0095 per GiB-hour = $66.74 a month |
| Cloud SQL SSD storage, zonal | $0.2295 per GiB-month |
| Cloud SQL backups | $0.108 per GiB-month |
| Cloud SQL IPv4 address | $0.0135 an hour ("IP address reservation"). The pricing page charges an IPv4 address "while idle", and does not define idle |
| Cloud Storage, Standard class | $0.023 per GiB-month |
| Secret Manager | $0.06 per active secret version a month. The first 6 versions and 10,000 accesses a month are free per billing account |
| Cloud Scheduler | $0.10 per job per 31 days. 3 jobs a month are free per billing account |
| Artifact Registry | $0.10 per GiB-month after the first 0.5 GiB |
| Global external Application Load Balancer | $0.025 an hour for the first 5 forwarding rules ($18.25 a month). Data processing is $0.008 per GiB in Iowa; the Australian rate was not seen |
| Egress | $0.19 per GiB. This is an assumption: the Sydney Premium Tier rate (see "What could not be verified") |

How the free-tier values are worked out:

- **The Tier 1 rates.** The Cloud Run pricing page gives these as its default USD rates, and says the free tier is "based on us-central1 pricing". us-central1 (Iowa) is a Tier 1 region on the Cloud Run locations page.
  - Request-based billing: $0.000024 per vCPU-second, $0.0000025 per GiB-second, and $0.40 per million requests.
  - Instance-based billing: $0.000018 per vCPU-second and $0.000002 per GiB-second.
- **Checked against the SKU catalogue where it loaded.** The instance-based pair matches "Services CPU (Instance-based billing) in us-central1" ($0.000018 per second) and "Services Memory (Instance-based billing) in us-central1" ($0.000002 per GiB-second). The catalogue's Tier 1 request-based rows did not load, so those three rates rest on the pricing page alone.
- **Request-based:** 180,000 x 0.000024 = $4.32, plus 360,000 x 0.0000025 = $0.90, plus 2,000,000 x $0.40 per million = $0.80, a total of $6.02.
- **Instance-based:** 240,000 x 0.000018 = $4.32, plus 450,000 x 0.000002 = $0.90, a total of $5.22.
- **What the shapes use.** The discount cannot exceed what is used: B-zero uses $0.61 of it, and B-warm uses all $5.22.

### Two shapes

- **B-zero:** request-based billing, scaled to zero, db-f1-micro, and the free `run.app` address. It is the cheapest shape. It needs the code changes listed under "Fit and limits" before it can run CallReady, and it uses a Cloud SQL type that Google says not to use in production.
- **B-warm:** one instance always on, on instance-based billing so that background threads get CPU, with at most one instance, and db-g1-small. It is the nearest thing to option A. It still needs the changes for uploads, the sync reply, file storage and logging.

All figures in USD unless marked AUD.

| Line | B-zero | B-warm | Basis |
|---|---|---|---|
| Cloud Run vCPU | 0.50 | 56.76 | B-zero: 15,000 s x 0.0000336. B-warm: 2,628,000 s x 0.0000216 |
| Cloud Run memory, 2 GiB | 0.11 | 12.61 | B-zero: 30,000 GiB-s x 0.0000035. B-warm: 5,256,000 GiB-s x 0.0000024 |
| Cloud Run requests | 0.00 | 0.00 | 10,000 x $0.40 per million is under 1 cent |
| Cloud Run free tier | -0.61 | -5.22 | the spending discount, as above |
| Cloud SQL instance | 10.37 | 34.53 | db-f1-micro / db-g1-small |
| Cloud SQL storage, 10 GiB SSD | 2.30 | 2.30 | 10 x 0.2295 |
| Cloud SQL backups, about 3 GiB billed | 0.32 | 0.32 | 7 kept; each after the first is incremental |
| Cloud Storage, the files, 6 GiB with soft-deleted copies | 0.14 | 0.14 | 6 x 0.023 |
| Cloud Storage, a backup copy of the files, 5 GiB | 0.12 | 0.12 | 5 x 0.023 |
| Cloud Run jobs for the scheduled commands | 0.57 | 0.57 | 23,700 s at 1 vCPU and 1 GiB. No free tier counted |
| Cloud Scheduler, 3 jobs | 0.00 | 0.00 | inside the free 3 |
| Secret Manager, up to 6 secrets | 0.00 | 0.00 | inside the free tier |
| Artifact Registry, about 1.5 GiB of images | 0.10 | 0.10 | 1 GiB billed x 0.10 |
| Egress, 3 GiB | 0.57 | 0.57 | 3 x 0.19 |
| **Total with the run.app address, USD** | **14.49** | **102.80** | |
| Total with the run.app address, AUD | 21.94 | 155.66 | / 0.6604 |
| Load balancer, for a custom domain | +18.25 | +18.25 | |
| **Total with a custom domain, USD** | **32.74** | **121.05** | plus the domain itself, as for option A |
| Total with a custom domain, AUD | 49.58 | 183.30 | / 0.6604 |

Variants:

- **A warm instance on request-based billing,** with one minimum instance: idle time costs $27.59 instead of $64.15, so B-warm comes to about $66.24. It removes cold starts, but background threads still get no CPU after the response.
- **4 GiB instead of 2 GiB,** for sync replies at the limits: $12.61 more on B-warm.
- **The smallest dedicated Cloud SQL type (db-custom-1-3840) instead of db-g1-small:** $32.21 more.
- **The $300 credit** covers B-zero entirely, and B-warm for about the first 90 days (3 x $102.80 = $308.40). [Correction, 5 December 2026: Benjamin has already used Google Cloud's trial, so this credit does not apply to him.]

### Hostname and HTTPS for option B

- **The run.app address.** "Every Cloud Run service has an HTTPS endpoint on a unique subdomain of the `*.run.app` domain", and "Cloud Run manages TLS for you." It is free and needs no domain. The name is generated by Google, and the phone's build configuration would carry it.
- **A custom domain needs a load balancer in Australia.**
  - **Cloud Run domain mapping is not offered in Sydney or Melbourne.** It is offered only in asia-east1, asia-northeast1, asia-southeast1, europe-north1, europe-west1, europe-west4, us-central1, us-east1, us-east4 and us-west1. It is also in Preview and "not recommended for production services".
  - **The recommended route is a global external Application Load Balancer:** $18.25 a month, plus the domain.
- **Firebase Hosting is cheaper but unsuitable.**
  - "Firebase Hosting is subject to a 60-second request timeout."
  - When it forwards to Cloud Run, "Only the specially-named `__session` cookie is permitted to pass through". That would drop Django's session and CSRF cookies, and the web app signs in with those.

## Other providers, for context

| Provider and plan | Memory, vCPU, disk | Transfer included | USD a month | AUD a month |
|---|---|---|---|---|
| AWS Lightsail, Linux, with IPv4 | 2 GB, 2 vCPU, 60 GB SSD | 3 TB; half in Sydney | 12 | 18.17 |
| AWS Lightsail, Linux, with IPv4 | 4 GB, 2 vCPU, 80 GB SSD | 4 TB; 2 TB in Sydney | 24 | 36.34 |
| AWS Lightsail, Linux, with IPv4 | 8 GB, 2 vCPU, 160 GB SSD | 5 TB; 2.5 TB in Sydney | 44 | 66.63 |
| DigitalOcean Basic Droplet, public IPv4 included; not confirmed as a Sydney price | 4 GiB, 2 vCPU, 80 GiB SSD | 4,000 GiB | 24 | 36.34 |
| DigitalOcean Basic Droplet, public IPv4 included; not confirmed as a Sydney price | 8 GiB, 4 vCPU, 160 GiB SSD | 5,000 GiB | 48 | 72.68 |

- **AWS Lightsail.**
  - Its page shows no different price for Sydney. Sydney is among the regions that "include half the data transfer allowances".
  - The bundles in the table are its bundles with a public IPv4 address, and a static IP is listed among the features "Included in all Lightsail plans".
- **DigitalOcean: the address is included.** Its pricing page says "For Bundled Plans, a public IPv4 is included at no extra cost", and names Basic, CPU-Optimized and Memory-Optimized as the Bundled Plan types.
  - Its newer v5 configurations are different: "Public IPv4 addresses for Droplets with v5 configurations are billed separately". That charge is currently $0.00 an hour and subject to change.
- **DigitalOcean: the Sydney price is not confirmed.** The pricing page lists Sydney among its datacenters, but neither it nor DigitalOcean's Droplet pricing documentation says whether prices differ by region. So the $24 and $48 are not confirmed as Sydney prices.
- **DigitalOcean backups** cost 20% of the Droplet's price weekly, or 30% daily.
- **Vultr and Akamai.** Vultr's pricing page refused the request (HTTP 403). Akamai's pricing page gives no plan prices.
- **The comparison, on one basis: a 4 GB VM with its disk and a public IPv4 address, and no backups on either side.**
  - **Lightsail 4 GB, $24:** 80 GB SSD and the address included, and 2 TB of transfer in Sydney.
  - **DigitalOcean Basic 4 GiB, $24:** 80 GiB SSD and the address included, and 4,000 GiB of transfer. Not confirmed as a Sydney price.
  - **Google e2-medium, 30 GiB balanced disk and an IPv4 address:** $37.20 in Melbourne or $42.40 in Sydney, about 1.5 to 1.8 times as much, or $13.20 to $18.40 a month more.
  - **Egress differs.** It is extra on Google ($0.57 for the assumed 3 GiB), where the flat-rate plans include a transfer allowance.
  - **The disks differ:** 30 GiB on Google against 80 GB.
  - **Backups are extra on every side.**
    - On Google, $1.36 a month in Sydney or $1.41 in Melbourne: the snapshots and the bucket copy that option A's totals include.
    - On DigitalOcean, $4.80 (20%) weekly or $7.20 (30%) daily.
    - Lightsail's snapshot prices were not read.
  - **Option A's totals ($39.18 and $44.33) are not on this basis.** They add snapshots, a bucket copy and egress to the Google figures above.

## Fit and limits

Each limit below is quoted from current official documentation, listed under Sources.

### Cloud Run's request and response size

- **The limits.** A request is limited to 32 MiB over HTTP/1, and there is "No limit if using HTTP/2 server". A response is limited to 32 MiB when "not using `Transfer-Encoding: chunked` or streaming". There is no limit on a streamed response, or over HTTP/2.
- **Uploads.** An upload may be 50 MiB (`MAX_UPLOAD_BYTES`, 52,428,800 bytes), so uploads between 32 and 50 MiB would be refused over HTTP/1.
  - **Waitress cannot use HTTP/2.** It "supports HTTP/1.0 and HTTP/1.1" only, and end-to-end HTTP/2 needs a container that can "handle requests in HTTP/2 cleartext (`h2c`) format".
  - **Each way round is a change:** a server that speaks h2c, uploads sent straight to Cloud Storage, or a lower upload limit.
- **The sync reply.** It is built whole before it is sent (C-12). At the limits it is about 110 MB or more of JSON, so it would fail unless it is streamed (chunked) or sent over HTTP/2. C-12 already names streaming as the fallback.
- **Behind a load balancer.** The Firebase page says "Cloud Run limits responses to 32 MB" when traffic goes through a global external Application Load Balancer with a serverless network endpoint group. I did not find this in the load-balancing documentation.
- **Spooled uploads use memory.** Cloud Run's disk is in memory, so the temporary files Waitress and Django spool uploads to (D-124; `FILE_UPLOAD_MAX_MEMORY_SIZE` is 2 MB) take instance memory.
- **On the VM none of these limits apply.**
  - Waitress caps request bodies at 54,525,952 bytes (D-124).
  - Caddy's `request_body` directive with `max_size` refuses a larger body with HTTP 413: at once when Content-Length declares it, otherwise as soon as the read passes the cap.

### Cloud Run's request timeout, and CPU after the response

- **The timeout.** It defaults to 300 s and "can be extended up to 60 minutes (3600 seconds)". For timeouts over 15 minutes Google recommends retries.
  - **An ask can hold its slot for up to 2,775 s:** `GENERATION_TIMEOUT_SECONDS` 300 x 3 attempts, plus `ASK_IN_FLIGHT_MARGIN_SECONDS` 1,875.
  - **So the default would cut long asks off.** The timeout would have to be set to 3,600 s.
- **The two billing settings.** They are "Request-based billing" (previously "CPU only allocated during request processing") and "Instance-based billing" (previously "CPU always allocated").
- **Request-based billing stops background work.**
  - After a response, "the instance's access to CPU will be disabled or severely limited", and "You shouldn't start background threads or routines that run outside the scope of the request handlers".
  - **CallReady does exactly that.** Meeting summaries (`SUMMARY_RUNNER = "thread"`) and password-reset emails (`PASSWORD_RESET_EMAIL_RUNNER = "thread"`) run in threads after the response. On request-based billing they would stall until the next request.
- **Instance-based billing keeps CPU, but an instance can still be stopped.**
  - It "allocates CPU even outside of request processing".
  - But "Minimum instances can be restarted at any time", and an idle instance gets a 10-second SIGTERM before it is killed.
  - A summary cut off that way is picked up by the hourly retry after 2,400 s (`SUMMARY_STALE_AFTER_SECONDS`), as after a restart on the VM.
  - Instance-based billing counts each instance's lifetime with a one-minute minimum.
- **One instance only.** The throttle counts, in-flight slots and reset cooldowns live in a cache in each process (`CACHES` in settings). A second instance would not share them, so maximum instances has to be 1.

### Scheduled commands

- **Option A: cron on the VM.**
  - Cron would run each command inside the Django container, and run the nightly dump.
  - The alpha runbook's crontab lines for a Linux host give the schedule, but not the command line. They run the commands from a virtual environment on the host, not in a container: `cd /path/to/checkout && .venv/bin/python manage.py aggregate_knowledge_gaps` and `... manage.py retry_meeting_summaries` (`backend/docs/alpha-deployment.md`, steps 9 and 10). Under Compose the command changes to run in the container.
  - Disk snapshots come from a Compute Engine snapshot schedule: hourly, daily or weekly, with a retention in days. "you must always set a retention policy" in the console and the gcloud CLI.
- **Option B: Cloud Run jobs started by Cloud Scheduler.**
  - Each command becomes a Cloud Run job, which Cloud Scheduler starts in "the unix-cron format". It needs a service account allowed to invoke the job.
  - Three Scheduler jobs a month are free per billing account; each after that costs $0.10 per 31 days.
  - Database backups are Cloud SQL's own. The backup of the files needs a job of its own, or versioning on the bucket.

### Cloud SQL

- **pgvector is supported.** "PostgreSQL versions 13 and later support version 0.8.5." The extension is created with CREATE EXTENSION by a member of `cloudsqlsuperuser`.
- **The smallest types are shared-core, and Google says not to use them in production.**
  - db-f1-micro has a shared vCPU and 0.614 GB; db-g1-small has a shared vCPU and 1.7 GB. Both are Enterprise edition only.
  - "The `db-f1-micro` and `db-g1-small` machine types aren't included in the Cloud SQL SLA. They are designed to provide low-cost test and development instances only. Don't use them for production instances."
- **PostgreSQL 16 defaults to the dearer edition.** When no edition is given, "the default Cloud SQL edition is Enterprise Plus (`ENTERPRISE_PLUS`) for PostgreSQL 16 and later". Enterprise Plus has no shared-core types and costs more.
- **The smallest dedicated type** is db-custom-1-3840 (1 vCPU, 3.75 GB), at $66.74 a month.
- **Connections.** The default `max_connections` is 25 for the tiniest memory tier (about 0.5 GB) and 50 at about 1.7 GB. Waitress runs 24 threads (D-85), so db-f1-micro would be at its limit. Cloud Run's built-in connection allows "100 connections to the database" per instance.
- **Backups.**
  - "All Cloud SQL backups, except the first one, are incremental", billed per GiB stored ($0.108 in Sydney and Melbourne).
  - Seven automated backups are kept by default.
  - They are stored in a multi-region by default. The page did not say which one for Australian instances, and a single region can be chosen instead.

### Uploaded files on Cloud Run

- **Files cannot stay on local disk.** The container's filesystem "is an in-memory file system, so writing to it uses the instance's memory", and "Data written to the file system doesn't persist when the instance stops." `MEDIA_ROOT` cannot stay where it is.
- **The change: object storage behind Django's storage interface.**
  - Django's file storage would move to an object-storage backend. D-05 already expects this "later change behind Django's own storage interface".
  - Every place that writes, reads, streams or deletes a stored file would go through the storage interface instead of a path: upload, text extraction, the scoped download (FR-15), profile pictures, deletion and reprocessing, and their tests.
  - It adds a dependency and settings.
  - It is not designed here.
- **The way round without code changes: a Cloud Storage volume mount (Cloud Storage FUSE).** Its documentation gives these caveats:
  - it is "not a fully POSIX-compliant file system";
  - it has no file locking, and "the last write wins";
  - a write reaches the bucket only on `close` or `fsync`;
  - each file open for a streaming write takes about 64 MiB of memory;
  - a mount that takes longer than 30 s fails the start.
- **The same applies to the log files and the email outbox.** On Cloud Run they would sit in memory and be lost:
  - the log files: `AUDIT_LOG_PATH`, `ERROR_LOG_PATH`, `ATTEMPTS_LOG_PATH` and `WAITRESS_LOG_PATH`;
  - reset emails written to `EMAIL_FILE_PATH` when no SMTP server is set.

  The audit log of role changes (FR-05) is one of those files.

### The VM: patching, snapshots and reboots

- **Benjamin patches the VM.** "Google manages the host hardware, physical security, and the hypervisor. When you use Compute Engine directly, you manage the guest OS (including configuration, patching, and applications) and your data." That means the OS, Docker and the images.
  - **VM Manager's Patch** can schedule OS patch jobs. It needs the OS Config agent.
  - **Container-Optimized OS** can update itself, but since milestone 117 "the automatic updates feature is disabled by default", and an update takes effect only after a reboot it does not force.
- **Snapshots.** They are taken while the VM runs and are "crash consistent by default": the state as if the machine had lost power at that moment. They are incremental.
  - **Application-consistent snapshots** need pre- and post-snapshot scripts and the `guest-flush` option.
  - **A restore** creates a new disk from the snapshot, then either a new VM from it or attaches it to an existing one.
  - **The nightly `pg_dump` is the consistent copy of the database.** The snapshot is for rebuilding the whole machine.
- **Reboots and maintenance.** The service is down while the VM reboots, and Compose's restart policy brings the containers back.
  - Google's own host maintenance uses live migration, "without interrupting a workload, rebooting an instance", with a blackout "typically much less than 1 second".
  - E2 is not on the page's list of VMs that cannot be live migrated.

### Other surprises

- **IPv4 is charged while in use** (above). A reserved static address that is not attached costs $0.01 an hour.
- **Egress from Australia has no free allowance on Premium Tier.**
  - It costs $0.19 per GiB to every destination except China, which costs $0.23.
  - Standard Tier "is available to resources that use regional external IP addresses in all regions", and its first 200 GiB a month are free.
  - Calls to Anthropic and Voyage are outbound but small, and their replies are inbound: "No charge for inbound data transfer."
- **E2 gets no sustained use discount,** and the always-free tier is US-only.
- **Some idle time is charged.** Cloud Run charges an idle minimum instance; "Idle instances that are not minimum instances are not charged." Cloud SQL bills per second while the instance runs, whether it is used or not.
- **GST of 10% applies to all Google charges.**
- **Certificate lifetimes are shrinking.** Let's Encrypt's profiles page (https://letsencrypt.org/docs/profiles/, last updated 4 October 2026, read 5 December 2026) says the Baseline Requirements "require this period not to exceed 200 days", and that "the limit falls to 100 days for certificates issued from March 15, 2027, and to 47 days from March 15, 2029." A proxy that renews automatically, such as Caddy, needs no change for this.

## What could not be verified

1. **The Australian prices on Google's pricing pages themselves.** Compute Engine's general-purpose page is over the fetch limit, and the other pages draw their regions by script. Every Australian figure is from the SKU catalogue, read through a rendering service. Benjamin may wish to check the totals in Google's pricing calculator before confirming C-03.
2. **The monthly prices of the shared-core e2-small and e2-medium.** They are my arithmetic, from the vCPU and memory SKUs and the documented fractional vCPU. The documentation says these types have a predefined price.
3. **The free allowance on the IPv4 address.** The network pricing page says one hour a month; the SKU catalogue's tier reads "0 month to 1 month". The tables budget $3.65.
4. **The egress rate from Cloud Run.** A search excerpt, not a page I read, says Cloud Run's outbound traffic uses Premium Tier pricing. The Cloud Run pricing page as read mentions no egress charge, and the network tiers page does not mention Cloud Run. The figure used is the Sydney Premium Tier rate, $0.19 per GiB.
5. **The load balancer's data-processing rate in Australia.** Only Iowa's, $0.008 per GiB, was seen. It is negligible at this workload.
6. **Two Cloud SQL points:** what "idle" means for the IPv4 charge, and which multi-region Cloud SQL backups go to by default for an Australian instance.
7. **db-f1-micro's `max_connections`.** The flags page gives 25 for "tiny (~0.5 GB)" and does not name the type.
8. **The 32 MB response limit behind a load balancer.** It is stated only on a Firebase page.
9. **Other providers.**
   - Whether DigitalOcean's prices differ by region; neither its pricing page nor its Droplet pricing documentation says, so its figures are not confirmed as Sydney prices. Its included public IPv4 address is confirmed, for Bundled Plans such as Basic.
   - Lightsail's snapshot prices, which were not read.
   - Vultr's prices, because the page refused the request.
   - Akamai's plan prices, which were not on the page reached.
10. **The rest.**
    - The eligibility rules for .au names.
    - Melbourne's Nearline storage price, which was not found.
    - The default timeouts and buffering of Caddy's reverse proxy, which were not read.
11. **The memory one sync reply needs at the limits.** It has not been measured anywhere (C-12), and it drives the machine size. [6 December 2026, S3-2b: measured on Benjamin's laptop through the proxy, at the account limits with every optional text empty and nothing linked: the reply is 108,814,001 bytes, and with S3-2b's changes one sync peaked at about 1.32 GB in the server process and 1.42 to 1.51 GB for its container. Not yet measured on e2-medium. See C-12, "Addition, S3-2b" and "What S3-2b built". With every text at its longest the reply is about 490 MB by arithmetic, unmeasured (C-21, "For later tickets", S3-4b item 1).]
12. **Last-updated dates.** Most pages show none; see Sources.

## Recommendation

[5 December 2026: this is the researcher's recommendation as written. Benjamin settled the design it recommends and did not take up the provider, region or machine size; see "Benjamin's decision" above.]

**Option A: one VM in Melbourne (australia-southeast2), e2-medium. About US$39.18 (AUD 59.33) a month, plus 10% GST, plus about US$1 a month for a .com domain.**

Reasons:

1. **Cost.** Option A at e2-medium costs $39 to $44 a month. Option B costs $103 to $121 like for like. B is cheaper ($14.49) only scaled to zero, on request-based billing, with db-f1-micro and the run.app address. That shape needs code changes before it can run CallReady, and uses a Cloud SQL type Google says not to use in production.
2. **Fit.** A runs the code as it stands, as the alpha runbook does, behind a proxy. B needs at least four changes before CallReady can run on it:
   - uploads over 32 MiB;
   - a sync reply over 32 MiB;
   - files and logs moved off local disk;
   - either instance-based billing or the background work moved out of threads.
3. **Region.** E2 in Melbourne costs about 15% less than in Sydney. Cloud Run and Cloud SQL cost the same in both.
4. **Backups and HTTPS cost more work on A,** though each piece is small and known: a cron dump, a snapshot schedule with its location set, the proxy and a domain. B would give managed backups and TLS for nothing extra.

What would change it:

- **If Benjamin does not want to patch an internet-facing OS and Docker,** B is the answer: about $103 to $121 a month, after the code changes above.
- **If the code is changed to fit Cloud Run, B-zero becomes reasonable at $15 to $33 a month.** That needs:
  - the account limits lowered so the sync reply stays well under 32 MiB, or the reply streamed;
  - uploads capped at 32 MiB, or sent straight to Cloud Storage;
  - file storage moved behind the storage interface;
  - background work moved to Cloud Run jobs or a task queue.
- **If the provider need not be Google,** a flat-rate 4 GB VM in Sydney (Lightsail or DigitalOcean, $24 a month) does the same job for about $15 to $20 a month less than the option A totals above, before its own backups are added. C-03 says "one small cloud VM" and names no provider.
  - **The two sides are not on the same basis.** Option A's totals include snapshots, a bucket copy and egress. The $24 includes the disk, a transfer allowance and the address, but no backups.
  - **On one basis** (VM, disk and address, with no backups on either side) the difference is $13.20 to $18.40; see "Other providers, for context".
  - **DigitalOcean's $24 is not confirmed as a Sydney price.**
- **If S3-2 or S3-5 measures more than about 2 GB for one sync reply at the limits,** choose e2-standard-2 ($68.68 in Melbourne) or lower the limits. [6 December 2026, S3-2b: measured on Benjamin's laptop through the proxy, at the account limits with every optional text empty and nothing linked: the reply is 108,814,001 bytes, and with S3-2b's changes one sync peaked at about 1.32 GB in the server process and 1.42 to 1.51 GB for its container. Not yet measured on e2-medium. See C-12, "Addition, S3-2b" and "What S3-2b built". S3-4b decides the machine and the limits from these (C-21, "For later tickets", S3-4b).]

## What S3-2 to S3-5 need from this

**S3-2 (the container, the Compose file and the settings)**

- **Waitress stays.** HTTP/1.1 is enough behind a proxy on a VM. Keep `--threads=24` and `--max-request-body-size=54525952` (D-85, D-124).
- **The proxy.**
  - Use Caddy, or another proxy that gets and renews its own certificates. Its data directory, which holds the certificates and the account key, has to be a persistent volume.
  - Set `request_body` `max_size` at or just above 54,525,952 bytes.
  - Set the proxy's timeouts longer than the ask slot (2,775 s), and allow for a large sync reply (C-12). Caddy's reverse-proxy defaults were not read for this note. [6 December 2026: C-21, finding 1, read them. None of Caddy's default timeouts cuts a request of 2,775 s, so S3-2a set none; the one setting it needed was the upstream keepalive, below Waitress's 120 s.]
- **`NUM_PROXIES` goes from 0 to 1 behind the proxy.** The comment in `backend/config/settings.py` says so (D-79). The proxy must set X-Forwarded-For. [5 December 2026, C-21: wrong. Waitress 3.0.2 removes X-Forwarded-For from every peer it does not trust, so `NUM_PROXIES` stays 0 (Benjamin's ruling 3). Waitress trusts the proxy by its fixed address and sets REMOTE_ADDR itself. S3-2a corrected the comment.]
- **The database container publishes no port beyond the Compose network.**
- **Build the sync caps before measuring.** C-12 asks for one sync in flight per user and a cap for the whole server. e2-medium has 4 GB in all. [6 December 2026, S3-2b: built, one sync in flight for each user and one for the whole server (C-12, "What S3-2b built").]
- **Logs, `MEDIA_ROOT` and the email outbox go on volumes or the host disk** that the backup covers.
- **Name the hosted database neither `callready` nor `kmp`** if the backfill commands are to run there (C-10).

**S3-3:** nothing from this note.

**S3-4 (the runbook, the deployment and the backup job)**

- **The machine:** e2-medium in australia-southeast2, a 30 GiB balanced persistent disk, and a static external IPv4 address.
- **The firewall:** 80 and 443 open. How SSH is reached goes to `security-reviewer`.
- **Choose the network tier when the address is reserved.** Standard Tier makes the first 200 GiB of egress a month free. "If you change the tier of an instance with an ephemeral IP, its address changes too."
- **Backups.**
  - A nightly `pg_dump` and a copy of `MEDIA_ROOT` go to a Cloud Storage bucket in australia-southeast2 (Standard class; mind the 7-day soft delete).
  - A daily snapshot schedule, with a retention such as 7 days and its storage location set to australia-southeast2. The default would be the asia multi-region.
  - Do one restore from each before real data goes in (S3-6).
- **Cron on the host:** `retry_meeting_summaries` hourly, `aggregate_knowledge_gaps` daily, the session clean-up daily, the backup nightly.
- **The domain and its A record come before the proxy's first start.** The phone's server address in build configuration uses that name.
- **The $300 Welcome credit** covers the first 90 days. [Correction, 5 December 2026: Benjamin has already used Google Cloud's trial, so this credit does not apply to him.]

**S3-5 (`security-reviewer`)**

- What is exposed: ports 80 and 443, and however SSH is reached.
- The patching plan: who patches the OS, Docker and the images, and how often.
- Where the secrets live on the VM: an untracked env file, or Secret Manager, which is free for up to 6 versions.
- Who can reach the backup bucket, and that the snapshots stay in Australia.
- Whether the first invoice charges for the IPv4 address.

## Still to test on the real server

- The memory one sync reply needs at the limits, on e2-medium.
- Whether the first invoice charges for the IPv4 address (the two sources disagree).
- The proxy's first certificate, and one renewal.
- One restore from a dump and one from a snapshot.
- Ingestion and summaries on a shared-core vCPU, whose bursts last 120 s at most.

## Changes to docs/SPEC.md

- **If Benjamin confirms C-03, none.** CR-07 and section 8 stand. [5 December 2026: two things changed. C-03's row in section 4 now reads "Design settled on 5 December 2026, after S3-1 priced it against the managed alternative (C-20). Provider chosen at go-live". Section 8's sign-off sentence now says that `security-reviewer` signs off before real data is loaded into the hosted instance, and that before go-live it may be loaded into the local instance once the local setup is checked (S3-4d). CR-07's own text stands.]
- **If he chooses option B,** C-03's row in section 4 changes, and the code changes under "Fit and limits" need tickets in `docs/BACKLOG.md`.

## While the server is local: how the phone reaches it

Until he goes live, Benjamin runs the Compose setup on his own Windows 11 machine. This section covers three ways the app can reach that server: the Android emulator, a real phone over USB, and a real phone over home Wi-Fi. Every point comes from official documentation read on 5 December 2026 (listed under Sources). Nothing here is designed; it says what each way needs.

### Where the app stands today

- **SDK levels.** `android/app/build.gradle.kts` sets `minSdk = 29` and `targetSdk = 37` (compileSdk 37). The app installs only on Android 10 or later. When it runs on Android 17, Android 17's rules for apps that target it apply.
- **The server address is fixed at build time.** It is `BuildConfig.BACKEND_BASE_URL`, from the Gradle property `callready.backendBaseUrl`. The default is `https://backend.invalid/`, and the value must end with "/". Each way below uses a different address, so moving from one way to another means a new build.
- **The INTERNET permission is removed today.** The manifest strips it with `tools:node="remove"`. Its comment names S5-1, a number from the first backlog; in today's backlog the first ticket that calls the server is S4-2.
  - "To perform network operations in your application, your manifest must include" `INTERNET` and `ACCESS_NETWORK_STATE`. Both are normal permissions, "granted at install time".
  - None of the three ways works until the manifest has `INTERNET` again.
- **No network security configuration yet.** The app has no network security configuration file and no `usesCleartextTraffic` attribute, so the platform defaults below apply.

### The defaults that follow from target SDK 37

- **Plain HTTP is refused by default.**
  - "Starting with Android 9 (API level 28), cleartext support is disabled by default."
  - The default for apps targeting API 28 or higher is `<base-config cleartextTrafficPermitted="false">`, trusting system CAs only.
  - So an `http://` address fails unless the app's build opts in.
- **How to opt in to plain HTTP: a network security configuration.** It is an XML resource named by `android:networkSecurityConfig`.
  - It can permit cleartext for named destinations, with `<domain-config cleartextTrafficPermitted="true">` and `<domain>` entries.
  - Or it can permit cleartext everywhere, with `<base-config cleartextTrafficPermitted="true">`, which "should be avoided whenever possible".
- **The manifest attribute is not the tool.** `android:usesCleartextTraffic` defaults to false for apps targeting API 28 or higher. It "is getting deprecated and will be ignored for apps targeting API levels 38 and above". "This flag is ignored on Android 7.0 (API level 24) and above if an Android Network Security Config is present."
- **Localhost on Android 17.** "From Android 17 (API level 37) and higher, if no configuration has been defined for localhost, an implicit configuration is included".
  - That configuration "Allows cleartext traffic".
  - It covers `localhost`, `ip6-localhost`, and a numeric IP address for which `InetAddress.isLoopback()` is true, "for example, `127.0.0.1` or `[::1]`".
  - The page does not say whether this follows the phone's Android version or the app's target. On a phone running Android 16 or lower it is absent either way.
- **A cleartext rule for debug builds only has to come from the build.**
  - `<debug-overrides>` applies only when `android:debuggable` is true, "normally the case for non-release builds", and is "completely ignored" otherwise. Android Studio configures the debug build type with `debuggable true`.
  - But `<debug-overrides>` can contain only trust anchors (CAs), not a cleartext rule.
  - Resources and manifests in a build-type source set (`src/debug/res`, `src/debug/AndroidManifest.xml`) are merged with `main/`, and "Gradle gives files in the build type and product flavor source sets a higher priority than the same files in `main/`". That is how a cleartext rule can be limited to debug builds.
- **A locally issued certificate is not trusted by default.**
  - Apps targeting API 24 to 27 and 28 or higher trust `system` CAs only by default; "apps targeting Android 6.0 (API level 23) and lower also trust the user-added CA store by default".
  - A certificate from a private CA fails with "Trust anchor for certification path not found".
  - **The documented fix is in the network security configuration.** Either bundle a CA in `res/raw` for a domain (`<trust-anchors><certificates src="@raw/my_ca"/></trust-anchors>`). Or add debug-only CAs in `<debug-overrides>`: a bundled file, or `src="user"` for a CA installed in the phone's settings.
  - Android's TLS page warns against a `TrustManager` that does nothing: "don't do this, even temporarily".
- **Certificate transparency is on by default on Android 17.**
  - "If an app targets Android 17 (API level 37) or higher, certificate transparency (CT) is enabled by default."
  - Verification is disabled where a domain's trust anchors are `"user"` or a bundled file, and "Certificate transparency verification isn't performed on connections that use custom trust anchors."
  - The page does not say how CT treats a CA added only through `<debug-overrides>`.
- **The certificate has to name the server.** Android's TLS page says a certificate "identifies the server using either a specific name ... or using a wildcard". A local certificate would have to name whatever address the app is built with. The pages read do not cover certificates that name an IP address.
- **Local network protection on Android 17.** "Starting in Android 17 (API level 37), local network protections are enforced for apps targeting Android 17 or higher."
  - An outgoing TCP connection to a local network address needs the runtime permission `ACCESS_LOCAL_NETWORK`, in the `NEARBY_DEVICES` group. It must be declared in the manifest and requested at runtime.
  - The restriction applies to "all networking APIs", OkHttp included. Without the permission, "TCP Connections will typically result in a timeout error".
  - Apps targeting 36 or lower keep access through `INTERNET`, but this app targets 37.
  - The page does not define which addresses count as local, and says nothing about loopback or the emulator's 10.0.2.2.

### 1. The Android emulator

- **Address.** 10.0.2.2 is the "Special alias to your host loopback interface (127.0.0.1 on your development machine)". "To access services running on your development machine loopback interface, use the special address `10.0.2.2` instead." The emulator's own 127.0.0.1 is the emulated device's loopback, not the computer's.
- **Ports.** "There are no built-in limitations on port numbers or ranges, only those imposed by your host operating system and network." "Communication with the emulated device might be blocked by a firewall program running on your machine."
- **On Windows.** A port that Docker publishes on the machine's loopback only (`127.0.0.1:8000:8000`) is enough. Nothing has to listen on the home network.
- **HTTP or HTTPS.**
  - 10.0.2.2 is not a loopback address from the app's side, so Android 17's implicit localhost rule does not cover it.
  - **Plain HTTP** needs a cleartext rule in a debug-only network security configuration. The page shows numeric IP addresses as `<domain>` values only for loopback addresses, so whether `<domain>10.0.2.2</domain>` matches is to be tested; a debug-only `base-config` rule is the fallback.
  - **HTTPS with a local certificate** needs a certificate that names 10.0.2.2, and its CA trusted through `<debug-overrides>`.
- **The server.** The request's Host is `10.0.2.2:<port>`. Django matches `ALLOWED_HOSTS` "not including port", so `10.0.2.2` must be added; the default is `127.0.0.1` and `localhost` (`backend/config/settings.py`).
- **Local network protection.** Not documented for 10.0.2.2. Test on an API 37 system image.

### 2. A real phone over USB, with `adb reverse`

- **USB debugging must be on.** "To use adb with a device connected over USB, you must enable **USB debugging** in the device system settings, under **Developer options**". The Developer options screen is hidden by default, and the phone asks once to accept the computer's RSA key.
- **What `adb reverse` does.**
  - developer.android.com's adb page documents only `adb forward`, which "forwards requests on a specific host port to a different port on a device".
  - adb's own command reference, in the Android Open Source Project's adb sources, gives `reverse --list | [--no-rebind] REMOTE LOCAL | --remove REMOTE | --remove-all`, "Reverse socket connection", with `tcp:PORT` on each side. REMOTE is the phone's side and LOCAL the computer's.
  - So `adb reverse tcp:8000 tcp:8000` makes a connection to port 8000 on the phone arrive at port 8000 on the computer. `adb reverse --list` shows what is set.
- **Address.** The app is built with the phone's own port: `http://127.0.0.1:8000/`, or `localhost`. The reference does not say which address on the phone the socket listens on, or which address on the computer it connects to. Check once: a port published on the computer's loopback should be enough, and nothing is opened to the network. [7 December 2026, S3-4a: C-22's E5 read adb's source. The computer's side connects to its own loopback only, but the phone's side listens on every interface for `tcp:PORT`, so while a reverse is up, another device on the phone's network may reach the computer's port through the phone. "Nothing is opened to the network" holds for the computer and not for the phone.]
- **Its limits.** It travels over the adb connection. The reference does not say whether a reverse survives unplugging the cable, `adb kill-server` or a phone restart; check with `adb reverse --list` after each. It also does not say whether it works over wireless debugging. [7 December 2026, S3-4a: by adb's source it does, and no documentation says so; not tried on a phone (C-22, E5). Benjamin's phone has a broken USB port, so this is the way he tries first (C-22, rulings 2 and 8).] [8 December 2026: it worked on his phone, with the phone's browser; C-22, "Benjamin's own steps and his phone test".]
- **HTTP or HTTPS.** The app talks to 127.0.0.1, a loopback address.
  - **On a phone running Android 17,** the implicit localhost configuration allows plain HTTP with no file.
  - **On Android 10 to 16,** plain HTTP needs a cleartext rule for localhost in a debug-only configuration.
  - **HTTPS with a local certificate** would need a certificate naming 127.0.0.1 or `localhost`.
- **The server.** The Host is `127.0.0.1:<port>`, which today's default `ALLOWED_HOSTS` already accepts.
- **Local network protection.** The page does not mention loopback. Test on the phone if it runs Android 17.

### 3. A real phone over home Wi-Fi

- **Address.** The Windows machine's address on the home network: `http://<LAN address>:<port>/`.
- **What Docker Desktop does with a published port.**
  - "By default, `docker run -p` listens on all network interfaces (`0.0.0.0`)". This "can be modified to bind to `localhost` by default in Docker Desktop's network settings".
  - Docker's engine documentation adds: "Publishing container ports is insecure by default", because it makes a port "available not only to the Docker host, but to the outside world as well".
  - So a Compose port written as `8000:8000` is on every interface, Wi-Fi included. One written as `127.0.0.1:8000:8000` cannot be reached from the phone.
  - The database's port stays on 127.0.0.1, as `backend/docker-compose.yml` binds it today.
- **Windows Defender Firewall must allow the port in.**
  - Windows blocks inbound connections by default ("there's a default *block* action in Windows Firewall, you must create inbound exception rules to allow the traffic").
  - The first time a program listens, Windows asks. "If they respond *No* or cancel the prompt, block rules are created", and those rules "must be deleted to generate the prompt again".
  - Docker's documentation: "Host firewalls can permit or deny inbound connections by filtering on `com.docker.backend`" (`com.docker.backend.exe` on Windows).
  - Microsoft recommends creating rules in all three profiles but enabling them only on the profiles that suit. For services meant only for a home network, it recommends restricting the remote address to "Local Subnet".
- **The network profile decides which rules apply.**
  - Windows 11 recommends Public for networks "at home, work, or in a public place" ("You should use this in most cases"), and on Public "Your PC will be hidden from other devices on the network".
  - Private makes the PC "discoverable to other devices on the network".
  - A rule enabled only for the Private profile does nothing while the home Wi-Fi is set to Public, and the reverse.
- **HTTP or HTTPS.** A LAN address is not covered by any default.
  - **Plain HTTP** needs a cleartext rule for that address in a debug-only configuration. Here the traffic crosses the home Wi-Fi, so the password at sign-in, the device token and the synced data would travel unencrypted. Android's own wording: "A network attacker can eavesdrop on transmitted data and also modify it without being detected."
  - **HTTPS with a local certificate** needs a certificate that names that address, and its CA trusted through `<debug-overrides>` or a domain's trust anchors.
- **Local network protection applies here.** On a phone running Android 17, this way needs `ACCESS_LOCAL_NETWORK` declared and granted at runtime; otherwise the connection times out. On Android 16 or lower it is not needed. A permission declared only in the debug source set's manifest stays out of release builds, by the merge rule above.
- **The server.**
  - The Host is `<LAN address>:<port>`, so that address must be in `ALLOWED_HOSTS`.
  - The address can change if the router assigns another one. That is general networking practice, not something the pages read cover.

### What stays true whichever way is used

- **The caller alert needs no server once the phone has synced.** The incoming-call path makes no network request: "No network calls on the incoming-call path. The call screening service does a local Room lookup only." (root `CLAUDE.md`, hard rules). SPEC section 6: "The alert works with no signal as long as the phone has synced once."
- **So the alert works from the cache with the computer switched off.** Only sign-in, sync and the outbox need the server.
- **The outbox never drops a note.** It deletes a note once the server has accepted it. If the server refuses a note in a way that cannot succeed on retry, the retries stop, but the note is kept and shown to the user: "A note is never dropped silently" (C-12, "The outbox").

### Exposure

- **A published port reaches the whole home network.** A port published on all interfaces, with a firewall rule that lets it in, can be reached by every device on the home network, not only the phone: other people's devices, guests on the Wi-Fi, or a compromised device there. A rule also enabled on the Public profile would open it on any network Windows treats as Public.
- **Registration is still open in code.** Until S3-3 builds the switch (C-06), anyone who reaches the server can register an account that can own applications and sign a phone in (C-06, "Stage 2 audit"). That is why the alpha runbook keeps the server on loopback (`backend/docs/alpha-deployment.md`, D-64). [7 December 2026: the switch is built in S3-3. Registration is closed unless `REGISTRATION_OPEN` is on, and the hosted start-up check refuses to start with it on (`hosted.E007`); C-06, "Addition, S3-3".]
- **So registration must be closed before the port is opened beyond the machine.** The emulator and USB ways need no such opening; the Wi-Fi way does.

### What S4-2 and S3-2 need from this

**S4-2 (the Retrofit client, the sign-in screen, the address from build configuration)**

- **Restore the `INTERNET` permission.** The manifest removes it today. It is a normal permission, with no runtime prompt.
- **Build with the address for the way in use,** through `-Pcallready.backendBaseUrl` or `~/.gradle/gradle.properties`, as `build.gradle.kts` already allows, ending with "/":
  - emulator: `http://10.0.2.2:<port>/`;
  - USB with `adb reverse`: `http://127.0.0.1:<port>/`;
  - Wi-Fi: `http://<LAN address>:<port>/`.
- **Plain HTTP needs a network security configuration** in the debug source set that permits cleartext only for the local addresses used. Release builds keep the default, no cleartext. On an Android 17 phone the USB way needs no file.
- **HTTPS with a locally issued certificate instead** needs its CA trusted through `<debug-overrides>`, a certificate that names the address, and a test of CT on Android 17.
- **The Wi-Fi way on an Android 17 phone needs `ACCESS_LOCAL_NETWORK`,** declared and requested. A refusal shows as a timeout, so the sign-in screen has to report a failed connection rather than wait. S4-3's rule that a failed sync never empties the cache (C-12) covers sync.

**S3-2 (the Compose file and the settings)**

- **Ports.** Publish the proxy's port, never Django's own (C-03, "What later tickets carry from this"). The examples above use 8000 only as a stand-in for that published port. Publish it on 127.0.0.1 by default. That serves the emulator (10.0.2.2) and the USB way. Publish on all interfaces only for the Wi-Fi way, and only after S3-3. The database stays on 127.0.0.1.
- **`ALLOWED_HOSTS`.** Add `10.0.2.2` for the emulator, and the LAN address for Wi-Fi. The default is `127.0.0.1` and `localhost`, and the port is not part of the match.
- **`CSRF_TRUSTED_ORIGINS`.** "Token requests are not CSRF-checked" (C-02), so the phone needs nothing here. For a browser opening the web app at a new address, Django "requires that header [Origin] match the origin present in the `Host` header". Whether the platform's own check (D-124, `backend/apps/api/authentication.py`) also needs the new origin listed is for S3-2 to confirm. The default list is `http://127.0.0.1:8000` and `http://localhost:8000`. [6 December 2026: C-21, finding 5, settles it: the platform's check is Django's own, so it needs nothing beyond Django's rule. S3-2a's run passed an unsafe request with `CSRF_TRUSTED_ORIGINS` empty, because Waitress marks a request from the proxy as https.]
- **Plain HTTP and cookies.** Over plain HTTP, `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` stay false, as the alpha runbook sets them on loopback. That concerns the web app only. `PUBLIC_BASE_URL`, which builds reset links, names the local address.

### Not verified in this section

- **Local network protection's reach.** Whether `ACCESS_LOCAL_NETWORK` applies to the emulator's 10.0.2.2, or to loopback (the USB way).
- **The trigger for Android 17's implicit localhost rule:** the phone's Android version, or the app's target.
- **IP addresses in the configuration.** Whether a `<domain>` entry matches a numeric address that is not loopback (10.0.2.2, a LAN address).
- **`adb reverse`'s details:**
  - which address it listens on, on the phone;
  - which address it connects to, on the computer;
  - whether it survives a reconnect, `adb kill-server` or a phone restart;
  - whether it works over wireless debugging.
- **Certificates.** How CT treats a `<debug-overrides>` CA on Android 17. Whether a local certificate can name an IP address; the Android pages read do not cover it.
- **Windows and the network.** Whether Docker Desktop's installer adds a firewall rule for `com.docker.backend.exe`. How stable the machine's LAN address is.
- **Benjamin's phone's Android version.** It is not recorded in the repository. It decides whether the Android 17 rules above apply to the real phone.

## Sources

Every page below was read on 5 December 2026. Where a page shows a last-updated date or a version, it is given; the others show none.

Google Cloud prices:

- SKU catalogue: https://cloud.google.com/skus. Read through `r.jina.ai` with the filters "E2 Instance running in Sydney", "E2 Instance running in Melbourne", the SKU ID of "E2 Instance Core running in Sydney" (to confirm it), "PD Capacity in Sydney", "PD Capacity in Melbourne", "Snapshot Sydney", "Snapshot Melbourne", "External IP Charge", the SKU ID of "External IP Charge on a Standard VM", "Data Transfer Out from Sydney", "Data Transfer Out from Melbourne", "PostgreSQL Sydney" and the narrower Cloud SQL filters for Micro, Small, Standard storage, vCPU and RAM in Sydney and Melbourne, "Cloud SQL Backups in Sydney", "Melbourne Storage Backups", "australia-southeast1 Cloud Run", "australia-southeast2 Cloud Run", "CPU Allocation Time tier 2", "Memory Tier 2 Request-based billing", "Standard Storage Sydney", "Standard Storage Melbourne" and "Nearline Storage Sydney". For the free-tier arithmetic, "us-central1 Cloud Run Instance-based" (the us-central1 instance-based rates). The filters "Tier 1 Request-based billing", "Services CPU Tier 1" and "Memory Tier 1 Request-based billing" returned no Tier 1 rows
- Cloud Run pricing: https://cloud.google.com/run/pricing (through `r.jina.ai`)
- Cloud Run locations and price tiers: https://docs.cloud.google.com/run/docs/locations
- Free trial and free tier: https://docs.cloud.google.com/free/docs/free-cloud-features
- Network pricing: https://cloud.google.com/vpc/network-pricing (through `r.jina.ai`)
- Load balancing pricing: https://cloud.google.com/load-balancing/pricing (through `r.jina.ai`)
- Disk and image pricing: https://cloud.google.com/compute/disks-image-pricing (Iowa figures only)
- VM instance pricing: https://cloud.google.com/compute/vm-instance-pricing (no regional prices in the text fetched)
- General-purpose VM pricing: https://cloud.google.com/products/compute/pricing/general-purpose (over the fetch limit, not read)
- Cloud SQL pricing: https://cloud.google.com/sql/pricing (Iowa figures; through `r.jina.ai`)
- Cloud Storage pricing: https://cloud.google.com/storage/pricing (through `r.jina.ai`)
- Secret Manager pricing: https://cloud.google.com/secret-manager/pricing (through `r.jina.ai`)
- Cloud Scheduler pricing: https://cloud.google.com/scheduler/pricing (through `r.jina.ai`)
- Artifact Registry pricing: https://cloud.google.com/artifact-registry/pricing (through `r.jina.ai`)
- Taxes: https://docs.cloud.google.com/billing/docs/resources/vat-overview

Google Cloud documentation:

- Compute Engine:
  - E2 machine types: https://docs.cloud.google.com/compute/docs/general-purpose-machines and https://docs.cloud.google.com/compute/docs/general-purpose-machines.md.txt
  - Sustained use discounts: https://docs.cloud.google.com/compute/docs/sustained-use-discounts
  - Regions and zones: https://docs.cloud.google.com/compute/docs/regions-zones
  - Live migration: https://docs.cloud.google.com/compute/docs/instances/live-migration-process
  - VM Manager Patch: https://docs.cloud.google.com/compute/vm-manager/docs/patch
  - Container-Optimized OS automatic updates: https://docs.cloud.google.com/container-optimized-os/docs/concepts/auto-update
  - Who manages what: https://docs.cloud.google.com/docs/compute-area/instances
  - Snapshots: https://docs.cloud.google.com/compute/docs/disks/snapshots, https://docs.cloud.google.com/compute/docs/disks/snapshot-best-practices, https://docs.cloud.google.com/compute/docs/disks/restore-snapshot and https://docs.cloud.google.com/compute/docs/disks/scheduled-snapshots
- Networking and storage:
  - Network Service Tiers: https://docs.cloud.google.com/network-tiers/docs/overview
  - Cloud Storage soft delete: https://docs.cloud.google.com/storage/docs/soft-delete
- Cloud Run:
  - Limits: https://docs.cloud.google.com/run/quotas
  - Billing settings: https://docs.cloud.google.com/run/docs/configuring/billing-settings
  - Request timeout: https://docs.cloud.google.com/run/docs/configuring/request-timeout
  - Container contract: https://docs.cloud.google.com/run/docs/container-contract
  - General tips: https://docs.cloud.google.com/run/docs/tips/general
  - HTTP/2: https://docs.cloud.google.com/run/docs/configuring/http2
  - Memory limits: https://docs.cloud.google.com/run/docs/configuring/services/memory-limits
  - Minimum instances: https://docs.cloud.google.com/run/docs/configuring/min-instances
  - Custom domains: https://docs.cloud.google.com/run/docs/mapping-custom-domains
  - What Cloud Run is: https://docs.cloud.google.com/run/docs/overview/what-is-cloud-run
  - Jobs on a schedule: https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule
  - Cloud Storage volume mounts: https://docs.cloud.google.com/run/docs/configuring/services/cloud-storage-volume-mounts
  - Cost optimisation: https://docs.cloud.google.com/run/docs/tips/services-cost-optimization
- Cloud SQL:
  - Extensions: https://docs.cloud.google.com/sql/docs/postgres/extensions
  - Machine series: https://docs.cloud.google.com/sql/docs/postgres/machine-series-overview
  - Instance settings: https://docs.cloud.google.com/sql/docs/postgres/instance-settings
  - Quotas and limits: https://docs.cloud.google.com/sql/docs/postgres/quotas
  - Flags: https://docs.cloud.google.com/sql/docs/postgres/flags
  - Backups: https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/backups and https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/backing-up
  - Locations: https://docs.cloud.google.com/sql/docs/postgres/locations
- Firebase Hosting:
  - Cloud Run rewrites: https://firebase.google.com/docs/hosting/cloud-run
  - Cookies and caching: https://firebase.google.com/docs/hosting/manage-cache

Search excerpt, not a page read: the statement that Cloud Run's outbound traffic uses Premium Tier pricing (item 4 of "What could not be verified").

Exchange rate: Reserve Bank of Australia, https://www.rba.gov.au/statistics/frequency/exchange-rates.html (the rate for 4 December 2026).

Other providers:

- AWS Lightsail pricing: https://aws.amazon.com/lightsail/pricing/
- DigitalOcean Droplet pricing: https://www.digitalocean.com/pricing/droplets (plans, backups, the FAQ on the included public IPv4 address and Bundled Plans)
- DigitalOcean Droplet pricing documentation: https://docs.digitalocean.com/products/droplets/details/pricing/ (last verified 17 November 2026; says nothing on regional prices; v5 configurations' IPv4 billed separately)
- Vultr pricing: https://www.vultr.com/pricing/ (refused, HTTP 403)
- Akamai Cloud pricing: https://www.akamai.com/cloud/pricing (no plan prices on that page)

Hostname and certificates:

- Porkbun domain prices: https://porkbun.com/products/domains
- DuckDNS: https://www.duckdns.org/
- Caddy automatic HTTPS: https://caddyserver.com/docs/automatic-https
- Caddy `request_body`: https://caddyserver.com/docs/caddyfile/directives/request_body
- Let's Encrypt rate limits: https://letsencrypt.org/docs/rate-limits/ (last updated 5 August 2026)
- Let's Encrypt profiles: https://letsencrypt.org/docs/profiles/ (last updated 4 October 2026; the profiles, IP identifiers, and the certificate lifetimes under "Other surprises")

Waitress: https://docs.pylonsproject.org/projects/waitress/en/stable/ (waitress 3.0.2).

The phone and the local server (section "While the server is local"), all read on 5 December 2026:

- Android:
  - Emulator network addresses: https://developer.android.com/studio/run/emulator-networking-address
  - Emulator networking overview (capability table only): https://developer.android.com/studio/run/emulator-networking
  - adb (USB debugging, `adb forward`): https://developer.android.com/tools/adb
  - adb's command reference in the Android Open Source Project's adb sources (`adb reverse`): https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md
  - Network security configuration (cleartext defaults, `debug-overrides`, trust anchors, certificate transparency, the Android 17 localhost configuration): https://developer.android.com/privacy-and-security/security-config
  - `<application>` element (`usesCleartextTraffic`, `networkSecurityConfig`, `debuggable`): https://developer.android.com/guide/topics/manifest/application-element
  - Security with network protocols (unknown CA, self-signed certificates): https://developer.android.com/privacy-and-security/security-ssl
  - Local network permission: https://developer.android.com/privacy-and-security/local-network-permission
  - Android 17 behaviour changes for apps targeting it (local network permission, certificate transparency): https://developer.android.com/about/versions/17/behavior-changes-17
  - Connect to the network (the `INTERNET` permission): https://developer.android.com/develop/connectivity/network-ops/connecting
  - Build variants (build-type source sets and their priority): https://developer.android.com/build/build-variants
- Docker:
  - Port publishing: https://docs.docker.com/engine/network/port-publishing/
  - Docker Desktop networking: https://docs.docker.com/desktop/features/networking/
- Microsoft:
  - Windows Firewall rules: https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules (article dated 6 June 2025)
  - Windows network settings, Public and Private profiles: https://support.microsoft.com/en-us/windows/essential-network-settings-and-tasks-in-windows-f21a9bbc-c582-55cd-35e0-73431160a1b9
- Django settings (`ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`): https://docs.djangoproject.com/en/5.2/ref/settings/ (Django 5.2)

Repository files read:

- `docs/decisions/2026-11-29-C-03-hosting-on-one-vm.md`, `2026-11-29-C-06-registration-closed.md`, `2026-11-29-C-10-local-database-port-and-name.md` and `2026-11-30-C-12-phone-cache-and-outbox.md`
- `docs/SPEC.md` (CR-07 and section 8) and `docs/BACKLOG.md` (S3-1 to S3-6)
- `backend/docs/alpha-deployment.md` and `backend/README.md`
- `backend/apps/core/constants.py`, `backend/apps/ai/generation.py`, `backend/apps/ai/summarisation.py`, `backend/config/settings.py` and `backend/docker-compose.yml`
- For the section on the local server: `android/app/build.gradle.kts`, `android/app/src/main/AndroidManifest.xml`, `docs/decisions/2026-11-29-C-02-device-token-sign-in.md`, the root `CLAUDE.md` (hard rules) and `docs/SPEC.md` section 6
