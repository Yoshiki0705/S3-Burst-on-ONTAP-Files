# S3 Burst on ONTAP Files

![docs](https://img.shields.io/badge/docs-lint%20passing-brightgreen) ![i18n](https://img.shields.io/badge/i18n-ja%20%2F%20en-blue) ![license](https://img.shields.io/badge/license-MIT-blue) [![verification](https://img.shields.io/badge/verification-scope%20per%20claim-blue)](verification-status.md)

<!-- lang-switcher:start -->
🌐 [日本語](../../README.md) | [English](README.md)
<!-- lang-switcher:end -->

---

> **Implementation patterns for collecting data over an Amazon FSx for NetApp ONTAP S3 Access Point,
> keeping the origin volume as the source of truth, and serving it on demand to NFS / SMB consuming
> sites through FlexCache — with no separate copy or scheduled replication job between the two.**
> The collect side can stay on the S3 API and the consume side on NFS / SMB. **Speaking S3 is not
> sufficient on its own**: whether an application or AWS service accepts an access point ARN or alias,
> and whether the operations it needs are supported, has to be checked case by case.
>
> **Nothing is copied up front: data that gets read is pulled into the FlexCache cache on demand.**
> "No copy job" is not "no data transfer". Transfer happens for the range that is read, and the cache
> holds it. What is absent is the synchronisation machinery whose freshness and failures you would
> otherwise own.
>
> "Burst" in the name means fanning collected data out to the file-protocol side. It has nothing to
> do with FSx for ONTAP throughput burst credits.

---

## The architecture

![An Amazon S3 Access Point writes into an Amazon FSx for NetApp ONTAP origin volume, FlexCache distributes to a cache volume at the cache site — either Amazon FSx for NetApp ONTAP, which is verified, or on-premises ONTAP 9, which is unverified — and NFS / SMB clients read from it](../_assets/images/s3burst-architecture-overview-en.svg)

Figure 1: the collect and distribute layers. The figure and the table below state the same thing.
The reasoning is kept in the table or the prose as well, so that it survives anywhere the image
does not render. The measured figures in it were taken with FSx for ONTAP on the cache side.
**How far each cache platform has been taken is inside the image**, because a caption is what gets
lost when a figure is screenshotted into a slide, and what survives is a picture in which both
options look equally settled. The on-premises cache is where this architecture is meant to land, and
it is unverified; the scope is in [verification status](verification-status.md).

| Layer | Mechanism | Protocol |
|---|---|---|
| Collect (write) | FSx for ONTAP S3 Access Point, **attached to the origin volume only** | S3 API |
| Source of truth | FSx for ONTAP origin volume | — |
| Distribute | FlexCache | cluster / SVM peering between ONTAP systems |
| Consume (read-only in this repository's baseline) | Cache volume at the consuming site | NFS / SMB only |

**"Source of truth" here means the origin volume is the one place writes are directed to.** It is a
design commitment about the write path. **It does not mean FlexCache resolves conflicts between
protocols, provides distributed locking, or guarantees application-level consistency.**

Writes always pass through the S3 Access Point on the origin, and no S3 access is exposed on the
cache side. That keeps the write path single.

**FlexCache can take writes** — write-around by default, and write-back from ONTAP 9.15.1
([replicating with FlexCache](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html)). **This repository's baseline** confines the cache to reads and
consolidates writes on the origin, to keep conflicts, locking, disconnection behaviour and write-back
out of the design surface. AWS describes FlexCache as best suited to read-intensive workflows. The
full picture is in [Architecture](architecture.md).

## When the consuming site is the origin

If the consuming site sits in the same place as the origin, **this architecture is not needed**.
The S3 Access Point alone satisfies "collect over S3, read as files". S3 Files does the same while
leaving the source of truth in the bucket, and what separates the two is protocol coverage rather
than cost.

![A: an Amazon S3 Access Point writes into Amazon FSx for NetApp ONTAP and clients read over NFS v3 / v4.x and SMB. B: an Amazon S3 Bucket feeds Amazon S3 Files and clients read over NFS v4.1 / v4.2](../_assets/images/s3burst-single-site-options-en.svg)

Figure 2: the two shapes that complete within one site. Neither has a FlexCache fan-out layer. The
figure and the table below state the same thing.

| Approach | Suited when | Not suited when |
|---|---|---|
| A. FSx for ONTAP S3 Access Point alone | Consumers speak NFSv3 or SMB. Snapshot or FlexClone is wanted on data as soon as it lands | The fixed-cost floor (1 TiB of SSD and one throughput step) cannot be earned back. The S3 API is enough for the consumers |
| B. S3 bucket + S3 Files | Consumers run on AWS Linux compute (Amazon EC2, AWS Lambda, Amazon EKS, Amazon ECS) and can install the mount helper. The source of truth should stay in the bucket | NFSv3, SMB, or consumers outside AWS. A file-system write has to reach S3 within 60 seconds. Archive storage classes have to be readable as files |

B serves NFSv4.1 and NFSv4.2 only; NFSv3 and SMB are out of scope
([unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html)).
Equipment fixed on NFSv3, or a Windows stage in the process, rules B out before cost enters the
picture. Where consumers do run on AWS Linux and read large objects, B comes out cheaper: files
above the default threshold are not held in the performance tier and stream straight from the
bucket.

### What to expect from a write

After protocol coverage, the next thing that decides the design is how long a write takes to appear
on the other face, and which figure applies depends on the direction of the writes. **A's figures
were measured on this architecture; B's come from AWS documentation.** They are different kinds of
claim, so they are not put in one table.

- **Collecting over the S3 API with read-only consumers**, the import side is what matters. A is
  p50 9 ms on the same volume (64 B, `actimeo=0`, n=30); B is seconds, typically.
- **A was measured in the other direction too.** Writing on the file side and reading through the
  S3 Access Point was p50 44 ms under the same conditions -- slower than the import side, but both
  stay within milliseconds.
- **Have the consumers write back and B's roughly 60 seconds becomes the freshness everything
  downstream sees.** It is not a delay but an idle period: nothing reaches the bucket while the
  appending continues.
- A's counterpart caveat is the mount. On a default mount the client's cache expiry dominates over
  the server-side propagation, and the figure above is with `actimeo=0`.

B's specifications — the synchronisation rate ceilings, the mandatory versioning and what happens on
a conflict — are in
[specifications that decide whether S3 Files fits](reference/comparison/finops-s3-vs-s3ap.md#specifications-that-decide-whether-s3-files-fits),
and A's measurement conditions are in [verification status](verification-status.md).

**This is also where this architecture does not fit.** The distribute layer earns its cost when
consumers sit elsewhere and cannot be moved; in the same place, the cache SSD and the peering
operations are spend with nothing coming back. The full set of branches is in
[Selection flowchart](reference/decision-trees/choosing-this-architecture.md) and
the cost breakdown in
[FinOps cost structure](reference/comparison/finops-s3-vs-s3ap.md).

## Four words used from here on

For readers who have not worked with ONTAP, the terms the rest of this page uses without explanation.

| Term | Meaning |
|---|---|
| **Origin** | The volume holding the source of truth. The S3 Access Point attaches here. In this architecture it sits on FSx for ONTAP |
| **Cache** | A FlexCache volume at the place that reads. **Not a replica — it holds only what has actually been read** |
| **SVM** | The unit that groups volumes with their protocol configuration (NFS / SMB / S3). One file system can hold several |
| **Security style** | A volume's permission model. **UNIX pairs with NFS, NTFS with SMB**, and as below it is decided before the volume exists |

## Decisions that come first

**Deciding whether the consuming site uses NFS or SMB before the origin volume exists is the safe
order.** The origin's security style (UNIX or NTFS) pairs with the type of identity the S3 Access
Point uses, and that part is confirmed here.

**Whether the cache inherits the security style from the origin is unconfirmed on this
architecture's main path** (FSx for ONTAP origin to on-premises ONTAP cache). What that rests on is
Azure NetApp Files' cache volume requirements — another platform's requirements. **If it does
inherit, changing it later means rebuilding the serve layer, but that has not been confirmed.**

The reason to decide early is the asymmetry: the rework if the rule holds is large, and there is
nothing to lose if it does not. The steps to confirm it are in the
[PoC checklist](poc-checklist.md), and the detail and sources are in
[Decisions that come first](design-first-decisions.md).

## Start here

**Arriving for the first time, read these three in order.** The table below is an index, **not a
reading order** — there is no need to go through all of it.

1. **[Architecture](architecture.md) (5 min)** — what it solves, and what it does not
2. **[Reading from the setup you already run](reference/decision-trees/from-your-current-setup.md) (5 min)** —
   whether the shape you already run fits. **Two shapes end in "out of scope", and it says so**
3. **[What to decide first](design-first-decisions.md) (5 min)** —
   **the one thing to settle before the origin volume exists** (security style). **It cannot be
   changed afterwards**

**Then, to actually run it, start with [the first hour](quickstart.md) (1 hour, about $0.4 per
hour).** **One pass through the smallest form, confirming in your own account that what the S3 API
wrote can be read as a file.** No decisions to make: two parameters to fill in, and the teardown at
the end.

**Every step, and the table for when it does not work, is in
[deploying the collect side](deployment/aws-cloudformation.md) (40 min).**
**To fit the parameters to your own environment, see
[choosing parameters](deployment/choosing-parameters.md)** -- 5 of the 21 need thought, and
**only three places change the cost by an order of magnitude**.

**If something is already running, see
[moving from what you run today](../ja/reference/scenarios/from-what-you-run-today.md) (Japanese)**
-- three starting points (a copy job, Amazon EFS, an S3-first pipeline), each with **the conditions
under which not to add this**.

**For the measured figures alone, start from the
[index of measurement records](../ja/verification/README.md) (Japanese).** Records of what was
measured sit in the same directory as plans for what has not been, so the index labels each with its
stage. **No figure means anything without the conditions it was measured under.**

| What you want | Guide | Time |
|---|---|---|
| Understand the shape of the architecture | [Architecture](architecture.md) | 5 min |
| Decide whether to adopt it | [Selection flowchart](reference/decision-trees/choosing-this-architecture.md) | 5 min |
| Compare it with other approaches | [Alternatives](reference/comparison/alternatives.md) | 10 min |
| Estimate what it costs | [FinOps cost structure](reference/comparison/finops-s3-vs-s3ap.md) | 15 min |
| Check what must be decided up front | [Decisions that come first](design-first-decisions.md) | 5 min |
| See how far each claim is confirmed | [Verification status](verification-status.md) | 5 min |
| Look up versions and constraints | [Support matrix](support-matrix.md) | 10 min |
| Look up cross-cloud connectivity | [Cross-cloud connectivity](multi-cloud-connectivity.md) | 10 min |
| Tell the mechanisms apart | [Glossary of S3-over-files mechanisms](reference/glossary/object-access-on-ontap.md) | 5 min |
| See whether a finding taken from NetApp's Technical Reports is written up here or in the adoption playbook | [TR scope ledger](../ja/reference/tr-integration/scope-ledger.md) (Japanese) and [delegation ledger](../ja/reference/tr-integration/delegation-ledger.md) (Japanese) | 15 min |
| Run it once, in the smallest form | [The first hour](quickstart.md) | 1 hour |
| Deploy the verification environment (AWS side) | [Deploying the collect side](deployment/aws-cloudformation.md) | 40 min |
| Fit the parameters to your environment | [Choosing parameters](deployment/choosing-parameters.md) | 10 min |
| Deploy the verification environment (outside AWS) | [Deploying the serve side](deployment/onprem-terraform.md) | 40 min |
| Read the measured figures and their conditions | [Verification record](verification/s3ap-nfs-visibility.md) | 10 min |
| **Read what to expect before measuring anything** | [Performance expectations](performance-expectations.md) | 15 min |
| **List every measurement record with its stage** | [Index of measurement records](../ja/verification/README.md) (Japanese) | 5 min |
| Read the NFS / SMB / EFS throughput figures | [Protocol measurement results](../ja/verification/perf-matrix-results.md) (Japanese) | 20 min |
| **Check whether the throughput capacity figure is the read ceiling** | [Throughput capacity, burst and baseline](../ja/verification/throughput-capacity-burst-and-baseline.md) (Japanese) | 10 min |
| Read the plan for measuring iSCSI / NVMe/TCP | [Block protocol measurement plan](../ja/verification/block-protocol-matrix-plan.md) (Japanese) | 15 min |
| Read the iSCSI / NVMe/TCP measurement results | [Protocol measurement results](../ja/verification/perf-matrix-results.md) (Japanese), sections F-1 (iSCSI) and F-2 (NVMe/TCP) | 15 min |
| Check how block protocols relate to this architecture first | [Choosing, decision point 0](reference/decision-trees/choosing-this-architecture.md#the-decision-points-as-a-table) and [Alternatives](reference/comparison/alternatives.md#block-protocols-iscsi--nvmetcp) | 5 min |
| Confirm it on real hardware | [PoC checklist](poc-checklist.md) | 10 min |

> **The end-to-end core is verified with FSx for ONTAP on the cache side too.** An object written to
> the origin through the S3 Access Point was readable on the FlexCache cache volume over NFS in
> **p50 8 ms** (2026-08-09, ap-northeast-1, ONTAP 9.18.1P3D1 on both clusters, same-Region VPC
> peering, NFSv3, UNIX, 64 B, `actimeo=0`, n=30, boto3 persistent session).
> **The same direction was measured three times and p50 ranges from 7 to 14 ms.** SMB was measured under the same conditions
> ([FlexCache verification record](verification/flexcache-s3ap-visibility.md),
> [all directions](verification/cross-protocol-directions.md)).
>
> **The main path this repository holds out — the cache on on-premises ONTAP — is unverified.** So are
> remote or high-latency paths, NTFS, and more than one cache. The verified and unverified scopes are
> collected in one place in [Verification status](verification-status.md). Performance and cost
> figures that were not measured are not published here.

## Implementation patterns

The extension unit is split three ways — collect, serve, and the two joined — so that one can grow
without the others.

| Directory | Holds |
|---|---|
| [`patterns/collect/`](../../patterns/collect/) | Ingest over the S3 Access Point |
| [`patterns/serve/`](../../patterns/serve/) | Fan-out to NFS / SMB over FlexCache |
| [`patterns/pipelines/`](../../patterns/pipelines/) | Collect and serve combined, per workload |

The template is [`patterns/_template/`](../../patterns/_template/README.md). Scaffold with
`make new-pattern AXIS=collect SLUG=<name>`.

<details>
<summary><strong>📁 Repository layout</strong></summary>

```text
├── README.md                # Japanese hub
├── AGENTS.md                # Conventions for coding agents
├── llms.txt                 # Repository map for LLMs and crawlers
├── docs/
│   ├── ja/                  # Canonical
│   │   ├── architecture.md            # The shape of the architecture
│   │   ├── design-first-decisions.md  # What to decide before building
│   │   ├── support-matrix.md          # Support status and constraints
│   │   ├── verification-status.md     # Verified / unverified
│   │   ├── portability.md             # Replacing either layer
│   │   ├── poc-checklist.md           # Order of verification
│   │   └── reference/
│   │       ├── comparison/            # Alternatives
│   │       ├── decision-trees/        # How to choose
│   │       ├── glossary/              # Terminology
│   │       └── limits/                # Limit values
│   ├── en/                  # Tier 1 only
│   ├── i18n-manifest.txt    # Which document requires which languages
│   └── i18n-terms.md        # Translated terms, and what is never translated
├── patterns/                # collect / serve / pipelines
├── shared/                  # Modules shared between patterns
├── tools/                   # Documentation validators
├── scripts/                 # Maintenance helpers
└── tests/                   # Tests for the validators themselves
```

There is no `docs/ja/README.md`. GitHub renders the root `README.md` on the landing page, and that
file *is* the Japanese hub.

</details>

<details>
<summary><strong>🔧 Local verification</strong></summary>

```bash
pip install -r requirements-dev.txt   # ruff / pytest / cfn-lint, exact-pinned
npm install -g markdownlint-cli2      # not pip-installable
brew install gitleaks                 # not pip-installable

make help    # every target
make all     # the commit gate
```

`make all` runs lint, i18n parity, the switcher check, the publication audit, the secret scan, the
link check, the AGENTS.md budget, the English-document language check, the count check and the
tests. Run it **after the last edit**.

`make audit` checks naming (anything other than `FSx for ONTAP`), source markers, comparison
wording, and personal information. It also checks that FlexCache duality and attaching an
S3 Access Point are written as separate mechanisms, which they are.
`make counts` recomputes every pattern count stated in prose from `patterns/*/*/template.yaml`.

Authoring conventions are in [CONTRIBUTING.md](../../CONTRIBUTING.md) (Japanese).

</details>

<details>
<summary><strong>🌐 Localization policy</strong></summary>

Japanese is authoritative. A document's language is its directory (`docs/ja/` / `docs/en/`).
Filenames never carry an `.en` suffix.

| Tier | Scope | Languages |
|---|---|---|
| Tier 1 | Root `README.md` and `docs/en/README.md`, plus the documents listed in [`docs/i18n-manifest.txt`](../i18n-manifest.txt) | Japanese + English |
| Tier 2 | Documents not promoted yet | Japanese |

Every document under `docs/ja/` has been promoted, so Tier 2 is currently empty. It remains as a
mechanism: a new document is written in Japanese first and gets its English version once the content
has stopped moving. Starting a translation too early multiplies every later edit.

That English is less reliable than Japanese on accuracy is stated at the top of each document. The
translations are machine-assisted and have not had a native review before publication. Making it
possible for a reader to report a discrepancy comes first, and a translation error is then handled as
an ordinary fix.

The language switcher is never hand-written. `make switcher-write` generates it from the languages
that exist. Translated terms and the do-not-translate list are in
[`docs/i18n-terms.md`](../i18n-terms.md) (Japanese).

</details>

<details>
<summary><strong>🤖 For AI agents and crawlers</strong></summary>

| File | Purpose |
|---|---|
| [`llms.txt`](../../llms.txt) | Map of the whole repository ([llmstxt.org](https://llmstxt.org/)) |
| [`AGENTS.md`](../../AGENTS.md) | Conventions, prohibitions, verification steps |
| [`docs/ja/verification-status.md`](verification-status.md) | The stage of each claim (verified / documented / unverified / unconfirmed) |

**If you quote this repository**: the stage differs per claim. The end-to-end core is verified with
FSx for ONTAP on the cache side, but **the main path — the cache on on-premises ONTAP — is
unverified.** Do not cite content as established fact without checking its stage. "Unconfirmed" does not mean "unsupported". Numbers are
only meaningful together with the environment they were measured in — Region, ONTAP version,
configuration, object size, concurrency.

**The distinction most easily lost**: ONTAP FlexCache duality and attaching an FSx for ONTAP S3
Access Point to a volume are **separate mechanisms**. Never use the support status of one as
evidence for the other. This architecture uses neither. The distinction is set out in the
[glossary](reference/glossary/object-access-on-ontap.md).

</details>

## Related repositories

This repository covers **the architecture itself**: collect and serve described as one design, with
platform differences and unverified areas stated in tables. **It is not the entry point for
FSx for ONTAP as a whole.** What to read before choosing an architecture, and what is needed either
side of this one, lives in other repositories.

**Read first — before choosing an architecture**

| Repository | What is settled before you arrive here |
|---|---|
| [FSx-for-ONTAP-Adoption-Playbook](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook) | The lifecycle from evaluation to operations, and topics such as data protection, performance, cost and multi-protocol identity. **Each finding states how far its evidence goes.** Whether to adopt FSx for ONTAP at all, and how to migrate, belong there |
| [VMware-Migration-EC2-ONTAP](https://github.com/Yoshiki0705/VMware-Migration-EC2-ONTAP) | Migration routes from VMware ESXi to Amazon EC2 with FSx for ONTAP, verified on real hardware. The entry point when an existing ONTAP operating model is carried into AWS |
| [BLEA-FSx-for-ONTAP-Usecase](https://github.com/Yoshiki0705/BLEA-FSx-for-ONTAP-Usecase) | FSx for ONTAP on top of a guardrailed baseline, structured as a guest system use case |

**Downstream of collect — after the data arrives over the S3 API**

| Repository | What it adds |
|---|---|
| [FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns) | Serverless processing patterns starting from an S3 Access Point: event-driven pipelines, capacity guardrails, secrets rotation. **Individual patterns stay there** |
| [FSx-for-ONTAP-Lakehouse-Integrations](https://github.com/Yoshiki0705/FSx-for-ONTAP-Lakehouse-Integrations) | Reaching the collected data from data lake and lakehouse platforms |
| [FSx-for-ONTAP-Agentic-Access-Aware-RAG](https://github.com/Yoshiki0705/FSx-for-ONTAP-Agentic-Access-Aware-RAG) | The same data behind RAG, **with the file-side access controls reflected in what a search returns**. AWS CDK sample |
| [ONTAP-Edge-to-Cloud-AI](https://github.com/Yoshiki0705/ONTAP-Edge-to-Cloud-AI) | When collection starts at edge devices: aggregating scattered data before handing it to AI and analytics |

**After it is built — operations and protection**

| Repository | What it answers |
|---|---|
| [FSx-for-ONTAP-Observability-integrations](https://github.com/Yoshiki0705/FSx-for-ONTAP-Observability-integrations) | Shipping audit logs to external observability platforms, **without standing up EC2** — S3 Access Points and AWS Lambda. **This repository has no monitoring design.** After measuring performance, read on there |
| [FSx-for-ONTAP-Cyber-Resilience-Patterns](https://github.com/Yoshiki0705/FSx-for-ONTAP-Cyber-Resilience-Patterns) | Protecting the source of truth: ONTAP-side detection, FPolicy event-driven response, third-party file security integrations, storage-native data protection |

**The division of labour with the Playbook is an agreement, not a convention.** The measurements and
the environment that produces them are held here; the judgement built on them is held there. The
Playbook cites claims from here with their conditions, and **both sides carry a check that fails when
a cited string disappears** (`make incoming-probes`). Putting the same measurement in two places
means the copy that stops being updated outlives the one that was corrected.

## Disclaimer

This repository is technical information compiled by an individual and is not an official position
of any organisation. Statements touching governance or regulatory topics are **general design
considerations**, not legal or compliance judgements.

Support status depends on both the AWS service specification and the ONTAP version. "The
documentation says so" does not mean "it works". Confirm in your own environment before applying any
of this to production.

The Japanese version of this repository is authoritative for technical accuracy. The English version
is produced with machine assistance and has not been natively reviewed before publication. Where the
two disagree, Japanese takes precedence. Please open an issue if you find an error.

## Licence

MIT — [LICENSE](../../LICENSE)

---

<!-- lang-switcher:start -->
🌐 [日本語](../../README.md) | [English](README.md)
<!-- lang-switcher:end -->
