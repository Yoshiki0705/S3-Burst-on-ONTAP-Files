# The shape of the architecture — collect over the S3 API, consume over NFS / SMB

<!-- lang-switcher:start -->
🌐 [日本語](../ja/architecture.md) | [English](architecture.md) | [🏠 Repository home](README.md)
<!-- lang-switcher:end -->

Japanese is the authoritative version of this repository for technical accuracy; report any
discrepancy you find here.

This architecture splits into two layers. The **collect layer** takes writes over the S3 API, and the
**serve layer** distributes to consuming sites with FlexCache. The protocol on the reading side stays
NFS / SMB, and no separate copy or scheduled replication job is placed between the two.

**FlexCache is a sparse cache: it pulls the data that gets accessed from the origin and holds it on
the cache side.** That is not the same as no data transfer. What does not happen is the up-front copy
of everything, and the synchronisation machinery whose freshness and failures you would otherwise
own.

```mermaid
flowchart LR
    subgraph AWS["AWS"]
        APP[Application / data source]
        AP[S3 Access Point]
        ORIGIN[(FSx for ONTAP<br/>Origin volume)]
        APP -->|PutObject| AP
        AP --> ORIGIN
    end
    subgraph EDGE["Fan-out targets (ONTAP-based)"]
        C1[(Cache<br/>volume)]
        C2[(Cache<br/>volume)]
        N1[NFS client]
        S1[SMB client]
        C1 --> N1
        C2 --> S1
    end
    ORIGIN -.->|FlexCache| C1
    ORIGIN -.->|FlexCache| C2
```

The figure states the same thing as the table below. Mermaid is not rendered in every viewing
environment and is hard to read with a screen reader, so the grounds for a decision are always given
in a table or in the prose as well.

| Layer | What it uses | Protocol |
|---|---|---|
| Collect (write) | The S3 Access Point of Amazon FSx for NetApp ONTAP | S3 API |
| Source of truth | The Origin volume on FSx for ONTAP | — |
| Distribute | FlexCache | cluster / SVM peering between ONTAP systems |
| Consume (read-only in this repository's baseline) | The Cache volume at the fan-out target | NFS / SMB only |

**"Source of truth" names the volume that writes are directed to** — the Origin volume here. It is a
design commitment about the write path, and **not a claim that FlexCache resolves conflicts between
protocols, provides distributed locking, or guarantees application-level consistency.** How
simultaneous writes behave is in the
[S3 AP design guide](reference/limits/s3ap-design-guide.md).

## The S3 Access Point is attached on the Origin side only

This one point simplifies the design considerably. The Cache side offers no S3; it is used over
NFS / SMB.

- **The write path becomes a single path.** The source of truth is the Origin, and writes always go
  through the AWS-side S3 Access Point. **FlexCache can take writes** — write-around by default,
  write-back from ONTAP 9.15.1 — but **this repository's baseline** confines the Cache to reads, which
  keeps the write-back design decisions out of the subject. AWS describes FlexCache as best suited to
  read-intensive workflows ([replicating with FlexCache](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html)).
- **No S3 implementation differences are carried into the fan-out targets.** The feature that
  "presents files over S3" is implemented separately on each platform
  ([Glossary](reference/glossary/object-access-on-ontap.md)), and this architecture uses that feature in
  exactly one place, on the Origin side. All that is asked of the Cache side is FlexCache and
  NFS / SMB.
- As a result, a constraint such as "buckets for object access cannot be created on a cache volume on
  a given platform" does not affect this design, because object access is not used on the Cache side.

## The mechanisms that expose S3 on the Cache side are not used

ONTAP FlexCache duality permits ONTAP's own S3 access on a Cache volume, and it and attaching an FSx for ONTAP S3 Access Point to a volume are **separate mechanisms**.
The support status of one is not used as evidence for the other. This architecture uses neither.

Why the distinction is needed is set out in [Glossary](reference/glossary/object-access-on-ontap.md).
The support status as it currently stands is in [Support matrix](support-matrix.md), and what has been
checked and what has not is in [Verification status](verification-status.md).

## What to decide before creating the Origin volume

The origin's security style (UNIX or NTFS) pairs with the type of identity the S3 Access Point uses.
**Whether the cache inherits it from the origin is unconfirmed on this architecture's main path** —
what that rests on is another platform's requirements. If it does inherit, changing it later means
rebuilding the serve layer. **Deciding whether the site uses NFS or SMB before the origin volume
exists is therefore the safe order.** The reason is the asymmetry: the rework if the rule holds is
large, and there is nothing to lose if it does not.

The detail and the sources are collected in
[Decisions that come first](design-first-decisions.md). This is the only point worth reading before
Get Started, so it is kept apart from the other design decisions.

## What this architecture solves

- Collection is taken over the S3 API while the consuming side stays on NFS / SMB, with no separate
  copy or scheduled replication job between the two. Transfer happens for the range that is read
- The write path can be consolidated onto the S3 Access Point on the origin (a design statement of
  this repository; the measurements cited below did not verify that consolidation). **Authorization,
  however, is not a single layer.** A request passes two independent layers in order and has to
  clear both (Layer 1: the AWS side; Layer 2: the file system side). **Layer 1 (the AWS side) splits
  further into five stages, and they are not evaluated in a uniform order**
  ([configuring network access](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/configuring-network-access-for-s3-access-points.html)).

  1. **Stage 1: Network origin check** — for a VPC-origin access point, whether the request arrived
     through an endpoint in the bound VPC is checked **before any policy evaluation**. A mismatch
     here is denied before the remaining stages are evaluated
  2. **Stage 2: VPC endpoint policy** — applies only to requests that traverse a VPC endpoint
  3. **Stage 3: access point policy** — for same-account access, either this or the identity
     policy granting access is enough; **for cross-account access, both have to grant it**.
     Narrowing access within one account calls for an explicit **Deny** rather than a narrower
     `Allow` (an `Allow` alone leaves the identity policy's grant standing, so it does not restrict)
  4. **Stage 4: IAM identity policy** — evaluates the calling principal and the `s3:` action
  5. **Stage 5: Service control policies (SCPs)** — under AWS Organizations, an explicit deny
     reaches every account underneath it
     ([IAM's policy evaluation logic](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic_policy-eval-denyallow.html))

  **Stages 2 through 5 are evaluated together, and an explicit Deny in any of them overrides an
  Allow in the others.** Only stage 1 stands ahead of that group in order. **All five stages in
  Layer 1 being configured correctly does not rule out a denial from a separate cause** — in a
  centralized VPC endpoint architecture, a mismatch between the VPC origin's bound VPC and the VPC
  the traffic actually traversed can still deny the request, typically because a Route 53 Resolver
  forwarding rule redirected DNS to a shared endpoint in another VPC
  ([documented](https://repost.aws/articles/ARIOhwOHPMSOupacb7AbcdAQ/managing-fsxn-s3-access-points-in-centralized-vpc-endpoint-architectures);
  diagnose it from CloudTrail's `vpcEndpointId` and `vpcEndpointAccountId`).
  **This architecture has not measured any of this; the statement rests on the published
  documentation and the AWS re:Post article.**

  Layer 2 (the file system side) evaluates the file permissions — mode bits or ACLs — held by the
  one identity fixed on the access point. **Neither layer subtracts from the other.** That the
  stages inside Layer 1 combine, and that an `Allow` alone therefore does not restrict, is
  confirmed by a [measurement](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/en/domains/security-governance/notes/access-point-authorization-layers.md#layer-1--what-the-union-implies) — taken against stage 3's access point policy and stage 4's
  identity-based policy combined, and not against stage 1's network origin check or stage 2's VPC
  endpoint policy. The
  [paired measurement](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/en/domains/security-governance/notes/access-point-authorization-layers.md#layer-2--file-system-permissions-are-what-narrow-access) confirming Layer 2 is what narrows access is in the same record
- **Consolidating it collapses the audit subject too.** What ONTAP's file access auditing retains is
  the SID of the identity fixed on the access point: `SubjectUserName` and `SubjectDomainName` are
  `Not Present`, and `SubjectIP` is an AWS service-side address that differed between two consecutive
  requests from one client. Identifying the caller needs correlation with AWS CloudTrail. **Where
  file-level operations have to be attributed per subject, splitting access points is what sets the
  granularity of the audit.** The splitting is a consequence drawn from that measurement, not a
  measurement itself ([measured](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/en/domains/security-governance/notes/access-point-authorization-layers.md#who-appears-in-the-audit-log); what cannot be attributed is listed in
  [limits](reference/limits/s3-access-point.md#what-the-audit-trail-can-and-cannot-attribute))
- Localized reads. Only the range that is needed is brought to the consuming site
- Replacing the collect layer with another platform does not change the design of the serve layer
  ([Portability](portability.md))

## What this architecture does not solve

**An S3 Access Point attached to FSx for ONTAP supports a subset of the S3 API, not the whole of Amazon S3** ([compatibility table](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)). Being able to tell early which workloads do not apply
accounts for half the value of considering this architecture.

| Expectation | Reality |
|---|---|
| Every S3 feature is available | It is not. The FSx for ONTAP S3 Access Point supports a limited set of operations, and event notifications, lifecycle and versioning are out of scope |
| Any object name can be used | It cannot. An S3 name is up to 1024 bytes and a file / directory name up to 255 characters. `part1/part2` and `part1/part2/part3` cannot exist at the same time on NAS ([NAS data requirements](https://docs.netapp.com/us-en/ontap/s3-multiprotocol/nas-data-requirements-client-access-reference.html)) |
| A flat namespace can be handled the way an object store handles it | It cannot. Every name without a slash collects in the root directory, and in quantity that becomes a performance problem. The source above states explicitly that an object store is the more suitable choice for applications that make heavy use of names that are not NAS-friendly |
| Reads over S3 work on the Cache side as well | Not in this architecture. As above, FlexCache duality and attaching an S3 Access Point are separate mechanisms, and the support status of the former is not evidence for the latter |
| Writing to the Cache side is faster | FlexCache can take writes, but this architecture confines the Cache to reads and consolidates writes on the Origin-side S3 Access Point |
| Billing works the same way as an S3 bucket | It does not. On top of SSD capacity, the capacity pool, SSD IOPS, throughput capacity and backups, **requests and data transfer through the S3 Access Point are charged as well** ([FSx for ONTAP pricing](https://aws.amazon.com/fsx/netapp-ontap/pricing/)). The dimensions are mapped in [FinOps cost structure](reference/comparison/finops-s3-vs-s3ap.md) |
| The procedure is the same on any platform | It is not. Supported configurations and minimum versions differ ([Portability](portability.md)) |
| The Cache side has the same features as the Origin | It does not. **Snapshots, SnapRestore, cloning, SnapMirror and quotas are all unsupported on a FlexCache volume**, and **the cache itself cannot be tiered** ([supported and unsupported features](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html)). The two consequences below decide the design |
| Tiering keeps a large Cache cheap | It does not. **A FlexCache volume cannot be tiered**, so its capacity sits entirely on the performance tier |

### The Cache side is not a recovery unit

**What is unsupported on the cache decides how this architecture recovers.**
[Supported and unsupported features for ONTAP FlexCache volumes](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html)
lists **snapshots, SnapRestore, volume cloning, tamperproof snapshots and asynchronous
SnapMirror as unsupported on a FlexCache volume.** The row-by-row list is in the
[support matrix](support-matrix.md).

**That leaves exactly one design.**

| Decision | The answer here |
|---|---|
| Recovering a broken cache | **Refill it from the origin.** There is no way to hold a recovery point on the cache |
| What gets backed up | **The origin volume only.** The cache is not counted as a backup target |
| Tamper-proof retention | Considered on the origin side only |
| Per-tenant capacity control | Origin-side quotas and qtrees. **Neither can be set on the cache** |

**This is a constraint, not a defect.** The cache is a sparse read-side replica and the
authoritative data is at the origin. **Counting the cache as "another copy" means counting
something unprotected as protected.**

### Cache capacity cannot be lowered by tiering

**A cache can be created for an origin that has FabricPool tiering enabled** (ONTAP 9.7 and
later). **The FlexCache volume itself, however, cannot be tiered** — same table.

**So cache capacity sits entirely on the performance tier.** What keeps it small is not tiering
but the fact that a cache is sparse. The
[sizing guidance](https://docs.netapp.com/us-en/ontap/flexcache/sizing-concept.html) gives
**at least 10 percent of the origin** as the best practice, and that is what an estimate rests on.

**"Hold everything on the cache side and let tiering make the cold part cheap" does not work.**
An estimate built on it accumulates performance-tier capacity once per consuming site.

## Representative use cases

"Collect with the cloud's S3 API, consume with the site's NFS / SMB" — workloads with this structure
exist in every industry.

| Industry | Collect side | Consume side | Reference |
|---|---|---|---|
| Automotive (AV/ADAS) | Aggregate driving logs and sensor data into S3 | Replay over NFS on a HiL test bench | [Hybrid Cloud HiL](https://aws.amazon.com/blogs/industries/accelerating-hil-testing-for-av-adas-with-a-hybrid-cloud-approach-aws-and-netapp/) |
| Semiconductor (EDA) | Stage design job input and output in S3 | Run on a toolchain over NFS (Synopsys, Cadence) | [EDA Scale with FSx for ONTAP](https://aws.amazon.com/cn/blogs/industries/eda-scale-with-fsx-for-netapp-ontap-and-ibm-lsf/) |
| Media and VFX | Aggregate rendering assets in S3 | Production workstations mount over SMB/NFS | [FlexCache: distributed product development](https://www.netapp.com/data-storage/what-is-flex-cache/) |
| Oil and gas | Upload seismic survey data to S3 | Mount over NFS on interpretation workstations | [VDI for Subsurface O&G](https://docs.aws.amazon.com/solutions/deploying-vdi-for-subsurface-oil-and-gas-on-aws/index.html) |
| Life sciences | Store genome sequencer output in S3 | HPC processes it over NFS | A fixed pipeline: sequencer → S3 → NFS |
| Manufacturing and quality inspection | Collect inspection camera images in S3 | Line terminals read over NFS | The flow image → judgment → archive |
| Remote work | Update central data through S3 | Remote WorkSpaces access it with FlexCache | [FlexCache in WorkSpaces](https://community.netapp.com/t5/Tech-ONTAP-Blogs/Accelerating-Remote-Work-Harnessing-FlexCache-in-AWS-WorkSpaces-for-Data/ba-p/451852) |
| IoT and edge | Stream sensor data to S3 | On-site analysis equipment reads over NFS | On-site gateway → cloud → on-site |

The structure they share: few write sites (often one), many read sites. Writes are bursty, and reads
take only the range that is needed.

The EDA tool names, the media and VFX reference link, and the one-line examples for life sciences,
manufacturing and IoT come from the table in the 2026-08-10 article. These statements have no measurement
in this configuration and no public source for the industry's tendencies.

### Mapping to HiL testing (detail)

In AV / ADAS development, driving logs and sensor data recorded in a real vehicle are replayed on a
test bench that has the actual ECU built into it, and verified there. An effort on hybrid cloud by
AWS and NetApp is published
([Accelerating HiL Testing for AV/ADAS with a Hybrid Cloud Approach](https://aws.amazon.com/blogs/industries/accelerating-hil-testing-for-av-adas-with-a-hybrid-cloud-approach-aws-and-netapp/)).

The mapping below is this repository's own arrangement, not a claim made by that article. **That
article does not propose this architecture — the S3 Access Point combined with FlexCache.**

The left column states **what this worked example assumes**. It is not a claim that every HiL
environment looks like this; check the left column against your own before reading across.

| What this worked example assumes | How this architecture takes it |
|---|---|
| The test bench contains the actual ECU, is physically on-premises, and cannot be relocated | Place a Cache volume on the bench side and mount it over NFS / SMB |
| Collection, pre-processing and cataloguing are to run on the cloud side | `PutObject` to the S3 Access Point. **Speaking S3 is not sufficient on its own:** check per application or AWS service whether it accepts an access point ARN or alias, and whether the operations it needs are in the [compatibility table](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html) |
| Replay uses the part needed for that test, not the whole data set | FlexCache is a sparse cache that pulls in only the range that is read; it does not replicate everything |
| The same data set is used on several benches and at several sites | Fan out from one Origin to several Cache volumes. **The behaviour as the number of fan-out targets grows is unverified** ([verification status](verification-status.md)) |
| Nothing is written back during replay, and results go out by another path | This fits the baseline here, which confines the Cache to reads. **Where write-back is needed, FlexCache's write modes come into it** and the case moves outside this worked example |
| Transferring all of the data to each site is to be avoided | Only the range actually read is transferred |

Workloads with the same structure are not limited to HiL. Collecting measurement data and
distributing it to on-site analysis equipment, collecting rendering assets and distributing them to
production sites, collecting inspection images and distributing them to reading terminals — the shape
of "collect in the cloud, consume over the site's file protocol" is common to all of them.

## Related documents

| Document | Contents |
|---|---|
| [Decisions that come first](design-first-decisions.md) | Items that have to be settled before the Origin is created |
| [Glossary](reference/glossary/object-access-on-ontap.md) | The names given to the "present files over S3" feature, and the differences in what implements it |
| [S3 AP design guide](reference/limits/s3ap-design-guide.md) | Supported operations, concurrency design, directory design, volume design, and the discovery strategy on the NFS side |
| [Support matrix](support-matrix.md) | Support status and minimum versions for the collect and serve layers |
| [Verification status](verification-status.md) | The line between verified and unverified |
| [Portability](portability.md) | Replacing the collect layer or the serve layer per platform |
| [Comparison with alternatives](reference/comparison/alternatives.md) | The conditions other approaches suit and do not suit |
| [FinOps cost structure](reference/comparison/finops-s3-vs-s3ap.md) | Differences in the billing dimensions, estimates per configuration, and the effect on surrounding workloads |
| [How to choose](reference/decision-trees/choosing-this-architecture.md) | Deciding whether to adopt this architecture |
| [PoC checklist](poc-checklist.md) | What to confirm, and in what order |

---

<!-- lang-switcher:start -->
🌐 [日本語](../ja/architecture.md) | [English](architecture.md) | [🏠 Repository home](README.md)
<!-- lang-switcher:end -->
