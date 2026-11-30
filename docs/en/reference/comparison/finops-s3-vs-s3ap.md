# FinOps — the cost structure of a standard S3 bucket and an FSx for ONTAP S3 Access Point

<!-- lang-switcher:start -->
🌐 [日本語](../../../ja/reference/comparison/finops-s3-vs-s3ap.md) | [English](finops-s3-vs-s3ap.md) | [🏠 Repository home](../../README.md)
<!-- lang-switcher:end -->

Japanese is the authoritative version of this repository for technical accuracy; report any
discrepancy you find here.

Cost becomes a problem in two typical places.

One is the **read side**. Data placed in S3 is read over the S3 API by consumers outside AWS. Read
the same file many times and data transfer is charged on the bytes that left the Region, multiplying
by the number of reads. GET requests scale with the count too.
This is what the architecture is trying to solve.

The other is the **collect side**, where making the entry point an S3 bucket or an FSx for ONTAP S3
AP changes how request and storage rates show up.

This document breaks both down into billing dimensions and estimates several configurations. The
read side comes first because that is where the larger figure tends to be.

This is not a table for picking the cheaper option. What a FinOps decision needs is which dimension
the cost lands on, what that dimension imposes on the surrounding workloads, and what becomes fixed
once the configuration is chosen.

How the numbers are handled, stated up front. **Unit prices are real values read from the AWS Price
List API**, with the Region and the date applicability starts. **Usage figures are assumptions**, and
the monthly totals derived from them are estimates. The two are never mixed into one table, so that
an estimate is not mistaken for a measurement.

## The conclusion

| Situation | The choice that suits it on cost | Why |
|---|---|---|
| The same data is read repeatedly from outside AWS | FSx for ONTAP + FlexCache | Transfer is charged on bytes read. A cache carries the working set once |
| Read from outside AWS, but each piece of data only once | Read S3 directly | The same bytes move, and there is no reason to carry a file system floor |
| The consumers can move into AWS | Consider moving them first | Transfer within a Region is free, and that is larger than anything the storage layer moves |
| The consumers are Linux in AWS and need POSIX with S3 as the source of truth | S3 Files | With large objects the difference from reading directly is small. NFSv3 and SMB are out of scope |
| The consumers speak the S3 API and no file protocol is needed | An S3 bucket alone | There is no reason to carry the FSx for ONTAP floor |
| Small objects written often | FSx for ONTAP S3 AP | The request rate becomes the dominant term and the gap is wide. The threshold is calculated under [estimates](#estimates) |
| Large objects handled infrequently, and the consumers require NFS or SMB | The cost difference is small | The reason to choose is not cost but whether you want to run a sync job |
| FSx for ONTAP is already there | FSx for ONTAP S3 AP | The comparison becomes an increment. The floor is carried by the existing workload |
| A new FSx for ONTAP file system is required, and both the data volume and the requirements are small | An S3 bucket alone, or revisit the requirement | You need a reason that recovers the monthly floor |
| Mostly long-term retention, rarely read | Leave it in the FSx for ONTAP capacity pool, or use the S3 Glacier storage classes | The capacity pool is priced close to S3 Standard (Single-AZ $0.0238, S3 Standard first 50 TB $0.025, both per GB-month; ap-northeast-1, Price List API, retrieved 2026-11-24 and 2026-11-25) and keeps file paths and access rights unchanged. Move to Glacier when you want a lower unit price still, or need S3 Lifecycle, S3 Object Lock or event notifications. Tiering lowers the SSD charge only if you also reduce the provisioned SSD capacity ([decision section, in Japanese](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/s3-access-points-server-side-copy-use-cases.md)) |
| What the distribution side needs is the working set, not all of the data | A FlexCache cache volume | The cache is sparse, so roughly a tenth of the origin in SSD is enough |
| The consumers are Linux compute in AWS and the mount helper can be installed | S3 Files | No FSx for ONTAP floor. Cheaper still with large objects |
| The consumers are equipment whose configuration cannot be changed, need SMB, or are outside AWS | FSx for ONTAP S3 AP + FlexCache | S3 Files targets Linux on EC2 / Lambda / EKS / ECS and does not offer SMB |
| All of the data has to be local at the distribution site at all times | A full copy (SnapMirror or similar) | A cache cannot be tiered, so holding everything in one costs more than a copy |

Two axes narrow the field before cost does: the protocols the consumers can speak, and the write
path.

- [Supported protocols and versions side by side](#supported-protocols-and-versions-side-by-side) — whether there is equipment fixed on NFSv3, or a stage of the pipeline that uses SMB, narrows the options first
- [Writing on the distribution side](#writing-on-the-distribution-side--the-two-flexcache-modes) — a cache is writable, and freshness and latency come out differently under the default write-around and asynchronous write-back

## How the billing dimensions correspond

"Put an object and read it" is the same sentence on both sides, but the axes charged for are not the
same. An item one side has and the other does not is a design constraint as it stands.

| Dimension | S3 bucket | FSx for ONTAP + S3 AP |
|---|---|---|
| Storage | GB-Mo per storage class, banded down by volume | GB-Mo of SSD and GB-Mo of capacity pool |
| Storage floor | None | 1 TiB of SSD |
| Bandwidth | No provisioning needed in advance | Throughput capacity chosen in advance, in MBps-Mo |
| IOPS | Not a billed item | 3 IOPS per GiB of SSD included. Anything beyond that in IOPS-Mo |
| Requests | Tier 1 / Tier 2, priced differently per storage class | Tier 1 / Tier 2 through an S3 AP (their own rates), plus capacity pool reads and writes |
| Retrieval | Infrequent-access tiers and the Glacier classes charge per GB retrieved | No such item. The capacity pool is charged per request |
| Minimum storage duration | 30 days for the infrequent-access tiers, longer for the Glacier classes | None |
| Minimum billable object size | 128 KB for Standard-IA | None |
| Tiering | Lifecycle transitions carry a request charge | Automatic tiering. The transition itself is not a billed item |
| Backup | Versioning and replication are charged as capacity | GB-Mo of backup storage |
| Data transfer | Standard S3 data transfer rates | Traffic through an S3 AP is treated as standard S3 data transfer too |
| Compliance retention | Object Lock (no additional charge) | SnapLock (a separate licence item) |
| Software licence | None | ONTAP's data management features need no additional licence. SnapLock is separate |
| Reading over a file protocol | Adding S3 Files puts high-performance storage plus read and write charges on top of the authoritative bucket | A FlexCache cache volume. It cannot be tiered, so all of it is SSD |

## Three structural differences

### 1. Whether there is a floor

An S3 bucket charges for what is used and has no floor. The smallest FSx for ONTAP file system is
1 TiB of SSD and one throughput capacity step, billed every month whatever the usage.
Building a new one needs a reason that recovers that floor. Where one already exists, this item
drops out of the comparison.

### 2. Requests are not priced the same way on both sides

The same `PutObject` carries a different rate depending on whether it lands on an S3 bucket or an
FSx for ONTAP volume. The FSx for ONTAP side is cheaper: by more than 4x on PUT and more than 12x on
GET.

### 3. Storage rates are asymmetric too, and the capacity pool reverses them

SSD is more expensive than S3 Standard. The capacity pool is cheaper than S3 Standard. Which way the
total leans depends on the tiering ratio and on storage efficiency, so "FSx for ONTAP storage is
expensive" and "it is cheap" are both unsupportable as blanket statements.

## What constrains dropping an S3 storage class

Dropping a tier to cut the storage rate gives the saving back on another dimension. In a collection
workload writing small objects often, that return tends to bite.

| Constraint | What it is | Source |
|---|---|---|
| Minimum billable object size | 128 KB for Standard-IA. A 6 KB object is billed as 128 KB | [S3 FAQ](https://aws.amazon.com/s3/faqs/) |
| Minimum storage duration | 30 days for Standard-IA and One Zone-IA, 90 days for Glacier Flexible Retrieval, 180 days for Glacier Deep Archive | [Lifecycle considerations](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html) |
| Transition requests | Moving data by PUT / COPY / lifecycle carries a request charge | [S3 pricing](https://aws.amazon.com/s3/pricing/) |
| Retrieval charges | Standard-IA and the Glacier classes add a per-GB retrieval charge | Price List API (the unit price table below) |
| Higher request rates | Dropping a tier raises the Tier 1 and Tier 2 rates | Price List API (the unit price table below) |
| Excluded from Intelligent-Tiering | Objects under 128 KB are not auto-tiered and continue to be charged at the frequent-access rate | [S3 pricing](https://aws.amazon.com/s3/pricing/) |

The last row bears directly on small-object collection. Putting telemetry averaging 64 KiB into
Intelligent-Tiering produces no tiering saving at all. Objects under 128 KB keep being charged in the
frequent-access tier.

## What constrains the FSx for ONTAP configuration

| Constraint | What it is |
|---|---|
| The deployment type cannot be changed | Generation and AZ configuration are fixed at creation. Migrating means restoring from backup, SnapMirror, or DataSync |
| Multi-AZ doubles the SSD rate | Decide on whether tolerance of an AZ failure is a requirement. Transfer for cross-AZ replication is included in the throughput charge |
| Cross-AZ access on Single-AZ | Reading or writing from outside the file system's preferred AZ is $0.01/GB in each direction. It does not arise on Multi-AZ file systems created on or after 2022-02-23 |
| Throughput rises in steps | Chosen from a list, not a continuous value. One step up is one step up in cost |
| The second generation starts at 384 MBps | Three steps above the first generation's 128 MBps. With no use for the ceilings (512 TiB of SSD, 200,000 IOPS, up to 12 HA pairs on Single-AZ), that is headroom paid for and left idle |
| A cache volume cannot be tiered | A FabricPool origin can be cached, but the cache volume itself is not tiered ([supported and unsupported features](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html)). All of the distribution side sits on SSD |
| Cache sizing decides the cost | The working set is enough, not all of the origin. NetApp's sizing guidance is at least 10%, which is also the default at creation ([sizing guidance](https://docs.netapp.com/us-en/ontap/flexcache/sizing-concept.html)) |

Sources are [availability and deployment options](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/high-availability-AZ.html)
and [FSx for ONTAP pricing](https://aws.amazon.com/fsx/netapp-ontap/pricing/).

### The gap between the step you buy and the figure you get

**Throughput capacity is a billing unit, not a guaranteed achieved figure.** Sizing from the step
alone can leave you short of what you paid for.

Two steps were measured (2026-09-01, ap-northeast-1, SINGLE_AZ_1, 8 MiB objects, writes over the
S3 API, concurrency 64 — the record is
[in Japanese](../../../ja/verification/throughput-iops-concurrency.md) (Japanese)).

| Step purchased | Step per month ($0.906/MBps-Mo) | Write measured | The limit that actually bound |
|---|---|---|---|
| 128 MBps | about $116 | 129.5 MB/s | the purchased step (128 MBps) |
| 2048 MBps | about $1,855 | 497.1 MB/s | **the 750 MBps write ceiling**, not the step |

**16 times the cost for 3.8 times the write throughput.** The reason is not that the step went
unconsumed; it is that **at 2048 MBps the purchased step is not the write ceiling at all.**

### Three limits apply, and the real one is the lowest

The [performance specifications](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/performance.html)
name three. For a first-generation Single-AZ file system in ap-northeast-1:

| Limit | Value |
|---|---|
| Purchased throughput capacity (disk throughput) | the step (128 / 256 / … / 2,048 MBps) |
| **Disk throughput from the SSD side** | **768 MBps per TiB** (while SSD IOPS are on `AUTOMATIC`) |
| **Write ceiling per HA pair** | **750 MBps** (reads: 2,048 MBps) |

**The second is the one cost design misses.** On a file system with 1 TiB of SSD and SSD IOPS left
on `AUTOMATIC`, disk throughput stops at 768 MBps however high the throughput capacity goes.

**There are two ways past it, and they differ by an order of magnitude in unit price.**

| Way past it | Billed as | Monthly, for 1 TiB at the equivalent of 40,000 IOPS |
|---|---|---|
| Raise SSD capacity to 2.67 TiB or more | SSD storage, $0.15/GB-Mo | **about $257** for the extra 1.67 TiB |
| **Set SSD IOPS to `USER_PROVISIONED`** | provisioned SSD IOPS, $0.0204/IOPS-Mo | **about $753** for the extra 36,928 IOPS |

> **Cost note.** The capacity side looks cheaper, and the capacity is usable afterwards, so the real
> question is whether the capacity is wanted. When it is not, and only the ceiling is in the way, the
> IOPS side is the one that applies.

**The IOPS side was measured.** Raising SSD IOPS from 3,072 to 40,000 and changing nothing else took
a 280 GiB read from **286.1 to 2,042.1 MB/s, 7.14 times**. **So 768 MBps is not a ceiling set by
capacity; it is the default IOPS level restated in MB/s.**

> **Before using this for a spending decision: the 7.14x is an observation with no established
> mechanism.** CloudWatch later showed that on the fast side **98.5 to 99.9% of the bytes never
> reached the disks** -- 280 GiB exceeds this step's 238 GiB cache by only 18%. A repeat also moved
> 2,042.1 to 2,667.2, so the "99.7% of the step" figure does not reproduce. **Before paying $753 a
> month for provisioned IOPS, check `DiskReadBytes` over `DataReadBytes` in your own environment and
> establish that the reads really come from disk.** If they come from cache, buying IOPS will not
> move them.

So **stepping up alone does not buy performance.** In the measurement above, adding $1,739 a month
to the step ($116 to $1,855) moved writes from 129.5 to 497.1 MB/s. The write ceiling with the step
alone is 750 MBps, so going beyond it means raising something else at the same time.

**And the first thing to check costs nothing.** A default Linux NFS mount opens one TCP connection
per server, which stopped at about 590 MB/s here. `nconnect=16` alone moved the same measurement into
the 2,000 MB/s range. **Look there before adding a billed dimension.**

### Consequences for cost design

- **Before stepping up, establish which limit you are hitting.** If it is the step, stepping up
  helps. If it is SSD IOPS or the write ceiling, stepping up is just spending. **If it is the client
  mount, nothing you buy will move it.**
- **The step barely affects reads.** On the 128 MBps file system reads reached 579.3 MB/s, and
  raising the step 16-fold gave 654.8 MB/s, a factor of 1.13 — because the read ceiling is
  2,048 MBps and is set independently of the step. **For a read-dominated workload, stepping up
  buys little for the money.**
- **Without enough concurrency the step cannot be consumed.** There is a fixed cost of roughly
  330 ms per request (see [the design guide](../limits/s3ap-design-guide.md#how-to-decide-concurrency)).
- **Changing the step is online but not immediate.** The 128 to 2048 update took 24 minutes. For a
  temporary increase during verification, budget close to an hour of the higher step across the
  round trip.

**The measured figures are one environment measured once.** The limit values are quoted from the
published specifications; the measurement confirms that the step bound the 128 MBps case and did
not bind the 2048 MBps one.

### Provisioning more SSD IOPS does not raise the rate available through S3

Additional SSD IOPS is a billed dimension at $0.0204/IOPS-Mo. **For a workload going through the S3
Access Point, buying more of it does not help.**

Measured with 4 KiB and 64 KiB objects, the request rate plateaued at **about 420 req/s for writes
and 600 for reads**, which is 14 to 20 percent of the 3,072 SSD IOPS the file system had (the record
is [in Japanese](../../../ja/verification/throughput-iops-concurrency.md#小さいオブジェクトの-iops) (Japanese)).
The limit is the S3 API request path.

**Before adding IOPS charges to an estimate for many small objects, establish which path is the
constraint.** SSD IOPS does work for the file protocols; it does nothing for the S3 portion.

### The unit of capacity planning is opposite on the two sides

**The same MB/s figure behaves in opposite directions when clients are added.** Measured from one
host, then two simultaneously (8 MiB objects, concurrency 16):

| Target | 1 host | 2 hosts, summed | What it means |
|---|---|---|---|
| FSx for ONTAP S3 AP read | 585.3 | **592.5** | the purchased capacity is shared |
| Amazon S3 read | 649.3 | **1308.9** | the client was the limit |

In MB/s. For cost design:

- **FSx for ONTAP side**: more readers do not raise the total. **Cost is set per file system, and
  adding clients is not the same as buying capacity.** Raising the total means raising the step or
  the SSD capacity (see the three limits above).
- **Amazon S3 side**: the total grows close to linearly with client count and adds nothing on the
  storage side. **Cost is set by request count and data volume; there is no bandwidth line item.**

So **the same change, more readers in parallel, leads to a capacity decision on one side and only to
higher request charges on the other.** It is an easy pair to confuse when estimating.

## How storage efficiency is handled

The figures in the estimates move a great deal with the storage efficiency assumption. Where the
numbers come from, first.

AWS publishes typical savings per workload ([managing storage capacity](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/managing-storage-capacity.html)).

| Workload | Compression only | Deduplication only | Compression + deduplication |
|---|---|---|---|
| General-purpose file sharing | 50% | 30% | 65% |
| Virtual servers and desktops | 55% | 70% | 70% |
| Databases | 65-70% | 0% | 65-70% |
| Engineering data | 55% | 30% | 75% |
| Seismic data | 40% | 3% | 40% |

Each scenario's SSD-tier efficiency is the closest workload from this table. Which one was applied,
and why, is stated in each scenario's assumptions.

### Tiering changes the premise

**Background efficiency processing does not run on tiered data.** Only reductions applied while the
block was on SSD carry over to the pool, and a block tiered before efficiency ran stays in the pool
with no reduction at all.

| Source | What it says |
|---|---|
| [FSx for ONTAP documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/manage-vol-SE.html) | Background efficiency is not run on data after it has been tiered to the capacity pool. Reductions from its time on SSD do carry over |
| [NetApp KB](https://kb.netapp.com/Advice_and_Troubleshooting/Data_Storage_Software/ONTAP_OS/Does_ONTAP_apply_efficiencies_to_blocks_that_are_tiered-out_to_Fabricpool%3F) | Blocks tiered before efficiency was applied remain in the capacity tier without it |

The capacity pool tier therefore cannot be given the same figure as the SSD tier. The estimates below
assume the pool tier is **50% of the SSD tier**. That is an assumption, not a sourced value. With a
short cooling period, or an `All` policy, it tends towards 0%. At `AUTO` with the 31-day default there
is room for efficiency to run before tiering.

Treat an assumption above 40% with care in an environment where tiering is enabled. An optimistic
premise works in the direction of making this architecture look cheaper than it is (the options that
use S3 for storage do not benefit from ONTAP efficiency, so their figures do not move). How much it
matters is visible in the sensitivity table under [estimates](#estimates).

### FlexClone is a third efficiency mechanism

Deduplication and compression fold identical byte sequences into one. FlexClone **adds references to
the same byte sequence**. It is not in the model below, but where collected data gets duplicated as
part of an operation, this is what moves the money.

Measured 2026-08-26, ap-northeast-1, ONTAP 9.18.1P3D1, on a UNIX volume with an S3 Access Point
attached:

| Point | Logical used | Physical used |
|---|---|---|
| Just after one 256 MiB file was PUT over S3 | — | 253,534,208 B |
| After cloning that file four times at file granularity | 1,350,942,720 B | 277,200,896 B |

Logical grew to five copies; physical grew by about 23 MB. **FSx for ONTAP bills provisioned SSD
capacity, so there is no need to provision capacity per duplicate.**

Doing the same on S3 requires `CopyObject`, each duplicate carries full storage charges, and the copy
requests are billed on top. **That difference is structural, and a unit rate does not close it.**

The other side, at the same granularity.

| Constraint | What it means |
|---|---|
| Changes written to the clone are not shared | NetApp states that copies consume no storage except what is required for metadata until changes are written to the copy ([FlexClone volumes, files, and LUNs](https://docs.netapp.com/us-en/ontap/concepts/flexclone-volumes-files-luns-concept.html)). Whatever is written consumes new blocks. A newly created clone uses about 0.5% of its nominal size for metadata ([determining space used](https://docs.netapp.com/us-en/ontap/volumes/determine-space-used-flexclone-task.html)) |
| A split ends the sharing | The explicit operation that turns a clone into an ordinary FlexVol (`volume clone split start`). **From ONTAP 9.4, on AFF systems where the volume guarantee is `none`, the split shares the physical blocks and does not copy the data, and space efficiency is preserved.** After the split, however, both the parent and the clone require the full space allocation set by their volume guarantees. Check the space needed beforehand with `volume clone show -estimate` ([splitting procedure](https://docs.netapp.com/us-en/ontap/volumes/split-flexclone-from-parent-task.html)). **Not measured on this path** (documented) |
| Referenced blocks are not released | Deleting data on the parent does not return capacity while a clone or a snapshot still references it |
| The bill does not move unless provisioning comes down | The saving appears only as capacity you did not have to provision. Where headroom is already generous, the invoice does not change |
| Teardown gains an ordering constraint | Delete the clone before the parent. While it sits in ONTAP's volume recovery queue the parent keeps `clone.has_flexclone` at `true`, and the AWS-side `delete-volume` silently reverts ([interoperability](../limits/s3ap-interoperability.md)) |
| A volume-granularity clone has a wait before it can be used | Attaching an access point to the clone needs an `fsvol-` identifier, and a volume created through the ONTAP API took 599 to 1,177 s to appear on the AWS side. A file-granularity clone lands in the same volume and has no such wait |

## Estimates

The following is generated by `tools/finops_model.py`. Regenerate it with `make finops-write`
whenever a unit price changes. `make finops` detects a mismatch between the generated block and the
current model, and is part of the commit gate.
The figure of where the lower subtotal changes sides when an assumption moves is at the end of this section: [Break-even map for pattern P4](#break-even-map-for-pattern-p4).

<!-- finops-model:begin -->

<!-- Generated. Do not edit. Regenerate with tools/finops_model.py -->

### Unit prices

Asia Pacific (Tokyo) (`ap-northeast-1`), on demand, excluding tax. Read from the AWS Price List API on 2026-08-09; `effective` is the date the API returned as the start of applicability.

**These are the values as read on that date.** Check the current ones against [S3 pricing](https://aws.amazon.com/s3/pricing/) and [FSx for ONTAP pricing](https://aws.amazon.com/fsx/netapp-ontap/pricing/), and regenerate with `make finops-write` when updating them (`make finops` detects the drift).

| Service | Billed item | Unit price | effective |
|---|---|---|---|
| S3 | S3 Standard storage (first 50 TiB) | $0.025 / GB-Mo | 2026-08-01 |
| S3 | S3 Standard-IA storage | $0.0138 / GB-Mo | 2026-08-01 |
| S3 | S3 One Zone-IA storage | $0.011 / GB-Mo | 2026-08-01 |
| S3 | S3 Glacier Instant Retrieval storage | $0.005 / GB-Mo | 2026-08-01 |
| S3 | S3 Intelligent-Tiering Frequent Access tier | $0.025 / GB-Mo | 2026-08-01 |
| S3 | S3 Intelligent-Tiering Infrequent Access tier | $0.0138 / GB-Mo | 2026-08-01 |
| S3 | S3 Intelligent-Tiering Archive Instant Access tier | $0.005 / GB-Mo | 2026-08-01 |
| S3 | S3 standard PUT / COPY / POST / LIST | $0.0047 / 1,000 | 2026-08-01 |
| S3 | S3 standard GET and all other requests | $0.00037 / 1,000 | 2026-08-01 |
| S3 | S3 Standard-IA PUT / COPY / POST / LIST | $0.01 / 1,000 | 2026-08-01 |
| S3 | S3 Standard-IA GET and all other requests | $0.001 / 1,000 | 2026-08-01 |
| S3 | S3 Standard-IA retrieval | $0.01 / GB | 2026-08-01 |
| S3 | S3 Glacier Instant Retrieval retrieval | $0.03 / GB | 2026-08-01 |
| S3 | PUT / COPY / POST / LIST through an S3 AP (to FSx for ONTAP) | $0.00108 / 1,000 | 2026-08-01 |
| S3 | GET and all other requests through an S3 AP (to FSx for ONTAP) | $0.000029 / 1,000 | 2026-08-01 |
| FSx for ONTAP | SSD storage, Single-AZ (first / second generation) | $0.15 / GB-Mo | 2026-07-01 |
| FSx for ONTAP | SSD storage, Multi-AZ (first / second generation) | $0.3 / GB-Mo | 2026-07-01 |
| FSx for ONTAP | Throughput capacity, Single-AZ first generation | $0.906 / MBps-Mo | 2026-07-01 |
| FSx for ONTAP | Throughput capacity, Single-AZ second generation | $2.013 / MBps-Mo | 2026-07-01 |
| FSx for ONTAP | Throughput capacity, Multi-AZ first generation | $1.511 / MBps-Mo | 2026-07-01 |
| FSx for ONTAP | Throughput capacity, Multi-AZ second generation | $3.148 / MBps-Mo | 2026-07-01 |
| FSx for ONTAP | Additional SSD IOPS, Single-AZ | $0.0204 / IOPS-Mo | 2026-07-01 |
| FSx for ONTAP | Additional SSD IOPS, Multi-AZ | $0.0408 / IOPS-Mo | 2026-07-01 |
| FSx for ONTAP | Capacity pool storage, Single-AZ | $0.0238 / GB-Mo | 2026-07-01 |
| FSx for ONTAP | Capacity pool storage, Multi-AZ | $0.0476 / GB-Mo | 2026-07-01 |
| FSx for ONTAP | Capacity pool read requests | $0.00037 / 1,000 | 2026-07-01 |
| FSx for ONTAP | Capacity pool write requests | $0.0047 / 1,000 | 2026-07-01 |
| FSx for ONTAP | Backup storage | $0.05 / GB-Mo | 2026-07-01 |
| S3 Files | S3 Files high-performance storage (active data only) | $0.36 / GB-Mo | 2026-08-01 |
| S3 Files | S3 Files data read | $0.04 / GB | 2026-08-01 |
| S3 Files | S3 Files data write | $0.07 / GB | 2026-08-01 |
| Data transfer | Data transfer out to the internet (first 10 TB) | $0.114 / GB | 2026-06-01 |
| Data transfer | Data transfer over Direct Connect (Tokyo; port charges separate) | $0.041 / GB | 2026-07-01 |
| DataSync | DataSync transfer (Basic mode) | $0.0125 / GB | 2025-09-01 |
| DataSync | DataSync transfer (Enhanced mode) | $0.015 / GB | 2025-09-01 |
| DataSync | DataSync task execution (Enhanced mode) | $0.55 / task execution | 2025-09-01 |

S3 Standard storage is priced in volume bands (first 50 TiB $0.025, next 450 TB $0.024, beyond 500 TB $0.023 per GB-Mo). The estimates below follow those bands.

### Requests are not priced the same way on both sides

The same API operation carries a different unit price depending on whether it lands on an S3 bucket or on an FSx for ONTAP volume.

| Operation | To an S3 bucket | Through an S3 AP (to FSx for ONTAP) | Ratio, bucket to S3 AP |
|---|---|---|---|
| PUT / COPY / POST / LIST | $0.0047 / 1,000 | $0.00108 / 1,000 | 4.35x |
| GET and all other requests | $0.00037 / 1,000 | $0.000029 / 1,000 | 12.76x |

Moving to an infrequent-access tier widens the gap rather than closing it. A PUT to S3 Standard-IA is $0.01 / 1,000, which is 9.3x the S3 AP price. Dropping a tier to cut the storage rate gives the saving back on the request side of a write-heavy workload.

### The floor

An S3 bucket has no floor: store nothing and nothing is billed. The smallest FSx for ONTAP file system is 1 TiB of SSD and one throughput capacity step, and that much is billed every month whatever the usage.

| Deployment | API value | Minimum SSD | Minimum throughput | SSD portion | Throughput portion | Monthly floor |
|---|---|---|---|---|---|---|
| Single-AZ, first generation | `SINGLE_AZ_1` | 1,024 GiB | 128 MBps | $153.60 | $115.97 | **$269.57** |
| Multi-AZ, first generation | `MULTI_AZ_1` | 1,024 GiB | 128 MBps | $307.20 | $193.41 | **$500.61** |
| Single-AZ, second generation | `SINGLE_AZ_2` | 1,024 GiB | 384 MBps | $153.60 | $772.99 | **$926.59** |
| Multi-AZ, second generation | `MULTI_AZ_2` | 1,024 GiB | 384 MBps | $307.20 | $1,208.83 | **$1,516.03** |

The second generation starts at 384 MBps, three steps above the first generation's 128 MBps. The reason to choose it is not the price per MBps but the ceilings: 512 TiB of SSD, 200,000 IOPS, and up to 12 HA pairs on Single-AZ ([generation comparison](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/high-availability-AZ.html)). Choosing it for a workload that has no use for those ceilings means paying for headroom that stays idle.

### Why object size decides this

Requests are billed by count, not by volume. Writing the same 1 GiB in smaller objects takes more requests, and past a point the request charge overtakes the storage charge.

| Average object size | PUTs per GiB | PUT to a bucket, per GiB | PUT through an S3 AP, per GiB | Bucket PUT as a multiple of one month of S3 Standard storage |
|---|---|---|---|---|
| 8 KiB | 131,072 | $0.616 | $0.1416 | 24.6x |
| 32 KiB | 32,768 | $0.154 | $0.0354 | 6.2x |
| 64 KiB | 16,384 | $0.077 | $0.0177 | 3.1x |
| 128 KiB | 8,192 | $0.0385 | $0.00884736 | 1.5x |
| 256 KiB | 4,096 | $0.0193 | $0.00442368 | 0.8x |
| 1,024 KiB | 1,024 | $0.0048128 | $0.00110592 | 0.2x |
| 8,192 KiB | 128 | $0.0006016 | $0.00013824 | 0.0x |

Below an average object size of roughly 197 KiB, the PUT charge to an S3 bucket exceeds one month of S3 Standard storage for the same bytes. For a collection workload writing small objects often, the request price is the dominant term, not the storage price.

### Estimates by use case

Every figure below is an **estimate**, not a measurement. The unit prices are the table above; the usage figures are assumptions stated with each table.
Five values are the ones to replace with your own: monthly object count, average object size, retention period, read count, and storage efficiency.

#### Vehicle / IoT telemetry — small objects, written often

Industries this fits: Automotive, manufacturing, IoT

| Assumption | Value |
|---|---|
| Objects per month | 300,000,000 |
| Average object size | 64 KiB |
| Written per month | 18,311 GiB |
| Retention period (months) | 1 |
| Steady-state stored volume (logical) | 18,311 GiB |
| Reads per object | 2 |
| Assumed storage efficiency (SSD tier) | 50% — Mostly text and JSON, but with little duplicate content. AWS's published 50% for general-purpose file sharing with compression only is applied |
| Assumed storage efficiency (capacity pool tier) | 25% — background efficiency does not run on tiered data, so this is assumed to be 50% of the SSD-tier figure |
| Deployment | Single-AZ, first generation (`SINGLE_AZ_1`) |
| Average throughput required | 21.7 MB/s |
| Fraction tiered to the capacity pool | 0% |
| Throughput headroom | the smallest step that covers 5x the average requirement |
| SSD provisioning headroom | 20% above the post-efficiency figure |
| Retention in the S3 landing area (months) | 0.25 — assumed to be expired by a lifecycle rule once the sync has run |
| Do the consumers require a file protocol? | No |

- 300 million objects a month (10 million a day) arriving at 64 KiB each
- S3 alone is shown for reference, on the assumption that the consumers can speak the S3 API. If NFS or SMB is required, it is not an option

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $457.76 |
| PUT requests | $1,410.00 |
| GET requests | $222.00 |
| **Total (monthly)** | **$2,089.76** |
| Per logical GiB | $0.1141 |

**S3 bucket + DataSync + FSx for ONTAP**

| Line item | Monthly |
|---|---|
| SSD storage (10,987 GiB) | $1,648.05 |
| Throughput capacity (128 MBps) | $115.97 |
| Storage (S3 Standard, landing area 4,578 GiB) | $114.44 |
| PUT requests (to an S3 bucket) | $1,410.00 |
| GET / LIST requests (read by the sync task) | $112.41 |
| DataSync transfer | $228.88 |
| **Total (monthly)** | **$3,629.75** |
| Per logical GiB | $0.1982 |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,987 GiB) | $1,648.05 |
| Throughput capacity (128 MBps) | $115.97 |
| PUT requests (through an S3 AP) | $324.00 |
| **Total (monthly)** | **$2,088.02** |
| Per logical GiB | $0.114 |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $457.76 |
| PUT requests (to an S3 bucket) | $1,410.00 |
| S3 Files high-performance storage (100% active) | $6,591.80 |
| GET requests (the first read is streamed from the bucket) | $111.00 |
| S3 Files write (import onto high-performance storage) | $1,361.85 |
| S3 Files read (reads after import, plus metadata) | $823.97 |
| **Total (monthly)** | **$10,756.38** |
| Per logical GiB | $0.5874 |

This architecture is $1,541.73 (42%) a month cheaper than the one with a sync job in the middle. The largest term in the difference is "PUT requests (to an S3 bucket)", which accounts for 91% of it.

#### HiL test benches — distributing drive logs to the equipment

Industries this fits: Automotive (AV / ADAS)

| Assumption | Value |
|---|---|
| Objects per month | 20,000,000 |
| Average object size | 1,024 KiB |
| Written per month | 19,531 GiB |
| Retention period (months) | 2 |
| Steady-state stored volume (logical) | 39,062 GiB |
| Reads per object | 1.5 |
| Assumed storage efficiency (SSD tier) | 40% — Mostly sensor-derived binary. AWS's closest published figure, 40% for seismic data, is applied |
| Assumed storage efficiency (capacity pool tier) | 20% — background efficiency does not run on tiered data, so this is assumed to be 50% of the SSD-tier figure |
| Deployment | Single-AZ, first generation (`SINGLE_AZ_1`) |
| Average throughput required | 19.3 MB/s |
| Fraction tiered to the capacity pool | 30% |
| Throughput headroom | the smallest step that covers 5x the average requirement |
| SSD provisioning headroom | 20% above the post-efficiency figure |
| Retention in the S3 landing area (months) | 0.25 — assumed to be expired by a lifecycle rule once the sync has run |
| Do the consumers require a file protocol? | Yes |

- The test benches speak nothing but an NFS or SMB mount, so S3 alone does not meet the requirement
- 30% is assumed to be re-read rarely enough to tier to the capacity pool

**S3 alone (consumers also speak the S3 API)**: not costed, because it does not meet the requirement (the consumers require a file protocol).

**S3 bucket + DataSync + FSx for ONTAP**

| Line item | Monthly |
|---|---|
| SSD storage (19,688 GiB) | $2,953.20 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (9,375 GiB) | $223.13 |
| Capacity pool read requests | $3.33 |
| Storage (S3 Standard, landing area 4,883 GiB) | $122.07 |
| PUT requests (to an S3 bucket) | $94.00 |
| GET / LIST requests (read by the sync task) | $7.49 |
| DataSync transfer | $244.14 |
| **Total (monthly)** | **$3,763.33** |
| Per logical GiB | $0.0963 |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (19,688 GiB) | $2,953.20 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (9,375 GiB) | $223.13 |
| Capacity pool read requests | $3.33 |
| PUT requests (through an S3 AP) | $21.60 |
| **Total (monthly)** | **$3,317.22** |
| Per logical GiB | $0.0849 |

**S3 bucket + S3 Files**: not costed, because it does not meet the requirement (The test benches are physical equipment outside AWS whose configuration cannot be changed, so the mount helper cannot be installed).

This architecture is $446.10 (12%) a month cheaper than the one with a sync job in the middle. The largest term in the difference is "DataSync transfer", which accounts for 55% of it.

#### EDA / CAE — bursty reads, heavy metadata traffic

Industries this fits: Semiconductors, manufacturing

| Assumption | Value |
|---|---|
| Objects per month | 60,000,000 |
| Average object size | 256 KiB |
| Written per month | 14,648 GiB |
| Retention period (months) | 3 |
| Steady-state stored volume (logical) | 43,945 GiB |
| Reads per object | 4 |
| Assumed storage efficiency (SSD tier) | 75% — AWS's published 75% for engineering data (compression plus deduplication) is applied |
| Assumed storage efficiency (capacity pool tier) | 38% — background efficiency does not run on tiered data, so this is assumed to be 50% of the SSD-tier figure |
| Deployment | Single-AZ, second generation (`SINGLE_AZ_2`) |
| Average throughput required | 28.9 MB/s |
| Fraction tiered to the capacity pool | 40% |
| Throughput headroom | the smallest step that covers 5x the average requirement |
| SSD provisioning headroom | 20% above the post-efficiency figure |
| Retention in the S3 landing area (months) | 0.25 — assumed to be expired by a lifecycle rule once the sync has run |
| Do the consumers require a file protocol? | Yes |

- The toolchain requires POSIX semantics, so S3 alone does not meet the requirement
- The second generation is chosen for its ceilings (512 TiB of SSD, 200,000 IOPS), not for its unit price

**S3 alone (consumers also speak the S3 API)**: not costed, because it does not meet the requirement (the consumers require a file protocol).

**S3 bucket + DataSync + FSx for ONTAP**

| Line item | Monthly |
|---|---|
| SSD storage (7,911 GiB) | $1,186.65 |
| Throughput capacity (384 MBps) | $772.99 |
| Capacity pool storage (10,986 GiB) | $261.47 |
| Capacity pool read requests | $35.52 |
| Storage (S3 Standard, landing area 3,662 GiB) | $91.55 |
| PUT requests (to an S3 bucket) | $282.00 |
| GET / LIST requests (read by the sync task) | $22.48 |
| DataSync transfer | $183.11 |
| **Total (monthly)** | **$2,835.78** |
| Per logical GiB | $0.0645 |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (7,911 GiB) | $1,186.65 |
| Throughput capacity (384 MBps) | $772.99 |
| Capacity pool storage (10,986 GiB) | $261.47 |
| Capacity pool read requests | $35.52 |
| PUT requests (through an S3 AP) | $64.80 |
| **Total (monthly)** | **$2,321.44** |
| Per logical GiB | $0.0528 |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $1,098.63 |
| PUT requests (to an S3 bucket) | $282.00 |
| GET requests (streamed straight from the bucket) | $88.80 |
| S3 Files write (metadata import) | $16.02 |
| S3 Files read (metadata) | $36.62 |
| **Total (monthly)** | **$1,522.08** |
| Per logical GiB | $0.0346 |

This architecture is $514.34 (18%) a month cheaper than the one with a sync job in the middle. The largest term in the difference is "PUT requests (to an S3 bucket)", which accounts for 55% of it.

#### Media / rendering — large objects, few requests

Industries this fits: Media, entertainment

| Assumption | Value |
|---|---|
| Objects per month | 50,000 |
| Average object size | 512,000 KiB |
| Written per month | 24,414 GiB |
| Retention period (months) | 3 |
| Steady-state stored volume (logical) | 73,242 GiB |
| Reads per object | 3 |
| Assumed storage efficiency (SSD tier) | 0% — Already-compressed material. Neither compression nor deduplication is assumed to save anything |
| Assumed storage efficiency (capacity pool tier) | 0% — background efficiency does not run on tiered data, so this is assumed to be 50% of the SSD-tier figure |
| Deployment | Single-AZ, first generation (`SINGLE_AZ_1`) |
| Average throughput required | 38.6 MB/s |
| Fraction tiered to the capacity pool | 80% |
| Throughput headroom | the smallest step that covers 5x the average requirement |
| SSD provisioning headroom | 20% above the post-efficiency figure |
| Retention in the S3 landing area (months) | 0.25 — assumed to be expired by a lifecycle rule once the sync has run |
| Do the consumers require a file protocol? | Yes |

- The render nodes mount over NFS, so S3 alone does not meet the requirement
- The request price difference barely matters here. Throughput and storage are what move the total

**S3 alone (consumers also speak the S3 API)**: not costed, because it does not meet the requirement (the consumers require a file protocol).

**S3 bucket + DataSync + FSx for ONTAP**

| Line item | Monthly |
|---|---|
| SSD storage (17,579 GiB) | $2,636.85 |
| Throughput capacity (256 MBps) | $231.94 |
| Capacity pool storage (58,594 GiB) | $1,394.53 |
| Capacity pool read requests | $0.04 |
| Storage (S3 Standard, landing area 6,104 GiB) | $152.59 |
| PUT requests (to an S3 bucket) | $0.23 |
| GET / LIST requests (read by the sync task) | $0.02 |
| DataSync transfer | $305.18 |
| **Total (monthly)** | **$4,721.38** |
| Per logical GiB | $0.0645 |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (17,579 GiB) | $2,636.85 |
| Throughput capacity (256 MBps) | $231.94 |
| Capacity pool storage (58,594 GiB) | $1,394.53 |
| Capacity pool read requests | $0.04 |
| PUT requests (through an S3 AP) | $0.05 |
| **Total (monthly)** | **$4,263.42** |
| Per logical GiB | $0.0582 |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $1,809.01 |
| PUT requests (to an S3 bucket) | $0.23 |
| GET requests (streamed straight from the bucket) | $0.06 |
| S3 Files write (metadata import) | $0.01 |
| S3 Files read (metadata) | $0.02 |
| **Total (monthly)** | **$1,809.34** |
| Per logical GiB | $0.0247 |

This architecture is $457.96 (10%) a month cheaper than the one with a sync job in the middle. The largest term in the difference is "DataSync transfer", which accounts for 67% of it.

#### Genomics — sequencer output to an HPC cluster

Industries this fits: Life sciences, research

| Assumption | Value |
|---|---|
| Objects per month | 2,000,000 |
| Average object size | 8,192 KiB |
| Written per month | 15,625 GiB |
| Retention period (months) | 6 |
| Steady-state stored volume (logical) | 93,750 GiB |
| Reads per object | 2 |
| Assumed storage efficiency (SSD tier) | 40% — FASTQ and BAM are partly compressed already. AWS's closest published figure, 40% for seismic data, is applied |
| Assumed storage efficiency (capacity pool tier) | 20% — background efficiency does not run on tiered data, so this is assumed to be 50% of the SSD-tier figure |
| Deployment | Single-AZ, first generation (`SINGLE_AZ_1`) |
| Average throughput required | 18.5 MB/s |
| Fraction tiered to the capacity pool | 70% |
| Throughput headroom | the smallest step that covers 5x the average requirement |
| SSD provisioning headroom | 20% above the post-efficiency figure |
| Retention in the S3 landing area (months) | 0.25 — assumed to be expired by a lifecycle rule once the sync has run |
| Do the consumers require a file protocol? | Yes |

- The HPC cluster mounts over NFS, so S3 alone does not meet the requirement
- Long retention dominates, which makes tiering to the capacity pool the largest lever

**S3 alone (consumers also speak the S3 API)**: not costed, because it does not meet the requirement (the consumers require a file protocol).

**S3 bucket + DataSync + FSx for ONTAP**

| Line item | Monthly |
|---|---|
| SSD storage (20,250 GiB) | $3,037.50 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (52,500 GiB) | $1,249.50 |
| Capacity pool read requests | $1.04 |
| Storage (S3 Standard, landing area 3,906 GiB) | $97.66 |
| PUT requests (to an S3 bucket) | $9.40 |
| GET / LIST requests (read by the sync task) | $0.75 |
| DataSync transfer | $195.31 |
| **Total (monthly)** | **$4,707.12** |
| Per logical GiB | $0.0502 |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (20,250 GiB) | $3,037.50 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (52,500 GiB) | $1,249.50 |
| Capacity pool read requests | $1.04 |
| PUT requests (through an S3 AP) | $2.16 |
| **Total (monthly)** | **$4,406.16** |
| Per logical GiB | $0.047 |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $2,301.20 |
| PUT requests (to an S3 bucket) | $9.40 |
| GET requests (streamed straight from the bucket) | $1.48 |
| S3 Files write (metadata import) | $0.53 |
| S3 Files read (metadata) | $0.61 |
| **Total (monthly)** | **$2,313.22** |
| Per logical GiB | $0.0247 |

This architecture is $300.96 (6%) a month cheaper than the one with a sync job in the middle. The largest term in the difference is "DataSync transfer", which accounts for 65% of it.

### A common baseline — 20 TiB under the same terms

The use-case estimates above each start from different assumptions. Each leans toward one real workload, which is what makes them concrete and also what makes them a poor place to see the difference between the methods on equal footing. This section does the opposite: it fixes **one footing, 20 TiB of logical data**, and varies only the object size (64 KiB, 1 MiB, 4 MiB, 16 MiB) and 8 read/write patterns (P1 to P8). Each pattern is set by three numbers (working-set ratio, reads per working-set object, churn rate), and the monthly read and write volumes are derived from them. The same logical workload is presented to both methods.

The stored volume (logical) is fixed at 20 TiB in every cell. Writes replace existing objects; nothing accumulates over the month. **The monthly write volume is not equated with the average retained volume.** Against a steady-state 20 TiB resident set, writing 1 TiB a month replaces part of it; it does not add to it.

Each cell derives four quantities separately: the **stored object count** (stored bytes / size), the **objects written per month** (write volume / size, matching the S3 PUT and NFS write operations), the **reads per month** (read volume / size, matching the S3 GET and NFS read operations), and the **capacity-pool billed request count**. That last one is a count of FabricPool 4 MiB-unit read operations, and the billed number per GET is left **UNCONFIRMED**. The CloudWatch operation count was measured in one environment (34.67 to 36.73 per object for 4 MiB objects; [measurement record](../../../ja/verification/fsx-ontap-cpool-read-operations-measured.md) (Japanese)). Its relation to billed requests was checked in one environment: net of the baseline, the billed increase matched CloudWatch for writes and was about 3% higher for reads ([reconciliation](../../../ja/verification/fsx-ontap-cpool-read-operations-measured.md) (Japanese)). The bill also carries a baseline that the volume-level CloudWatch count does not show: about 5,650 requests per file system per day on first-generation Single-AZ (ap-northeast-1), which is about $0.06 per file system per month at the observed rate. The model does not include it. The billed count per GET is unconfirmed, and the model counts one request for each GET served from the capacity pool. These four are not treated as the same number.

#### Formulas and a worked example

Each cell's quantities come from these five formulas.

```text
read per month = stored volume x working-set ratio x reads per working-set object
read requests per month = read per month / object size
multiple of the stored volume, R = working-set ratio x reads per working-set object
written per month = stored volume x churn rate
objects written per month = written per month / object size
```

Example: P4 takes 10% (2,048 GiB) of the 20,480 GiB stored volume as its working set and reads each of those objects 10 times a month. Monthly read volume is 2,048 GiB x 10 = 20,480 GiB, which is 1x the stored volume (R = 1). At 4 MiB, that is 524,288 objects read 10 times, or 5,242,880 requests. The other 90% (18,432 GiB) is not read at all within the month. Writing only "each object is read N times a month" leaves open whether N applies to every object or only the working set, and the total differs by a factor of 10. This section names the working set as the subject of the count and also states the total as the multiple R of the stored volume.

The working-set ratio and the read count are axes that break the monthly read volume down. The amounts in these tables are set by the monthly read volume, the monthly write volume and the object size alone, and do not follow the working-set ratio. Patterns with the same monthly read and write volumes, (P2, P3, P4) and (P6, P7), cost the same at every size.

These three premises are held apart from the working-set ratio. (a) The FSx for ONTAP capacity pool is 30% of the stored volume in every pattern. (b) S3 Files high-performance storage (the row that appears for sizes of 128 KiB or smaller) books the whole stored volume as active. (c) In a cell with no writes, S3 Files (128 KiB or smaller) books no first-read stream and books every read as a high-performance-storage read. For P1, P3, P4, P5, the working-set ratio plus the churn rate is below 100%, so not all of the stored volume can be touched; replacing (a) and (b) with premises that follow the touched volume would lower the subtotals. For P2, P6, P7, P8, the sum is 100% or more and the whole volume may be touched; if it is, replacing (a) would raise the FSx for ONTAP subtotal. Replacing (c) so that the first read of each working-set object is counted raises two items, the GET requests to the bucket and the import write onto high-performance storage ($0.07/GB, 32 KiB minimum), and lowers one, the reads from high-performance storage. The model does not count the import write: by default, on the first access to a directory, the data of every file of 128 KiB or smaller is imported together, so the write does not correspond to the number of objects read. The net direction is not determined by this model. Looking only at the added GET requests and the removed reads, and leaving out the import write, the change is largest among the 4 cells where (c) applies in P2 at 64 KiB, from $8,755.20 to $8,060.15, a decrease of $695.05 (7.9%); that figure does not include the import write. Every direction and amount shown is a sensitivity on the model, not a measurement.

#### The patterns

| Pattern | Name | Working-set ratio | Reads per working-set object | Read per month (R) | Written per month (churn rate) | Read : write (byte ratio) | Where it comes from |
|---|---|---|---|---|---|---|---|
| P1 | Cold archive | 5% | 1 | 1,024 GiB (R = 0.05x) | 0 GiB (no writes) | 100.0 : 0.0 | **Placeholder.** Not a sourced value; placed to make the arithmetic work. Working set 5%, reads per object 1, no writes |
| P2 | Read everything once | 100% | 1 | 20,480 GiB (R = 1x) | 0 GiB (no writes) | 100.0 : 0.0 | A read-only shape with no writes. Sequential reads of large files with no writes resemble MLPerf Storage's Unet3D ([MLPerf Storage](https://mlcommons.org/benchmarks/storage/)). YCSB C is read-only but Zipf-skewed, so it is not one pass over every object ([YCSB](https://github.com/brianfrankcooper/YCSB/wiki/Core-Workloads)) |
| P3 | Re-read a hot 20% | 20% | 5 | 20,480 GiB (R = 1x) | 0 GiB (no writes) | 100.0 : 0.0 | The 20% working set follows two blogs that describe a 20% hot / 80% cold split ([EFS blog](https://aws.amazon.com/blogs/storage/scalable-cloud-native-file-storage-at-pennies-per-gb-month-with-amazon-efs/), [FSx for ONTAP sizing blog](https://aws.amazon.com/blogs/storage/how-to-size-an-amazon-fsx-for-netapp-ontap-file-system/)); neither gives its method or dataset. What the blogs give is the hot share of the data by capacity; they do not say what share is read within a month. **The read count of 5 has no source**; it was chosen to make R equal 1 |
| P4 | Re-read a small working set heavily | 10% | 10 | 20,480 GiB (R = 1x) | 0 GiB (no writes) | 100.0 : 0.0 | The 10% working set (2,048 GiB) is the same size as the working set in the repeated-read section of this document. 10 reads a month is one row of that section's read-count sensitivity table; its main table uses 30 reads, and its capacity-pool share is 70% (this section fixes 30%). All of these are repository assumptions, not measurements |
| P5 | Read-mostly with light ingest | 10% | 10 | 20,480 GiB (R = 1x) | 1,024 GiB (churn rate 5%) | 95.2 : 4.8 | Reads as in P4 (repository assumptions), with writes at 5% of the stored volume (1 TiB). The byte ratio 95.2 : 4.8 is close in form to YCSB B's 95 reads : 5 updates, which is an operation-count ratio and not the same quantity ([YCSB](https://github.com/brianfrankcooper/YCSB/wiki/Core-Workloads)). The 5% churn rate is a chosen value |
| P6 | Mixed read and write | 50% | 4 | 40,960 GiB (R = 2x) | 20,480 GiB (churn rate 100%) | 66.7 : 33.3 | **Placeholder.** Not a sourced value; placed to make the arithmetic work. Working set 50%, reads per object 4, writes equal to the stored volume |
| P7 | High-volume small-object writes | 100% | 2 | 40,960 GiB (R = 2x) | 20,480 GiB (churn rate 100%) | 66.7 : 33.3 | Every object replaced once a month and read 2 times. The shape follows the automotive / IoT telemetry scenario (300,000,000 objects a month at 64 KiB, 2 reads, one month retention), a repository assumption. Three things differ: the stored volume is 20 TiB, not that scenario's 18,311 GiB; the capacity-pool share is this section's 30%, not 0%; and the SSD efficiency is this section's 40%, not 50%. At 64 KiB this is 335,544,320 objects written (that scenario writes 300,000,000) |
| P8 | Write-centred | 10% | 1 | 2,048 GiB (R = 0.1x) | 20,480 GiB (churn rate 100%) | 9.1 : 90.9 | **Placeholder.** Not a sourced value; placed to make the arithmetic work. Working set 10%, reads per object 1, writes equal to the stored volume |

P1, P6, P8 have no source; the values were placed to make the arithmetic work. Of the values in P4, P5, P7, those marked as repository assumptions in the table are assumptions of this repository, not measurements. P2 working-set ratio, P2 read count, P3 read count, P5 churn rate have neither a source nor a repository assumption behind them.

For both methods, each breakdown below is a **major-line-item subtotal**, not a monthly total. The capacity-pool billed request count per GET is unconfirmed (the billed increase and the CloudWatch operation count were [reconciled in one environment](../../../ja/verification/fsx-ontap-cpool-read-operations-measured.md) (Japanese); the baseline, about $0.06 per file system per month, is not counted), and S3 noncurrent versioning, backup and transfer are not counted. The S3 Files breakdown shows the 4 KiB-per-operation metadata charges as separate import-side and read-side lines, and counts both in the subtotal. Of the metadata lines (4 KiB per operation), the read side was observed in the billed quantity for reads of 4 MiB objects ([reconciliation of billed quantities](../../../ja/verification/s3files-billing-reconciled.md) (Japanese); 1 MiB I/O and 4 MiB I/O, m5.large, one environment). Reads of 1 MiB and 16 MiB objects were not observed. Whether the import side also applies to objects of 1 MiB or larger is unconfirmed. The [metering page](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-metering.html) says a direct read from the bucket carries a 4 KiB metadata read, while the [pricing page](https://aws.amazon.com/s3/pricing/) says the same read carries only the S3 GET charge. The two pages do not agree. The read side stays in the subtotal because the billed quantity included the metadata reads. The import side stays in the subtotal because there is no measurement. Without them, the subtotal of a cell of 1 MiB or larger falls by at most $12.00 (1.9% of that cell's subtotal). The amount can also rise. If each read carries k metadata operations, the read-side line is k times as large. For a 4 MiB read, about 6.0 operations of about 4.1 KiB each per object were observed (one environment, one observation). What the 6 operations consist of is unconfirmed. The default stays at 1 operation of 4 KiB and was not changed to the observed value. The first listing of a directory meters a 4 KiB write for each file in it. The one-off cost of listing 20 TiB ($89.60 for 64 KiB) is for the metadata alone; it does not include the import write ($0.07/GB) for the data of files of 128 KiB or smaller, because the default trigger (first access to a directory) imports their data as well. For sizes above 128 KiB ($5.60 for 1 MiB, $1.40 for 4 MiB, $0.35 for 16 MiB) the data is not imported but read directly, so the figure is the metadata alone. The model counts neither. Neither has been measured. The subtotal without them, cell by cell, is available as `subtotal_excluding_metadata_usd` in the output of `python3 tools/finops_model.py --baseline-json`.

The S3-alone breakdown appears only for the patterns with no writes (P1, P2, P3, P4). The write path differs by method (an S3 API PUT, an NFS write plus a sync, a PUT through S3 Access Points), and putting them in one table would mix the write assumptions. This is a choice of scope, not a claim that an S3-alone configuration with writes cannot work.

| Item | Value |
|---|---|
| Region | `ap-northeast-1` (Asia Pacific (Tokyo)) |
| Price snapshot | 2026-08-09 |
| Currency | USD, excluding tax |
| Stored volume (logical, common to every cell) | 20,480 GiB |
| Deployment | Single-AZ, first generation (`SINGLE_AZ_1`) |
| Assumed storage efficiency (SSD / pool tier) | 40% / 20% |
| Fraction tiered to the capacity pool | 30% |
| Seconds in a month | 2,592,000 s (30 x 24 x 3600) |
| GiB / GB-Mo conversion | Logical GiB is priced at the GB-Mo rate |

#### Pattern P1 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 5% = 1,024 GiB (1 TiB) / 16,777,216 objects. The other 95% (19,456 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 1,024 GiB (1 TiB) = 1,024 GiB x 1 reads / 16,777,216 requests / R = 0.05x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 0.4 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $1.86 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,783.11** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| S3 Files write (import onto high-performance storage) | $0.00 |
| S3 Files read (reads after import) | $40.96 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (16,777,216 operations x 4 KiB) | $2.56 |
| **major-line-item subtotal** | **$7,928.32** |

In a cell with no writes, S3 Files (128 KiB or smaller) books no first-read stream; every read is booked as a high-performance-storage read

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $6.21 |
| **major-line-item subtotal** | **$518.21** |

#### Pattern P1 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 5% = 1,024 GiB (1 TiB) / 1,048,576 objects. The other 95% (19,456 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 1,024 GiB (1 TiB) = 1,024 GiB x 1 reads / 1,048,576 requests / R = 0.05x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 0.4 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.12 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.37** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $0.39 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (1,048,576 operations x 4 KiB) | $0.16 |
| **major-line-item subtotal** | **$512.55** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $0.39 |
| **major-line-item subtotal** | **$512.39** |

#### Pattern P1 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 5% = 1,024 GiB (1 TiB) / 262,144 objects. The other 95% (19,456 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 1,024 GiB (1 TiB) = 1,024 GiB x 1 reads / 262,144 requests / R = 0.05x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 0.4 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.03 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.28** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $0.10 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (262,144 operations x 4 KiB) | $0.04 |
| **major-line-item subtotal** | **$512.14** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $0.10 |
| **major-line-item subtotal** | **$512.10** |

#### Pattern P1 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 5% = 1,024 GiB (1 TiB) / 65,536 objects. The other 95% (19,456 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 1,024 GiB (1 TiB) = 1,024 GiB x 1 reads / 65,536 requests / R = 0.05x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 0.4 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.01 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.26** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $0.02 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (65,536 operations x 4 KiB) | $0.01 |
| **major-line-item subtotal** | **$512.03** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $0.02 |
| **major-line-item subtotal** | **$512.02** |

#### Pattern P2 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 335,544,320 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 20,480 GiB x 1 reads / 335,544,320 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $37.25 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,818.50** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| S3 Files write (import onto high-performance storage) | $0.00 |
| S3 Files read (reads after import) | $819.20 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (335,544,320 operations x 4 KiB) | $51.20 |
| **major-line-item subtotal** | **$8,755.20** |

In a cell with no writes, S3 Files (128 KiB or smaller) books no first-read stream; every read is booked as a high-performance-storage read

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $124.15 |
| **major-line-item subtotal** | **$636.15** |

#### Pattern P2 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 20,971,520 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 20,480 GiB x 1 reads / 20,971,520 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $2.33 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,783.58** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $7.76 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (20,971,520 operations x 4 KiB) | $3.20 |
| **major-line-item subtotal** | **$522.96** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $7.76 |
| **major-line-item subtotal** | **$519.76** |

#### Pattern P2 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 5,242,880 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 20,480 GiB x 1 reads / 5,242,880 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.58 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.83** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $1.94 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (5,242,880 operations x 4 KiB) | $0.80 |
| **major-line-item subtotal** | **$514.74** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $1.94 |
| **major-line-item subtotal** | **$513.94** |

#### Pattern P2 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 1,310,720 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 20,480 GiB x 1 reads / 1,310,720 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.15 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.40** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $0.48 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (1,310,720 operations x 4 KiB) | $0.20 |
| **major-line-item subtotal** | **$512.68** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $0.48 |
| **major-line-item subtotal** | **$512.48** |

#### Pattern P3 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 20% = 4,096 GiB (4 TiB) / 67,108,864 objects. The other 80% (16,384 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 5 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 4,096 GiB x 5 reads / 335,544,320 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $37.25 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,818.50** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| S3 Files write (import onto high-performance storage) | $0.00 |
| S3 Files read (reads after import) | $819.20 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (335,544,320 operations x 4 KiB) | $51.20 |
| **major-line-item subtotal** | **$8,755.20** |

In a cell with no writes, S3 Files (128 KiB or smaller) books no first-read stream; every read is booked as a high-performance-storage read

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $124.15 |
| **major-line-item subtotal** | **$636.15** |

#### Pattern P3 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 20% = 4,096 GiB (4 TiB) / 4,194,304 objects. The other 80% (16,384 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 5 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 4,096 GiB x 5 reads / 20,971,520 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $2.33 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,783.58** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $7.76 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (20,971,520 operations x 4 KiB) | $3.20 |
| **major-line-item subtotal** | **$522.96** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $7.76 |
| **major-line-item subtotal** | **$519.76** |

#### Pattern P3 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 20% = 4,096 GiB (4 TiB) / 1,048,576 objects. The other 80% (16,384 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 5 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 4,096 GiB x 5 reads / 5,242,880 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.58 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.83** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $1.94 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (5,242,880 operations x 4 KiB) | $0.80 |
| **major-line-item subtotal** | **$514.74** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $1.94 |
| **major-line-item subtotal** | **$513.94** |

#### Pattern P3 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 20% = 4,096 GiB (4 TiB) / 262,144 objects. The other 80% (16,384 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 5 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 4,096 GiB x 5 reads / 1,310,720 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.15 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.40** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $0.48 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (1,310,720 operations x 4 KiB) | $0.20 |
| **major-line-item subtotal** | **$512.68** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $0.48 |
| **major-line-item subtotal** | **$512.48** |

#### Pattern P4 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 33,554,432 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 335,544,320 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $37.25 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,818.50** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| S3 Files write (import onto high-performance storage) | $0.00 |
| S3 Files read (reads after import) | $819.20 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (335,544,320 operations x 4 KiB) | $51.20 |
| **major-line-item subtotal** | **$8,755.20** |

In a cell with no writes, S3 Files (128 KiB or smaller) books no first-read stream; every read is booked as a high-performance-storage read

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $124.15 |
| **major-line-item subtotal** | **$636.15** |

#### Pattern P4 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 2,097,152 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 20,971,520 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $2.33 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,783.58** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $7.76 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (20,971,520 operations x 4 KiB) | $3.20 |
| **major-line-item subtotal** | **$522.96** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $7.76 |
| **major-line-item subtotal** | **$519.76** |

#### Pattern P4 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 524,288 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 5,242,880 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.58 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.83** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $1.94 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (5,242,880 operations x 4 KiB) | $0.80 |
| **major-line-item subtotal** | **$514.74** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $1.94 |
| **major-line-item subtotal** | **$513.94** |

#### Pattern P4 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 131,072 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 1,310,720 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 0 GiB / 0 objects / churn rate 0% (no writes) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 100.0 : 0.0 |
| 8. Retention | No writes. The stored volume stays at 20,480 GiB. Where a pattern does write, the writes replace existing objects and the stored volume does not change |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.1 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.15 |
| PUT requests (through an S3 AP) | $0.00 |
| **major-line-item subtotal** | **$1,781.40** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.00 |
| GET requests (streamed straight from the bucket) | $0.48 |
| S3 Files metadata import (0 operations x 4 KiB) | $0.00 |
| S3 Files metadata read (1,310,720 operations x 4 KiB) | $0.20 |
| **major-line-item subtotal** | **$512.68** |

**S3 alone (consumers also speak the S3 API)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard) | $512.00 |
| PUT requests | $0.00 |
| GET requests | $0.48 |
| **major-line-item subtotal** | **$512.48** |

#### Pattern P5 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 33,554,432 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 335,544,320 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 1,024 GiB (1 TiB) / 16,777,216 objects / churn rate 5% (0.05x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 95.2 : 4.8 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.5 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $37.25 |
| PUT requests (through an S3 AP) | $18.12 |
| **major-line-item subtotal** | **$1,836.61** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $78.85 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| GET requests (the first read is streamed from the bucket) | $6.21 |
| S3 Files write (import onto high-performance storage) | $71.68 |
| S3 Files read (reads after import) | $778.24 |
| S3 Files metadata import (16,777,216 operations x 4 KiB) | $4.48 |
| S3 Files metadata read (335,544,320 operations x 4 KiB) | $51.20 |
| **major-line-item subtotal** | **$8,875.46** |

#### Pattern P5 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 2,097,152 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 20,971,520 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 1,024 GiB (1 TiB) / 1,048,576 objects / churn rate 5% (0.05x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 95.2 : 4.8 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.5 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $2.33 |
| PUT requests (through an S3 AP) | $1.13 |
| **major-line-item subtotal** | **$1,784.71** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $4.93 |
| GET requests (streamed straight from the bucket) | $7.76 |
| S3 Files metadata import (1,048,576 operations x 4 KiB) | $0.28 |
| S3 Files metadata read (20,971,520 operations x 4 KiB) | $3.20 |
| **major-line-item subtotal** | **$528.17** |

#### Pattern P5 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 524,288 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 5,242,880 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 1,024 GiB (1 TiB) / 262,144 objects / churn rate 5% (0.05x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 95.2 : 4.8 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.5 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.58 |
| PUT requests (through an S3 AP) | $0.28 |
| **major-line-item subtotal** | **$1,782.11** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $1.23 |
| GET requests (streamed straight from the bucket) | $1.94 |
| S3 Files metadata import (262,144 operations x 4 KiB) | $0.07 |
| S3 Files metadata read (5,242,880 operations x 4 KiB) | $0.80 |
| **major-line-item subtotal** | **$516.04** |

#### Pattern P5 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 131,072 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 10 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 20,480 GiB (20 TiB) = 2,048 GiB x 10 reads / 1,310,720 requests / R = 1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 1,024 GiB (1 TiB) / 65,536 objects / churn rate 5% (0.05x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 95.2 : 4.8 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.5 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.15 |
| PUT requests (through an S3 AP) | $0.07 |
| **major-line-item subtotal** | **$1,781.47** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $0.31 |
| GET requests (streamed straight from the bucket) | $0.48 |
| S3 Files metadata import (65,536 operations x 4 KiB) | $0.02 |
| S3 Files metadata read (1,310,720 operations x 4 KiB) | $0.20 |
| **major-line-item subtotal** | **$513.01** |

#### Pattern P6 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 50% = 10,240 GiB (10 TiB) / 167,772,160 objects. The other 50% (10,240 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 4 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 10,240 GiB x 4 reads / 671,088,640 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 335,544,320 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $74.49 |
| PUT requests (through an S3 AP) | $362.39 |
| **major-line-item subtotal** | **$2,218.13** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $1,577.06 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| GET requests (the first read is streamed from the bucket) | $124.15 |
| S3 Files write (import onto high-performance storage) | $1,433.60 |
| S3 Files read (reads after import) | $819.20 |
| S3 Files metadata import (335,544,320 operations x 4 KiB) | $89.60 |
| S3 Files metadata read (671,088,640 operations x 4 KiB) | $102.40 |
| **major-line-item subtotal** | **$12,030.81** |

#### Pattern P6 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 50% = 10,240 GiB (10 TiB) / 10,485,760 objects. The other 50% (10,240 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 4 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 10,240 GiB x 4 reads / 41,943,040 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 20,971,520 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $4.66 |
| PUT requests (through an S3 AP) | $22.65 |
| **major-line-item subtotal** | **$1,808.55** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $98.57 |
| GET requests (streamed straight from the bucket) | $15.52 |
| S3 Files metadata import (20,971,520 operations x 4 KiB) | $5.60 |
| S3 Files metadata read (41,943,040 operations x 4 KiB) | $6.40 |
| **major-line-item subtotal** | **$638.09** |

#### Pattern P6 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 50% = 10,240 GiB (10 TiB) / 2,621,440 objects. The other 50% (10,240 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 4 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 10,240 GiB x 4 reads / 10,485,760 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 5,242,880 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $1.16 |
| PUT requests (through an S3 AP) | $5.66 |
| **major-line-item subtotal** | **$1,788.08** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $24.64 |
| GET requests (streamed straight from the bucket) | $3.88 |
| S3 Files metadata import (5,242,880 operations x 4 KiB) | $1.40 |
| S3 Files metadata read (10,485,760 operations x 4 KiB) | $1.60 |
| **major-line-item subtotal** | **$543.52** |

#### Pattern P6 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 50% = 10,240 GiB (10 TiB) / 655,360 objects. The other 50% (10,240 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 4 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 10,240 GiB x 4 reads / 2,621,440 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 1,310,720 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.29 |
| PUT requests (through an S3 AP) | $1.42 |
| **major-line-item subtotal** | **$1,782.96** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $6.16 |
| GET requests (streamed straight from the bucket) | $0.97 |
| S3 Files metadata import (1,310,720 operations x 4 KiB) | $0.35 |
| S3 Files metadata read (2,621,440 operations x 4 KiB) | $0.40 |
| **major-line-item subtotal** | **$519.88** |

#### Pattern P7 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 335,544,320 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 2 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 20,480 GiB x 2 reads / 671,088,640 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 335,544,320 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $74.49 |
| PUT requests (through an S3 AP) | $362.39 |
| **major-line-item subtotal** | **$2,218.13** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $1,577.06 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| GET requests (the first read is streamed from the bucket) | $124.15 |
| S3 Files write (import onto high-performance storage) | $1,433.60 |
| S3 Files read (reads after import) | $819.20 |
| S3 Files metadata import (335,544,320 operations x 4 KiB) | $89.60 |
| S3 Files metadata read (671,088,640 operations x 4 KiB) | $102.40 |
| **major-line-item subtotal** | **$12,030.81** |

#### Pattern P7 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 20,971,520 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 2 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 20,480 GiB x 2 reads / 41,943,040 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 20,971,520 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $4.66 |
| PUT requests (through an S3 AP) | $22.65 |
| **major-line-item subtotal** | **$1,808.55** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $98.57 |
| GET requests (streamed straight from the bucket) | $15.52 |
| S3 Files metadata import (20,971,520 operations x 4 KiB) | $5.60 |
| S3 Files metadata read (41,943,040 operations x 4 KiB) | $6.40 |
| **major-line-item subtotal** | **$638.09** |

#### Pattern P7 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 5,242,880 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 2 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 20,480 GiB x 2 reads / 10,485,760 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 5,242,880 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $1.16 |
| PUT requests (through an S3 AP) | $5.66 |
| **major-line-item subtotal** | **$1,788.08** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $24.64 |
| GET requests (streamed straight from the bucket) | $3.88 |
| S3 Files metadata import (5,242,880 operations x 4 KiB) | $1.40 |
| S3 Files metadata read (10,485,760 operations x 4 KiB) | $1.60 |
| **major-line-item subtotal** | **$543.52** |

#### Pattern P7 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 100% = the whole stored volume (20,480 GiB) / 1,310,720 objects. Every object is read within the month |
| 4. Reads per working-set object | Each working-set object is read 2 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 40,960 GiB (40 TiB) = 20,480 GiB x 2 reads / 2,621,440 requests / R = 2x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 1,310,720 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 66.7 : 33.3 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 24.3 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.29 |
| PUT requests (through an S3 AP) | $1.42 |
| **major-line-item subtotal** | **$1,782.96** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $6.16 |
| GET requests (streamed straight from the bucket) | $0.97 |
| S3 Files metadata import (1,310,720 operations x 4 KiB) | $0.35 |
| S3 Files metadata read (2,621,440 operations x 4 KiB) | $0.40 |
| **major-line-item subtotal** | **$519.88** |

#### Pattern P8 — 64 KiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 335,544,320 objects |
| 2. Object size | 64 KiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 33,554,432 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 2,048 GiB (2 TiB) = 2,048 GiB x 1 reads / 33,554,432 requests / R = 0.1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 335,544,320 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 9.1 : 90.9 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.9 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $3.72 |
| PUT requests (through an S3 AP) | $362.39 |
| **major-line-item subtotal** | **$2,147.36** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $1,577.06 |
| S3 Files high-performance storage (100% active) | $7,372.80 |
| GET requests (the first read is streamed from the bucket) | $12.42 |
| S3 Files write (import onto high-performance storage) | $1,433.60 |
| S3 Files read (reads after import) | $0.00 |
| S3 Files metadata import (335,544,320 operations x 4 KiB) | $89.60 |
| S3 Files metadata read (33,554,432 operations x 4 KiB) | $5.12 |
| **major-line-item subtotal** | **$11,002.59** |

#### Pattern P8 — 1 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 20,971,520 objects |
| 2. Object size | 1 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 2,097,152 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 2,048 GiB (2 TiB) = 2,048 GiB x 1 reads / 2,097,152 requests / R = 0.1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 20,971,520 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 9.1 : 90.9 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.9 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.23 |
| PUT requests (through an S3 AP) | $22.65 |
| **major-line-item subtotal** | **$1,804.13** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $98.57 |
| GET requests (streamed straight from the bucket) | $0.78 |
| S3 Files metadata import (20,971,520 operations x 4 KiB) | $5.60 |
| S3 Files metadata read (2,097,152 operations x 4 KiB) | $0.32 |
| **major-line-item subtotal** | **$617.26** |

#### Pattern P8 — 4 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 5,242,880 objects |
| 2. Object size | 4 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 524,288 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 2,048 GiB (2 TiB) = 2,048 GiB x 1 reads / 524,288 requests / R = 0.1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 5,242,880 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 9.1 : 90.9 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.9 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.06 |
| PUT requests (through an S3 AP) | $5.66 |
| **major-line-item subtotal** | **$1,786.97** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $24.64 |
| GET requests (streamed straight from the bucket) | $0.19 |
| S3 Files metadata import (5,242,880 operations x 4 KiB) | $1.40 |
| S3 Files metadata read (524,288 operations x 4 KiB) | $0.08 |
| **major-line-item subtotal** | **$538.32** |

#### Pattern P8 — 16 MiB objects

| Derived quantity | Value |
|---|---|
| 1. Stored volume (logical) and stored object count | 20,480 GiB (20 TiB) / 1,310,720 objects |
| 2. Object size | 16 MiB |
| 3. Working set (the part read within the month) | 10% = 2,048 GiB (2 TiB) / 131,072 objects. The other 90% (18,432 GiB) is not read within the month |
| 4. Reads per working-set object | Each working-set object is read 1 times a month |
| 5. Read per month (bytes / requests / multiple of stored volume, R) | 2,048 GiB (2 TiB) = 2,048 GiB x 1 reads / 131,072 requests / R = 0.1x |
| 6. Written per month (bytes / objects / ratio to stored volume = churn rate) | 20,480 GiB (20 TiB) / 1,310,720 objects / churn rate 100% (1x the stored volume) |
| 7. Read : write (byte ratio, not an operation-count ratio) | 9.1 : 90.9 |
| 8. Retention | Writes replace existing objects, so the stored volume stays at 20,480 GiB. Nothing accumulates over the month |
| Capacity-pool billed request count | unconfirmed (the billed count per GET is unconfirmed; the billed increase and the CloudWatch operation count were reconciled in one environment) |
| Average throughput required | 8.9 MB/s |

**FSx for ONTAP S3 AP (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (10,322 GiB) | $1,548.30 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (4,915 GiB) | $116.98 |
| Capacity pool read requests | $0.01 |
| PUT requests (through an S3 AP) | $1.42 |
| **major-line-item subtotal** | **$1,782.68** |

**S3 bucket + S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard; the authoritative copy stays in the bucket) | $512.00 |
| PUT requests (to an S3 bucket) | $6.16 |
| GET requests (streamed straight from the bucket) | $0.05 |
| S3 Files metadata import (1,310,720 operations x 4 KiB) | $0.35 |
| S3 Files metadata read (131,072 operations x 4 KiB) | $0.02 |
| **major-line-item subtotal** | **$518.58** |

### Baseline assumptions and sensitivity

This section shows how the subtotals computed under the baseline assumptions (20 TiB logical, 30% capacity pool, 40% SSD efficiency, and so on) move as the assumptions are placed differently. The subtotals in the tables are the model's computed values, not measurements, and every one is a **major-line-item subtotal**, not a monthly total.

The scope is the five figure patterns (P1, P4, P5, P6, P8) crossed with the two figure sizes (64 KiB, 4 MiB). The full 32-cell grid is in the common-baseline section. The lower side is not marked on the cell; patterns whose lower side differs from the baseline are listed in a separate column.

Under the baseline assumptions, across the five figure patterns the 64 KiB cells have the lower FSx for ONTAP subtotal and the 4 MiB cells have the lower S3 Files subtotal. What divides the direction is object size.

The 4 MiB cells do not change direction when one assumption is moved to any sourced point. Outside the sourced range, efficiency_ssd changes the lower side across 0.869-0.878, metadata_multiplier changes the lower side across 779-3.17e+04 (see the break-even table for the detail).

Moving three assumptions together toward a lower FSx for ONTAP subtotal (J1) changes the lower side in 5 pattern(s). Of the three, the pool-layer efficiency retention (1.0) has no source. Reverting one assumption of J1 to baseline, the change persists for none and disappears for pool_fraction, efficiency_ssd, pool_efficiency_retention.

The direction of the 64 KiB cells depends on the active fraction resident on S3 Files high-performance storage. At or below an active fraction of P1 0.167, P4 0.0591, P5 0.0453 the S3 Files subtotal is the lower one; the remaining patterns do not change within the search range. The baseline value is 100%, and this fraction is a **placeholder, unmeasured**.

An adjacent measurement observed, for working sets of 5% / 20%, that 5.47% / 21.89% of `StorageBytes` showed up on the high-performance-storage metric (one observation, 2026-10-17, ap-northeast-1, `ON_DIRECTORY_FIRST_ACCESS`. `StorageBytes` is the sum of data and metadata, the working-set ratio is the value the experiment set, and this is not a measurement of the active fraction itself).

efficiency_ssd, pool_efficiency_retention, pool_fraction, active_fraction, first_read_mode, first_read_stream_billing, metadata_multiplier are unmeasured or sourceless placeholders. The values in the tables place these as placeholders.

#### Notes against misreading

1. The range over which an assumption is moved is sometimes sourced and sometimes mechanical. The "range basis" column distinguishes them. A mechanical value (0%, 50%, 100%, 0.5x, 2x, and so on) only fixes where to probe; it expresses no probabilistic spread or likelihood.

2. The weight of sources differs between the two sides. The FSx for ONTAP side has documented figures for efficiency, the cold:hot ratio, the SSD-utilization recommendation, and deployment generation. The S3 Files active fraction has no numeric range in the documentation read here. That the FSx for ONTAP assumption rows are sourced while the S3 Files assumption rows lean on mechanical ranges follows from this difference.

3. Do not read the size of a subtotal's movement as a property of the product. The S3 Files subtotal of a 4 MiB cell is mostly S3 Standard storage; the small movement is a property of this cell's composition.

4. The "sourced range" is the interval from the lowest to the highest point whose range basis is "sourced". An assumption with only one such point is not an interval and is written as "one sourced value".

5. The FSx for ONTAP subtotal is capped at the maximum tier once the required throughput exceeds the configuration's maximum tier. That region is outside the model's range. The break-even computation truncates the search range at the applicable upper bound and does not include it. In the one-at-a-time, scenario, and two-assumption tables, a cell that falls outside the range is shown with a ※ and excluded from the direction judgement.

6. The one-at-a-time table holds the other assumptions at baseline. Results of moving several together are in the scenarios section. An assumption that does not change the direction on its own can change it when moved together with others.

7. The baseline value is not a recommended value. The baseline is a value placed so that all patterns can be laid out under the same conditions.

8. Under the baseline assumptions the active fraction is at its 100% ceiling, so there is no room to move it in the direction that raises the S3 Files subtotal; it is swept only downward. This is a property of how the baseline is placed, not a statement about the product.

#### List of assumptions

The "baseline-value tier" is where the baseline value comes from (documented / observed / estimation premise / placeholder / definition), a different classification from the "range basis" (sourced / observed / reused / mechanical) in the next table. The "sourced range" is the interval from the lowest to the highest point whose range basis is "sourced". "Reused" is the reuse of a value placed by another section of this repository, neither an external source nor a measurement.

| Assumption | Baseline value | baseline tier | Source / basis | reader decides? | Side the subtotal moves |
|---|---|---|---|---|---|
| `deployment` | SINGLE_AZ_1 | modelling assumption | Deployment option (availability and generation) | decide (availability requirement) | FSx for ONTAP |
| `efficiency_ssd` | 0.4 | placeholder | Storage efficiency on the SSD tier | can decide (property of the data) | FSx for ONTAP |
| `pool_efficiency_retention` | 0.5 | placeholder | Fraction of the SSD efficiency that survives on the capacity pool tier | measure per dataset (no general value) | FSx for ONTAP |
| `pool_fraction` | 0.3 | placeholder | Fraction tiered to the capacity pool | can decide | FSx for ONTAP |
| `ssd_headroom` | 0.2 | modelling assumption | SSD provisioning headroom | decide (operational policy) | FSx for ONTAP |
| `throughput_mbps` | auto | modelling assumption | Throughput capacity (a tier in MBps; auto lets the model choose) | decide (peak requirement) | FSx for ONTAP |
| `active_fraction` | auto | placeholder | S3 Files high-performance-storage active fraction (auto uses the current formula) | set by the access pattern | S3 Files |
| `s3files_threshold_kib` | 128 | documented | S3 Files import threshold (KiB) | decide (a setting) | S3 Files |
| `first_read_mode` | written | placeholder | Objects counted on first-read stream (written: objects written / none: 0 / working_set: the working set) | set by the temporal skew of reads | S3 Files |
| `first_read_stream_billing` | none | placeholder | File-read charge on the first-read stream (none: not charged / file_read: charged) | the actual billing is unconfirmed (estimate both ways) | — |
| `metadata_multiplier` | 1 | placeholder | Multiplier on the read-side metadata operation count | moves with the mount options | S3 Files |
| `read_scale` | 1 | definition | Multiplier on the monthly read volume (1.0 = as the pattern defines it) | decide (your own workload) | both sides |
| `stored_tib` | 20 | definition | Stored volume (TiB) | decide | both sides |
| `noncurrent_version_gib` | 0 | modelling assumption | Retained noncurrent-version capacity (GiB, S3 Files side); added as extra S3 Standard storage | decide (versioning retention policy) | — |
| `snapshot_gib` | 0 | modelling assumption | Retained snapshot capacity (GiB, FSx for ONTAP side); the tier and charge are unconfirmed, so it is an input only and not put into the formula (open/unconfirmed) | decide (snapshot retention policy) | — |
| Region | `ap-northeast-1` | definition | verification region | — | — |
| Unit-price date | 2026-08-09 | definition | Price List snapshot date | — | — |
| Definition of stored volume | 20 TiB logical | definition | the common ground shared by all cells | — | — |
| Pricing independent of the working-set ratio | does not depend on it | definition | the amount is set by read/write volume and size | — | — |

#### Subtotals when one assumption moves at a time

Subtotals with the other assumptions held at baseline and one assumption moved. Each cell is `FSx for ONTAP {subtotal} / S3 Files {subtotal}` (USD/month, major-line-item subtotal). No mark shows the lower side; the "patterns whose direction differs from the baseline" column lists the patterns whose lower side changed (— if none). A ※ marks a cell whose required throughput exceeds the maximum tier, outside the model's range.

Object size 64 KiB

| Assumption | Value | P1 | P4 | P5 | P6 | P8 | Patterns whose direction differs from the baseline | Range basis |
|---|---|---|---|---|---|---|---|---|
| baseline | baseline | FSx for ONTAP $1,783.11 / S3 Files $7,928.32 | FSx for ONTAP $1,818.50 / S3 Files $8,755.20 | FSx for ONTAP $1,836.61 / S3 Files $8,875.46 | FSx for ONTAP $2,218.13 / S3 Files $12,030.81 | FSx for ONTAP $2,147.36 / S3 Files $11,002.59 | — | — |
| `deployment` | MULTI_AZ_1 | FSx for ONTAP $3,525.83 / S3 Files $7,928.32 | FSx for ONTAP $3,561.22 / S3 Files $8,755.20 | FSx for ONTAP $3,579.34 / S3 Files $8,875.46 | FSx for ONTAP $3,960.85 / S3 Files $12,030.81 | FSx for ONTAP $3,890.08 / S3 Files $11,002.59 | — | sourced |
|  | SINGLE_AZ_2 | FSx for ONTAP $2,440.14 / S3 Files $7,928.32 | FSx for ONTAP $2,475.52 / S3 Files $8,755.20 | FSx for ONTAP $2,493.64 / S3 Files $8,875.46 | FSx for ONTAP $2,875.15 / S3 Files $12,030.81 | FSx for ONTAP $2,804.39 / S3 Files $11,002.59 | — | sourced |
|  | MULTI_AZ_2 | FSx for ONTAP $4,541.26 / S3 Files $7,928.32 | FSx for ONTAP $4,576.64 / S3 Files $8,755.20 | FSx for ONTAP $4,594.76 / S3 Files $8,875.46 | FSx for ONTAP $4,976.27 / S3 Files $12,030.81 | FSx for ONTAP $4,905.51 / S3 Files $11,002.59 | — | sourced |
| `efficiency_ssd` | 0 | FSx for ONTAP $2,844.66 / S3 Files $7,928.32 | FSx for ONTAP $2,880.04 / S3 Files $8,755.20 | FSx for ONTAP $2,898.16 / S3 Files $8,875.46 | FSx for ONTAP $3,279.67 / S3 Files $12,030.81 | FSx for ONTAP $3,208.91 / S3 Files $11,002.59 | — | mechanical |
|  | 0.2 | FSx for ONTAP $2,313.88 / S3 Files $7,928.32 | FSx for ONTAP $2,349.27 / S3 Files $8,755.20 | FSx for ONTAP $2,367.39 / S3 Files $8,875.46 | FSx for ONTAP $2,748.90 / S3 Files $12,030.81 | FSx for ONTAP $2,678.13 / S3 Files $11,002.59 | — | mechanical |
|  | 0.65 | FSx for ONTAP $1,119.83 / S3 Files $7,928.32 | FSx for ONTAP $1,155.22 / S3 Files $8,755.20 | FSx for ONTAP $1,173.34 / S3 Files $8,875.46 | FSx for ONTAP $1,554.85 / S3 Files $12,030.81 | FSx for ONTAP $1,484.08 / S3 Files $11,002.59 | — | sourced |
|  | 0.75 | FSx for ONTAP $854.37 / S3 Files $7,928.32 | FSx for ONTAP $889.76 / S3 Files $8,755.20 | FSx for ONTAP $907.87 / S3 Files $8,875.46 | FSx for ONTAP $1,289.39 / S3 Files $12,030.81 | FSx for ONTAP $1,218.62 / S3 Files $11,002.59 | — | sourced |
| `pool_efficiency_retention` | 0 | FSx for ONTAP $1,812.36 / S3 Files $7,928.32 | FSx for ONTAP $1,847.74 / S3 Files $8,755.20 | FSx for ONTAP $1,865.86 / S3 Files $8,875.46 | FSx for ONTAP $2,247.37 / S3 Files $12,030.81 | FSx for ONTAP $2,176.61 / S3 Files $11,002.59 | — | mechanical |
|  | 0.25 | FSx for ONTAP $1,797.73 / S3 Files $7,928.32 | FSx for ONTAP $1,833.12 / S3 Files $8,755.20 | FSx for ONTAP $1,851.24 / S3 Files $8,875.46 | FSx for ONTAP $2,232.75 / S3 Files $12,030.81 | FSx for ONTAP $2,161.98 / S3 Files $11,002.59 | — | mechanical |
|  | 1 | FSx for ONTAP $1,753.87 / S3 Files $7,928.32 | FSx for ONTAP $1,789.25 / S3 Files $8,755.20 | FSx for ONTAP $1,807.37 / S3 Files $8,875.46 | FSx for ONTAP $2,188.88 / S3 Files $12,030.81 | FSx for ONTAP $2,118.12 / S3 Files $11,002.59 | — | mechanical |
| `pool_fraction` | 0 | FSx for ONTAP $2,327.87 / S3 Files $7,928.32 | FSx for ONTAP $2,327.87 / S3 Files $8,755.20 | FSx for ONTAP $2,345.99 / S3 Files $8,875.46 | FSx for ONTAP $2,690.26 / S3 Files $12,030.81 | FSx for ONTAP $2,690.26 / S3 Files $11,002.59 | — | reused |
|  | 0.5 | FSx for ONTAP $1,419.99 / S3 Files $7,928.32 | FSx for ONTAP $1,478.96 / S3 Files $8,755.20 | FSx for ONTAP $1,497.08 / S3 Files $8,875.46 | FSx for ONTAP $1,903.43 / S3 Files $12,030.81 | FSx for ONTAP $1,785.48 / S3 Files $11,002.59 | — | mechanical |
|  | 0.7 | FSx for ONTAP $1,056.87 / S3 Files $7,928.32 | FSx for ONTAP $1,139.43 / S3 Files $8,755.20 | FSx for ONTAP $1,157.55 / S3 Files $8,875.46 | FSx for ONTAP $1,588.73 / S3 Files $12,030.81 | FSx for ONTAP $1,423.60 / S3 Files $11,002.59 | — | reused |
|  | 0.8 | FSx for ONTAP $875.39 / S3 Files $7,928.32 | FSx for ONTAP $969.74 / S3 Files $8,755.20 | FSx for ONTAP $987.86 / S3 Files $8,875.46 | FSx for ONTAP $1,431.45 / S3 Files $12,030.81 | FSx for ONTAP $1,242.74 / S3 Files $11,002.59 | — | reused |
|  | 0.95 | FSx for ONTAP $645.91 / S3 Files $7,928.32 | FSx for ONTAP $757.95 / S3 Files $8,755.20 | FSx for ONTAP $776.07 / S3 Files $8,875.46 | FSx for ONTAP $1,238.29 / S3 Files $12,030.81 | FSx for ONTAP $1,014.19 / S3 Files $11,002.59 | — | mechanical |
| `ssd_headroom` | 0 | FSx for ONTAP $1,525.11 / S3 Files $7,928.32 | FSx for ONTAP $1,560.50 / S3 Files $8,755.20 | FSx for ONTAP $1,578.61 / S3 Files $8,875.46 | FSx for ONTAP $1,960.13 / S3 Files $12,030.81 | FSx for ONTAP $1,889.36 / S3 Files $11,002.59 | — | mechanical |
|  | 0.25 | FSx for ONTAP $1,847.61 / S3 Files $7,928.32 | FSx for ONTAP $1,883.00 / S3 Files $8,755.20 | FSx for ONTAP $1,901.11 / S3 Files $8,875.46 | FSx for ONTAP $2,282.63 / S3 Files $12,030.81 | FSx for ONTAP $2,211.86 / S3 Files $11,002.59 | — | sourced |
|  | 0.5 | FSx for ONTAP $2,170.26 / S3 Files $7,928.32 | FSx for ONTAP $2,205.65 / S3 Files $8,755.20 | FSx for ONTAP $2,223.76 / S3 Files $8,875.46 | FSx for ONTAP $2,605.28 / S3 Files $12,030.81 | FSx for ONTAP $2,534.51 / S3 Files $11,002.59 | — | mechanical |
| `throughput_mbps` | 256 | FSx for ONTAP $1,899.08 / S3 Files $7,928.32 | FSx for ONTAP $1,934.46 / S3 Files $8,755.20 | FSx for ONTAP $1,952.58 / S3 Files $8,875.46 | FSx for ONTAP $2,334.10 / S3 Files $12,030.81 | FSx for ONTAP $2,263.33 / S3 Files $11,002.59 | — | sourced |
|  | 512 | FSx for ONTAP $2,131.02 / S3 Files $7,928.32 | FSx for ONTAP $2,166.40 / S3 Files $8,755.20 | FSx for ONTAP $2,184.52 / S3 Files $8,875.46 | FSx for ONTAP $2,566.03 / S3 Files $12,030.81 | FSx for ONTAP $2,495.27 / S3 Files $11,002.59 | — | sourced |
|  | 1024 | FSx for ONTAP $2,594.89 / S3 Files $7,928.32 | FSx for ONTAP $2,630.27 / S3 Files $8,755.20 | FSx for ONTAP $2,648.39 / S3 Files $8,875.46 | FSx for ONTAP $3,029.90 / S3 Files $12,030.81 | FSx for ONTAP $2,959.14 / S3 Files $11,002.59 | — | sourced |
|  | 2048 | FSx for ONTAP $3,522.63 / S3 Files $7,928.32 | FSx for ONTAP $3,558.02 / S3 Files $8,755.20 | FSx for ONTAP $3,576.13 / S3 Files $8,875.46 | FSx for ONTAP $3,957.65 / S3 Files $12,030.81 | FSx for ONTAP $3,886.88 / S3 Files $11,002.59 | — | sourced |
| `active_fraction` | 0.05 | FSx for ONTAP $1,783.11 / S3 Files $924.16 | FSx for ONTAP $1,818.50 / S3 Files $1,751.04 | FSx for ONTAP $1,836.61 / S3 Files $1,871.30 | FSx for ONTAP $2,218.13 / S3 Files $5,026.65 | FSx for ONTAP $2,147.36 / S3 Files $3,998.43 | P1 64 KiB, P4 64 KiB | mechanical |
|  | 0.1 | FSx for ONTAP $1,783.11 / S3 Files $1,292.80 | FSx for ONTAP $1,818.50 / S3 Files $2,119.68 | FSx for ONTAP $1,836.61 / S3 Files $2,239.94 | FSx for ONTAP $2,218.13 / S3 Files $5,395.29 | FSx for ONTAP $2,147.36 / S3 Files $4,367.07 | P1 64 KiB | mechanical |
|  | 0.2 | FSx for ONTAP $1,783.11 / S3 Files $2,030.08 | FSx for ONTAP $1,818.50 / S3 Files $2,856.96 | FSx for ONTAP $1,836.61 / S3 Files $2,977.22 | FSx for ONTAP $2,218.13 / S3 Files $6,132.57 | FSx for ONTAP $2,147.36 / S3 Files $5,104.35 | — | mechanical |
|  | 0.5 | FSx for ONTAP $1,783.11 / S3 Files $4,241.92 | FSx for ONTAP $1,818.50 / S3 Files $5,068.80 | FSx for ONTAP $1,836.61 / S3 Files $5,189.06 | FSx for ONTAP $2,218.13 / S3 Files $8,344.41 | FSx for ONTAP $2,147.36 / S3 Files $7,316.19 | — | mechanical |
| `s3files_threshold_kib` | 32 | FSx for ONTAP $1,783.11 / S3 Files $520.77 | FSx for ONTAP $1,818.50 / S3 Files $687.35 | FSx for ONTAP $1,836.61 / S3 Files $770.68 | FSx for ONTAP $2,218.13 / S3 Files $2,529.36 | FSx for ONTAP $2,147.36 / S3 Files $2,196.19 | P1 64 KiB, P4 64 KiB, P5 64 KiB | mechanical |
|  | 512 | FSx for ONTAP $1,783.11 / S3 Files $7,928.32 | FSx for ONTAP $1,818.50 / S3 Files $8,755.20 | FSx for ONTAP $1,836.61 / S3 Files $8,875.46 | FSx for ONTAP $2,218.13 / S3 Files $12,030.81 | FSx for ONTAP $2,147.36 / S3 Files $11,002.59 | — | mechanical |
| `first_read_mode` | none | FSx for ONTAP $1,783.11 / S3 Files $7,928.32 | FSx for ONTAP $1,818.50 / S3 Files $8,755.20 | FSx for ONTAP $1,836.61 / S3 Files $8,910.21 | FSx for ONTAP $2,218.13 / S3 Files $12,725.86 | FSx for ONTAP $2,147.36 / S3 Files $11,072.10 | — | mechanical |
|  | working_set | FSx for ONTAP $1,783.11 / S3 Files $7,893.57 | FSx for ONTAP $1,818.50 / S3 Files $8,685.70 | FSx for ONTAP $1,836.61 / S3 Files $8,840.71 | FSx for ONTAP $2,218.13 / S3 Files $12,378.33 | FSx for ONTAP $2,147.36 / S3 Files $11,002.59 | — | mechanical |
| `first_read_stream_billing` | file_read | FSx for ONTAP $1,783.11 / S3 Files $7,928.32 | FSx for ONTAP $1,818.50 / S3 Files $8,755.20 | FSx for ONTAP $1,836.61 / S3 Files $8,916.42 | FSx for ONTAP $2,218.13 / S3 Files $12,850.01 | FSx for ONTAP $2,147.36 / S3 Files $11,084.51 | — | sourced |
| `metadata_multiplier` | 0 | FSx for ONTAP $1,783.11 / S3 Files $7,925.76 | FSx for ONTAP $1,818.50 / S3 Files $8,704.00 | FSx for ONTAP $1,836.61 / S3 Files $8,824.26 | FSx for ONTAP $2,218.13 / S3 Files $11,928.41 | FSx for ONTAP $2,147.36 / S3 Files $10,997.47 | — | mechanical |
|  | 3 | FSx for ONTAP $1,783.11 / S3 Files $7,933.44 | FSx for ONTAP $1,818.50 / S3 Files $8,857.60 | FSx for ONTAP $1,836.61 / S3 Files $8,977.86 | FSx for ONTAP $2,218.13 / S3 Files $12,235.61 | FSx for ONTAP $2,147.36 / S3 Files $11,012.83 | — | mechanical |
|  | 2 | FSx for ONTAP $1,783.11 / S3 Files $7,930.88 | FSx for ONTAP $1,818.50 / S3 Files $8,806.40 | FSx for ONTAP $1,836.61 / S3 Files $8,926.66 | FSx for ONTAP $2,218.13 / S3 Files $12,133.21 | FSx for ONTAP $2,147.36 / S3 Files $11,007.71 | — | observed (for n>1 patterns the re-read operation count is unmeasured) |
| `read_scale` | 0.1 | FSx for ONTAP $1,781.44 / S3 Files $7,889.15 | FSx for ONTAP $1,784.97 / S3 Files $7,971.84 | FSx for ONTAP $1,803.09 / S3 Files $8,092.10 | FSx for ONTAP $2,151.09 / S3 Files $11,020.13 | FSx for ONTAP $2,144.01 / S3 Files $10,986.81 | — | mechanical |
|  | 0.5 | FSx for ONTAP $1,782.18 / S3 Files $7,906.56 | FSx for ONTAP $1,799.87 / S3 Files $8,320.00 | FSx for ONTAP $1,817.99 / S3 Files $8,440.26 | FSx for ONTAP $2,180.88 / S3 Files $11,160.41 | FSx for ONTAP $2,145.50 / S3 Files $10,993.83 | — | mechanical |
|  | 2 | FSx for ONTAP $1,784.97 / S3 Files $7,971.84 | FSx for ONTAP $1,855.74 / S3 Files $9,625.60 | FSx for ONTAP $1,873.86 / S3 Files $9,745.86 | FSx for ONTAP $2,408.59 / S3 Files $13,771.61 | FSx for ONTAP $2,151.09 / S3 Files $11,020.13 | — | mechanical |
|  | 10 | FSx for ONTAP $1,799.87 / S3 Files $8,320.00 | FSx for ONTAP $2,501.61 / S3 Files $16,588.80 | FSx for ONTAP $2,519.73 / S3 Files $16,709.06 | FSx for ONTAP $3,700.32 / S3 Files $27,698.01 | FSx for ONTAP $2,180.88 / S3 Files $11,160.41 | — | mechanical |
| `stored_tib` | 5 | FSx for ONTAP $532.83 / S3 Files $1,982.08 | FSx for ONTAP $541.67 / S3 Files $2,188.80 | FSx for ONTAP $546.20 / S3 Files $2,218.87 | FSx for ONTAP $641.58 / S3 Files $3,007.70 | FSx for ONTAP $623.89 / S3 Files $2,750.65 | — | mechanical |
|  | 10 | FSx for ONTAP $949.54 / S3 Files $3,964.16 | FSx for ONTAP $967.23 / S3 Files $4,377.60 | FSx for ONTAP $976.29 / S3 Files $4,437.73 | FSx for ONTAP $1,167.05 / S3 Files $6,015.40 | FSx for ONTAP $1,131.67 / S3 Files $5,501.30 | — | mechanical |
|  | 50 | FSx for ONTAP $4,283.83 / S3 Files $19,820.80 | FSx for ONTAP $4,372.29 / S3 Files $21,888.00 | FSx for ONTAP $4,417.58 / S3 Files $22,188.65 | FSx for ONTAP $5,719.27 / S3 Files $30,077.02 | FSx for ONTAP $5,194.45 / S3 Files $27,506.48 | — | mechanical |
|  | 100 | FSx for ONTAP $8,451.69 / S3 Files $39,590.40 | FSx for ONTAP $8,744.57 / S3 Files $43,724.80 | FSx for ONTAP $8,835.17 / S3 Files $44,326.10 | FSx for ONTAP $11,438.55 / S3 Files $60,102.85 | FSx for ONTAP $10,388.91 / S3 Files $54,961.77 | — | mechanical |

Object size 4 MiB

| Assumption | Value | P1 | P4 | P5 | P6 | P8 | Patterns whose direction differs from the baseline | Range basis |
|---|---|---|---|---|---|---|---|---|
| baseline | baseline | FSx for ONTAP $1,781.28 / S3 Files $512.14 | FSx for ONTAP $1,781.83 / S3 Files $514.74 | FSx for ONTAP $1,782.11 / S3 Files $516.04 | FSx for ONTAP $1,788.08 / S3 Files $543.52 | FSx for ONTAP $1,786.97 / S3 Files $538.32 | — | — |
| `deployment` | MULTI_AZ_1 | FSx for ONTAP $3,524.00 / S3 Files $512.14 | FSx for ONTAP $3,524.55 / S3 Files $514.74 | FSx for ONTAP $3,524.84 / S3 Files $516.04 | FSx for ONTAP $3,530.80 / S3 Files $543.52 | FSx for ONTAP $3,529.69 / S3 Files $538.32 | — | sourced |
|  | SINGLE_AZ_2 | FSx for ONTAP $2,438.30 / S3 Files $512.14 | FSx for ONTAP $2,438.86 / S3 Files $514.74 | FSx for ONTAP $2,439.14 / S3 Files $516.04 | FSx for ONTAP $2,445.10 / S3 Files $543.52 | FSx for ONTAP $2,443.99 / S3 Files $538.32 | — | sourced |
|  | MULTI_AZ_2 | FSx for ONTAP $4,539.42 / S3 Files $512.14 | FSx for ONTAP $4,539.98 / S3 Files $514.74 | FSx for ONTAP $4,540.26 / S3 Files $516.04 | FSx for ONTAP $4,546.22 / S3 Files $543.52 | FSx for ONTAP $4,545.12 / S3 Files $538.32 | — | sourced |
| `efficiency_ssd` | 0 | FSx for ONTAP $2,842.82 / S3 Files $512.14 | FSx for ONTAP $2,843.38 / S3 Files $514.74 | FSx for ONTAP $2,843.66 / S3 Files $516.04 | FSx for ONTAP $2,849.62 / S3 Files $543.52 | FSx for ONTAP $2,848.52 / S3 Files $538.32 | — | mechanical |
|  | 0.2 | FSx for ONTAP $2,312.05 / S3 Files $512.14 | FSx for ONTAP $2,312.60 / S3 Files $514.74 | FSx for ONTAP $2,312.89 / S3 Files $516.04 | FSx for ONTAP $2,318.85 / S3 Files $543.52 | FSx for ONTAP $2,317.74 / S3 Files $538.32 | — | mechanical |
|  | 0.65 | FSx for ONTAP $1,118.00 / S3 Files $512.14 | FSx for ONTAP $1,118.55 / S3 Files $514.74 | FSx for ONTAP $1,118.84 / S3 Files $516.04 | FSx for ONTAP $1,124.80 / S3 Files $543.52 | FSx for ONTAP $1,123.69 / S3 Files $538.32 | — | sourced |
|  | 0.75 | FSx for ONTAP $852.54 / S3 Files $512.14 | FSx for ONTAP $853.09 / S3 Files $514.74 | FSx for ONTAP $853.38 / S3 Files $516.04 | FSx for ONTAP $859.34 / S3 Files $543.52 | FSx for ONTAP $858.23 / S3 Files $538.32 | — | sourced |
| `pool_efficiency_retention` | 0 | FSx for ONTAP $1,810.52 / S3 Files $512.14 | FSx for ONTAP $1,811.08 / S3 Files $514.74 | FSx for ONTAP $1,811.36 / S3 Files $516.04 | FSx for ONTAP $1,817.32 / S3 Files $543.52 | FSx for ONTAP $1,816.22 / S3 Files $538.32 | — | mechanical |
|  | 0.25 | FSx for ONTAP $1,795.90 / S3 Files $512.14 | FSx for ONTAP $1,796.45 / S3 Files $514.74 | FSx for ONTAP $1,796.74 / S3 Files $516.04 | FSx for ONTAP $1,802.70 / S3 Files $543.52 | FSx for ONTAP $1,801.59 / S3 Files $538.32 | — | mechanical |
|  | 1 | FSx for ONTAP $1,752.03 / S3 Files $512.14 | FSx for ONTAP $1,752.59 / S3 Files $514.74 | FSx for ONTAP $1,752.87 / S3 Files $516.04 | FSx for ONTAP $1,758.83 / S3 Files $543.52 | FSx for ONTAP $1,757.72 / S3 Files $538.32 | — | mechanical |
| `pool_fraction` | 0 | FSx for ONTAP $2,327.87 / S3 Files $512.14 | FSx for ONTAP $2,327.87 / S3 Files $514.74 | FSx for ONTAP $2,328.15 / S3 Files $516.04 | FSx for ONTAP $2,333.53 / S3 Files $543.52 | FSx for ONTAP $2,333.53 / S3 Files $538.32 | — | reused |
|  | 0.5 | FSx for ONTAP $1,416.94 / S3 Files $512.14 | FSx for ONTAP $1,417.86 / S3 Files $514.74 | FSx for ONTAP $1,418.14 / S3 Files $516.04 | FSx for ONTAP $1,424.49 / S3 Files $543.52 | FSx for ONTAP $1,422.65 / S3 Files $538.32 | — | mechanical |
|  | 0.7 | FSx for ONTAP $1,052.59 / S3 Files $512.14 | FSx for ONTAP $1,053.88 / S3 Files $514.74 | FSx for ONTAP $1,054.17 / S3 Files $516.04 | FSx for ONTAP $1,060.90 / S3 Files $543.52 | FSx for ONTAP $1,058.32 / S3 Files $538.32 | — | reused |
|  | 0.8 | FSx for ONTAP $870.50 / S3 Files $512.14 | FSx for ONTAP $871.97 / S3 Files $514.74 | FSx for ONTAP $872.25 / S3 Files $516.04 | FSx for ONTAP $879.19 / S3 Files $543.52 | FSx for ONTAP $876.24 / S3 Files $538.32 | — | reused |
|  | 0.95 | FSx for ONTAP $640.10 / S3 Files $512.14 | FSx for ONTAP $641.85 / S3 Files $514.74 | FSx for ONTAP $642.14 / S3 Files $516.04 | FSx for ONTAP $649.36 / S3 Files $543.52 | FSx for ONTAP $645.86 / S3 Files $538.32 | — | mechanical |
| `ssd_headroom` | 0 | FSx for ONTAP $1,523.28 / S3 Files $512.14 | FSx for ONTAP $1,523.83 / S3 Files $514.74 | FSx for ONTAP $1,524.11 / S3 Files $516.04 | FSx for ONTAP $1,530.08 / S3 Files $543.52 | FSx for ONTAP $1,528.97 / S3 Files $538.32 | — | mechanical |
|  | 0.25 | FSx for ONTAP $1,845.78 / S3 Files $512.14 | FSx for ONTAP $1,846.33 / S3 Files $514.74 | FSx for ONTAP $1,846.61 / S3 Files $516.04 | FSx for ONTAP $1,852.58 / S3 Files $543.52 | FSx for ONTAP $1,851.47 / S3 Files $538.32 | — | sourced |
|  | 0.5 | FSx for ONTAP $2,168.43 / S3 Files $512.14 | FSx for ONTAP $2,168.98 / S3 Files $514.74 | FSx for ONTAP $2,169.26 / S3 Files $516.04 | FSx for ONTAP $2,175.23 / S3 Files $543.52 | FSx for ONTAP $2,174.12 / S3 Files $538.32 | — | mechanical |
| `throughput_mbps` | 256 | FSx for ONTAP $1,897.25 / S3 Files $512.14 | FSx for ONTAP $1,897.80 / S3 Files $514.74 | FSx for ONTAP $1,898.08 / S3 Files $516.04 | FSx for ONTAP $1,904.04 / S3 Files $543.52 | FSx for ONTAP $1,902.94 / S3 Files $538.32 | — | sourced |
|  | 512 | FSx for ONTAP $2,129.18 / S3 Files $512.14 | FSx for ONTAP $2,129.74 / S3 Files $514.74 | FSx for ONTAP $2,130.02 / S3 Files $516.04 | FSx for ONTAP $2,135.98 / S3 Files $543.52 | FSx for ONTAP $2,134.87 / S3 Files $538.32 | — | sourced |
|  | 1024 | FSx for ONTAP $2,593.05 / S3 Files $512.14 | FSx for ONTAP $2,593.61 / S3 Files $514.74 | FSx for ONTAP $2,593.89 / S3 Files $516.04 | FSx for ONTAP $2,599.85 / S3 Files $543.52 | FSx for ONTAP $2,598.75 / S3 Files $538.32 | — | sourced |
|  | 2048 | FSx for ONTAP $3,520.80 / S3 Files $512.14 | FSx for ONTAP $3,521.35 / S3 Files $514.74 | FSx for ONTAP $3,521.63 / S3 Files $516.04 | FSx for ONTAP $3,527.60 / S3 Files $543.52 | FSx for ONTAP $3,526.49 / S3 Files $538.32 | — | sourced |
| `metadata_multiplier` | 0 | FSx for ONTAP $1,781.28 / S3 Files $512.10 | FSx for ONTAP $1,781.83 / S3 Files $513.94 | FSx for ONTAP $1,782.11 / S3 Files $515.24 | FSx for ONTAP $1,788.08 / S3 Files $541.92 | FSx for ONTAP $1,786.97 / S3 Files $538.24 | — | mechanical |
|  | 3 | FSx for ONTAP $1,781.28 / S3 Files $512.22 | FSx for ONTAP $1,781.83 / S3 Files $516.34 | FSx for ONTAP $1,782.11 / S3 Files $517.64 | FSx for ONTAP $1,788.08 / S3 Files $546.72 | FSx for ONTAP $1,786.97 / S3 Files $538.48 | — | mechanical |
|  | 6 | FSx for ONTAP $1,781.28 / S3 Files $512.34 | FSx for ONTAP $1,781.83 / S3 Files $518.74 | FSx for ONTAP $1,782.11 / S3 Files $520.04 | FSx for ONTAP $1,788.08 / S3 Files $551.52 | FSx for ONTAP $1,786.97 / S3 Files $538.72 | — | observed (for n>1 patterns the re-read operation count is unmeasured) |
| `read_scale` | 0.1 | FSx for ONTAP $1,781.25 / S3 Files $512.01 | FSx for ONTAP $1,781.31 / S3 Files $512.27 | FSx for ONTAP $1,781.59 / S3 Files $513.58 | FSx for ONTAP $1,787.03 / S3 Files $538.59 | FSx for ONTAP $1,786.92 / S3 Files $538.07 | — | mechanical |
|  | 0.5 | FSx for ONTAP $1,781.26 / S3 Files $512.07 | FSx for ONTAP $1,781.54 / S3 Files $513.37 | FSx for ONTAP $1,781.82 / S3 Files $514.67 | FSx for ONTAP $1,787.49 / S3 Files $540.78 | FSx for ONTAP $1,786.94 / S3 Files $538.18 | — | mechanical |
|  | 2 | FSx for ONTAP $1,781.31 / S3 Files $512.27 | FSx for ONTAP $1,782.41 / S3 Files $517.48 | FSx for ONTAP $1,782.70 / S3 Files $518.78 | FSx for ONTAP $1,905.21 / S3 Files $549.00 | FSx for ONTAP $1,787.03 / S3 Files $538.59 | — | mechanical |
|  | 10 | FSx for ONTAP $1,781.54 / S3 Files $513.37 | FSx for ONTAP $2,134.97 / S3 Files $539.40 | FSx for ONTAP $2,135.26 / S3 Files $540.70 | FSx for ONTAP $2,610.33 / S3 Files $592.84 | FSx for ONTAP $1,787.49 / S3 Files $540.78 | — | mechanical |
| `stored_tib` | 5 | FSx for ONTAP $532.37 / S3 Files $128.03 | FSx for ONTAP $532.51 / S3 Files $128.68 | FSx for ONTAP $532.58 / S3 Files $129.01 | FSx for ONTAP $534.07 / S3 Files $135.88 | FSx for ONTAP $533.79 / S3 Files $134.58 | — | mechanical |
|  | 10 | FSx for ONTAP $948.62 / S3 Files $256.07 | FSx for ONTAP $948.90 / S3 Files $257.37 | FSx for ONTAP $949.04 / S3 Files $258.02 | FSx for ONTAP $952.02 / S3 Files $271.76 | FSx for ONTAP $951.47 / S3 Files $269.16 | — | mechanical |
|  | 50 | FSx for ONTAP $4,279.25 / S3 Files $1,280.34 | FSx for ONTAP $4,280.63 / S3 Files $1,286.85 | FSx for ONTAP $4,281.34 / S3 Files $1,290.10 | FSx for ONTAP $4,644.14 / S3 Files $1,358.80 | FSx for ONTAP $4,293.47 / S3 Files $1,345.79 | — | mechanical |
|  | 100 | FSx for ONTAP $8,442.52 / S3 Files $2,509.48 | FSx for ONTAP $8,561.25 / S3 Files $2,522.50 | FSx for ONTAP $8,562.67 / S3 Files $2,529.01 | FSx for ONTAP $9,288.28 / S3 Files $2,666.41 | FSx for ONTAP $8,586.95 / S3 Files $2,640.38 | — | mechanical |

#### Assumption values at which the lower subtotal changes sides

For the continuous numeric assumptions, the value x* at which the lower side changes is found by a deterministic bisection. The search range is truncated at the applicable upper bound, split into 256 intervals, and the sign-changing intervals are bisected. Values are to three significant figures. "none" means no change within the search range and makes no claim outside it. The enumerated assumptions (`deployment`, `throughput_mbps`, `first_read_mode`, `first_read_stream_billing`) are handled in the one-at-a-time table's "patterns whose direction differs" column. `active_fraction` is 64 KiB only; 4 MiB reads "not applicable".

| Assumption | 64 KiB P1 | 64 KiB P4 | 64 KiB P5 | 64 KiB P6 | 64 KiB P8 | 4 MiB P1 | 4 MiB P4 | 4 MiB P5 | 4 MiB P6 | 4 MiB P8 |
|---|---|---|---|---|---|---|---|---|---|---|
| `pool_fraction` | none | none | none | none | none | none | none | none | none | none |
| `efficiency_ssd` | none | none | none | none | none | 0.878 (below it S3 Files, at or above FSx for ONTAP, outside the sourced range) | 0.878 (below it S3 Files, at or above FSx for ONTAP, outside the sourced range) | 0.877 (below it S3 Files, at or above FSx for ONTAP, outside the sourced range) | 0.869 (below it S3 Files, at or above FSx for ONTAP, outside the sourced range) | 0.871 (below it S3 Files, at or above FSx for ONTAP, outside the sourced range) |
| `pool_efficiency_retention` | none | none | none | none | none | none | none | none | none | none |
| `ssd_headroom` | none | none | none | none | none | none | none | none | none | none |
| `active_fraction` | 0.167 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 0.0591 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 0.0453 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | none | none | not applicable | not applicable | not applicable | not applicable | not applicable |
| `metadata_multiplier` | none | none | none | none | none | 3.17e+04 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 1.58e+03 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 1.58e+03 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 779 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 1.56e+04 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) |
| `read_scale` | none (up to 2.02e+03) | none (up to 101) | none (up to 96.4) | none (up to 33.8) | none (up to 92) | none (up to 2.02e+03) | none (up to 101) | none (up to 96.4) | none (up to 33.8) | none (up to 92) |
| `stored_tib` | 0.69 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 0.627 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 0.619 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 0.47 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | 0.513 (below it S3 Files, at or above FSx for ONTAP, no sourced range (mechanical search range)) | none (up to 1.02e+03) | none (up to 1.02e+03) | none (up to 1.02e+03) | none (up to 675) | none (up to 1.02e+03) |
| `s3files_threshold_kib` | changes when the threshold is below 64 KiB | changes when the threshold is below 64 KiB | changes when the threshold is below 64 KiB | none | none | not applicable | not applicable | not applicable | not applicable | not applicable |

Search ranges [lo, hi]: `pool_fraction`: 0-1, `efficiency_ssd`: 0-0.99, `pool_efficiency_retention`: 0-1, `ssd_headroom`: 0-1, `active_fraction`: 0-1, `metadata_multiplier`: 0.000977-1.68e+07, `read_scale`: 0.000977-1.68e+07, `stored_tib`: 0.125-1.02e+03. The upper bounds of `read_scale` and `stored_tib` are truncated per cell to the value at which the required throughput stays within the maximum tier. The `stored_tib` upper bound of 1.02e+03 TiB is a sourceless mechanical value. Two or more changes falling within a single interval (1/256) cannot be detected (a dense sweep in the tests confirms none are missed at the current prices).

#### Changes of sides under two assumptions together

The one-dimensional break-even depends on the other assumptions. The two most dependent pairs are produced by the same computation. Each cell is the change value x* ("none" if there is none).

Fixed: `pool_fraction`; moved: `active_fraction` (64 KiB)

| `pool_fraction` | P1 | P4 | P5 | P6 | P8 |
|---|---|---|---|---|---|
| 0 | 0.24 | 0.128 | 0.114 | none | none |
| 0.3 | 0.167 | 0.0591 | 0.0453 | none | none |
| 0.5 | 0.117 | 0.0131 | none | none | none |
| 0.8 | 0.0434 | none | none | none | none |
| 0.95 | 0.0123 | none | none | none | none |

Fixed: `pool_fraction` x `pool_efficiency_retention`; moved: `efficiency_ssd` (4 MiB)

| `pool_fraction` / `pool_efficiency_retention` | P1 | P4 | P5 | P6 | P8 |
|---|---|---|---|---|---|
| 0.3 / 0.5 | 0.878 | 0.878 | 0.877 | 0.869 | 0.871 |
| 0.3 / 1 | 0.855 | 0.854 | 0.854 | 0.846 | 0.847 |
| 0.7 / 0.5 | 0.823 | 0.822 | 0.822 | 0.805 | 0.807 |
| 0.7 / 1 | 0.726 | 0.725 | 0.725 | 0.71 | 0.712 |
| 0.8 / 0.5 | 0.784 | 0.783 | 0.782 | 0.76 | 0.762 |
| 0.8 / 1 | 0.649 | 0.648 | 0.647 | 0.628 | 0.631 |

#### Scenarios that move several assumptions together

Results of moving several assumptions together. The names are given by the direction moved (that side's subtotal goes down / up), not by "favourable" or "unfavourable". J1-J4 move 3, 3, 2, and 2 assumptions and are not perfectly matched: with the baseline active fraction at its 100% ceiling there is no room to raise the S3 Files subtotal, so the assumptions that can be placed on the raising side are limited to `metadata_multiplier` and `first_read_stream_billing`, and the direction-indeterminate `first_read_mode=none` was dropped from J3. A set of simultaneously moved values is neither a prediction nor a recommendation; it is an example showing that the direction can change.

Object size 64 KiB

| Scenario | P1 | P4 | P5 | P6 | P8 | Patterns whose direction differs from the baseline |
|---|---|---|---|---|---|---|
| J0 | FSx for ONTAP $1,783.11 / S3 Files $7,928.32 | FSx for ONTAP $1,818.50 / S3 Files $8,755.20 | FSx for ONTAP $1,836.61 / S3 Files $8,875.46 | FSx for ONTAP $2,218.13 / S3 Files $12,030.81 | FSx for ONTAP $2,147.36 / S3 Files $11,002.59 | — |
| J1 (3 assumptions) | FSx for ONTAP $402.77 / S3 Files $7,928.32 | FSx for ONTAP $497.12 / S3 Files $8,755.20 | FSx for ONTAP $515.24 / S3 Files $8,875.46 | FSx for ONTAP $958.83 / S3 Files $12,030.81 | FSx for ONTAP $770.12 / S3 Files $11,002.59 | — |
| J1 − pool_fraction | FSx for ONTAP $799.54 / S3 Files $7,928.32 | FSx for ONTAP $834.92 / S3 Files $8,755.20 | FSx for ONTAP $853.04 / S3 Files $8,875.46 | FSx for ONTAP $1,234.55 / S3 Files $12,030.81 | FSx for ONTAP $1,163.79 / S3 Files $11,002.59 | — |
| J1 − efficiency_ssd | FSx for ONTAP $797.40 / S3 Files $7,928.32 | FSx for ONTAP $891.75 / S3 Files $8,755.20 | FSx for ONTAP $909.87 / S3 Files $8,875.46 | FSx for ONTAP $1,353.46 / S3 Files $12,030.81 | FSx for ONTAP $1,164.75 / S3 Files $11,002.59 | — |
| J1 − pool_efficiency_retention | FSx for ONTAP $549.00 / S3 Files $7,928.32 | FSx for ONTAP $643.35 / S3 Files $8,755.20 | FSx for ONTAP $661.47 / S3 Files $8,875.46 | FSx for ONTAP $1,105.06 / S3 Files $12,030.81 | FSx for ONTAP $916.35 / S3 Files $11,002.59 | — |
| J2 (3 assumptions) | FSx for ONTAP $3,955.97 / S3 Files $7,928.32 | FSx for ONTAP $3,955.97 / S3 Files $8,755.20 | FSx for ONTAP $3,974.09 / S3 Files $8,875.46 | FSx for ONTAP $4,318.36 / S3 Files $12,030.81 | FSx for ONTAP $4,318.36 / S3 Files $11,002.59 | — |
| J3 (2 assumptions) | FSx for ONTAP $1,783.11 / S3 Files $921.60 | FSx for ONTAP $1,818.50 / S3 Files $1,699.84 | FSx for ONTAP $1,836.61 / S3 Files $1,820.10 | FSx for ONTAP $2,218.13 / S3 Files $4,924.25 | FSx for ONTAP $2,147.36 / S3 Files $3,993.31 | P1, P4, P5 |
| J3 − active_fraction | FSx for ONTAP $1,783.11 / S3 Files $7,925.76 | FSx for ONTAP $1,818.50 / S3 Files $8,704.00 | FSx for ONTAP $1,836.61 / S3 Files $8,824.26 | FSx for ONTAP $2,218.13 / S3 Files $11,928.41 | FSx for ONTAP $2,147.36 / S3 Files $10,997.47 | — |
| J3 − metadata_multiplier | FSx for ONTAP $1,783.11 / S3 Files $924.16 | FSx for ONTAP $1,818.50 / S3 Files $1,751.04 | FSx for ONTAP $1,836.61 / S3 Files $1,871.30 | FSx for ONTAP $2,218.13 / S3 Files $5,026.65 | FSx for ONTAP $2,147.36 / S3 Files $3,998.43 | P1, P4 |
| J4 (2 assumptions) | FSx for ONTAP $1,783.11 / S3 Files $7,930.88 | FSx for ONTAP $1,818.50 / S3 Files $8,806.40 | FSx for ONTAP $1,836.61 / S3 Files $8,967.62 | FSx for ONTAP $2,218.13 / S3 Files $12,952.41 | FSx for ONTAP $2,147.36 / S3 Files $11,089.63 | — |

Object size 4 MiB

| Scenario | P1 | P4 | P5 | P6 | P8 | Patterns whose direction differs from the baseline |
|---|---|---|---|---|---|---|
| J0 | FSx for ONTAP $1,781.28 / S3 Files $512.14 | FSx for ONTAP $1,781.83 / S3 Files $514.74 | FSx for ONTAP $1,782.11 / S3 Files $516.04 | FSx for ONTAP $1,788.08 / S3 Files $543.52 | FSx for ONTAP $1,786.97 / S3 Files $538.32 | — |
| J1 (3 assumptions) | FSx for ONTAP $397.88 / S3 Files $512.14 | FSx for ONTAP $399.35 / S3 Files $514.74 | FSx for ONTAP $399.64 / S3 Files $516.04 | FSx for ONTAP $406.57 / S3 Files $543.52 | FSx for ONTAP $403.62 / S3 Files $538.32 | P1, P4, P5, P6, P8 |
| J1 − pool_fraction | FSx for ONTAP $797.70 / S3 Files $512.14 | FSx for ONTAP $798.26 / S3 Files $514.74 | FSx for ONTAP $798.54 / S3 Files $516.04 | FSx for ONTAP $804.50 / S3 Files $543.52 | FSx for ONTAP $803.40 / S3 Files $538.32 | — |
| J1 − efficiency_ssd | FSx for ONTAP $792.51 / S3 Files $512.14 | FSx for ONTAP $793.98 / S3 Files $514.74 | FSx for ONTAP $794.27 / S3 Files $516.04 | FSx for ONTAP $801.20 / S3 Files $543.52 | FSx for ONTAP $798.25 / S3 Files $538.32 | — |
| J1 − pool_efficiency_retention | FSx for ONTAP $544.11 / S3 Files $512.14 | FSx for ONTAP $545.58 / S3 Files $514.74 | FSx for ONTAP $545.87 / S3 Files $516.04 | FSx for ONTAP $552.80 / S3 Files $543.52 | FSx for ONTAP $549.85 / S3 Files $538.32 | — |
| J2 (3 assumptions) | FSx for ONTAP $3,955.97 / S3 Files $512.14 | FSx for ONTAP $3,955.97 / S3 Files $514.74 | FSx for ONTAP $3,956.25 / S3 Files $516.04 | FSx for ONTAP $3,961.63 / S3 Files $543.52 | FSx for ONTAP $3,961.63 / S3 Files $538.32 | — |
| J3 (2 assumptions) | FSx for ONTAP $1,781.28 / S3 Files $512.10 | FSx for ONTAP $1,781.83 / S3 Files $513.94 | FSx for ONTAP $1,782.11 / S3 Files $515.24 | FSx for ONTAP $1,788.08 / S3 Files $541.92 | FSx for ONTAP $1,786.97 / S3 Files $538.24 | — |
| J3 − active_fraction | FSx for ONTAP $1,781.28 / S3 Files $512.10 | FSx for ONTAP $1,781.83 / S3 Files $513.94 | FSx for ONTAP $1,782.11 / S3 Files $515.24 | FSx for ONTAP $1,788.08 / S3 Files $541.92 | FSx for ONTAP $1,786.97 / S3 Files $538.24 | — |
| J3 − metadata_multiplier | FSx for ONTAP $1,781.28 / S3 Files $512.14 | FSx for ONTAP $1,781.83 / S3 Files $514.74 | FSx for ONTAP $1,782.11 / S3 Files $516.04 | FSx for ONTAP $1,788.08 / S3 Files $543.52 | FSx for ONTAP $1,786.97 / S3 Files $538.32 | — |
| J4 (2 assumptions) | FSx for ONTAP $1,781.28 / S3 Files $512.34 | FSx for ONTAP $1,781.83 / S3 Files $518.74 | FSx for ONTAP $1,782.11 / S3 Files $520.04 | FSx for ONTAP $1,788.08 / S3 Files $551.52 | FSx for ONTAP $1,786.97 / S3 Files $538.72 | — |

Whether a combination like J1 holds as a real configuration (for instance when pool 80% hits the SSD minimum) has not been confirmed.

#### Items not included

Noncurrent-version retention (S3 Files side) can be entered with `--assume noncurrent_version_gib=GiB` and is added to the subtotal as extra S3 Standard storage (default 0). Snapshot retention (FSx for ONTAP side) takes an input with `--assume snapshot_gib=GiB`, but which tier it sits on and how it is charged are not consistent across the official pages, so it is not put into the formula (default 0, open/unconfirmed). Neither has a measured formula from retention days to capacity, so capacity is given directly.

No numbers are given. The "confidence of basis" uses the four words documented / verified / hypothesis / open.

| Item | Direction | Basis | Confidence of basis | Status |
|---|---|---|---|---|
| Snapshot retention (FSx for ONTAP side) | the FSx for ONTAP subtotal is expected to rise | the official pages are not consistent on which tier the retained data sits on or how it is charged | open (unconfirmed; the direction too) | input available (snapshot_gib), not put into the formula |
| Metadata SSD for the pool-placed data | the FSx for ONTAP subtotal rises | the documented statement that file metadata always remains on the SSD tier; one rough figure (the sizing blog) | documented (the volume-capacity page, the sizing blog); the base unit is open | not included (pending the PR-A2 decision) |
| Added SSD IOPS, backup, snapshot reserve | the FSx for ONTAP subtotal rises | this design has not read the unit price and charging mechanism in the documentation | open | not included |
| Write requests to the pool | the FSx for ONTAP subtotal rises | a unit price is defined in the model but not used in the formula (confirmed in the code) | open (the fact about the code is verified) | not included |
| Pool read operation count | the FSx for ONTAP subtotal | the documentation counts it in three ways and it is unconfirmed | open | included in the subtotal but unconfirmed |
| GETs through S3 Access Points | the FSx for ONTAP subtotal rises | the model adds only the PUT through the access point (confirmed in the code); the GET charge depends on the unit price and the path | open (the fact about the code is verified; the unit price was not re-fetched) | not included |
| Storage of metadata on high-performance storage | the S3 Files subtotal rises | the documentation states that metadata of an accessed directory does not expire; the charging basis is not in the documentation | documented (the metering page); the charging basis is open | not included |

#### Procedure for running your own values

Check the list of accepted assumptions with `--list-assumptions`. Give your own environment's values with `--assume key=value`, and do not compare against the values in the published document; compare two outputs that place the same assumptions. The subtotals are major-line-item subtotals, not monthly totals.

```bash
# 1. The list of accepted assumptions (key, default, accepted range, baseline-value tier)
python3 tools/finops_model.py --list-assumptions

# 2. Print the subtotal table with your own values (50 TiB stored, Multi-AZ, 65% SSD-tier efficiency, 70% pool)
python3 tools/finops_model.py --baseline-table \
  --assume stored_tib=50 --assume deployment=MULTI_AZ_1 \
  --assume efficiency_ssd=0.65 --assume pool_fraction=0.70

# 3. Print the breakdown as JSON with English labels (example replacing the active fraction with a measured value)
python3 tools/finops_model.py --baseline-json --lang en --assume active_fraction=0.10 > my-run.json
```

The values are an example of the command form, neither recommended values nor a prediction of the result.

### When the same data is read repeatedly — egress is what decides it

Every estimate so far assumed the consumers sit in the same Region. Transfer within a Region is not charged, which is why the comparison came down to storage and request rates.

**With the consumers on premises it is a different question.** Data transfer is charged on bytes leaving the Region, so it multiplies by the number of times the same file is read again. That multiplier is exactly what a cache removes.

| Assumption | Value |
|---|---|
| Whole dataset (logical) | 20,480 GiB |
| Monthly working set (unique bytes actually touched) | 2,048 GiB |
| Reads of the same file per month | 30 |
| Total read per month | 61,440 GiB |
| Average object size | 4 MiB |
| Assumed cache refetch rate | 20% |
| Transfer path | Internet (tiered rate) |

- A reference dataset re-read 30 times a month. The shape assumed is a workload that reads the same input over and over — regression testing, replay, reconciliation

**Reading S3 directly from on premises**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard, 20,480 GiB) | $512.00 |
| GET requests (15,728,640) | $5.82 |
| **Data transfer (all 61,440 GiB read leaves the Region)** | $5,693.44 |
| **Total (monthly)** | **$6,211.26** |

**Copying everything from S3 to on premises and reading it there (DataSync)**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard, 20,480 GiB) | $512.00 |
| Data transfer (the whole 20,480 GiB, once) | $2,078.72 |
| DataSync transfer | $256.00 |
| **Total (monthly)** | **$2,846.72** |

**Reading through FSx for ONTAP + FlexCache (this architecture)**

| Line item | Monthly |
|---|---|
| SSD storage (4,424 GiB) | $663.60 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (11,469 GiB) | $272.96 |
| Data transfer (working set 2,048 GiB plus 20% refetch) | $280.17 |
| **Total (monthly)** | **$1,332.69** |

Reading directly, transfer alone accounts for $5,693.44 (92%). Storage and requests are close to rounding error. This architecture serves the same reads for $1,332.69, a 4.7th of reading directly.

The difference from a full copy is a difference in bytes moved. The copy carries the whole dataset, 20,480 GiB. The cache carries the working set, 2,048 GiB, plus refetches. Monthly, that is $2,846.72 against $1,332.69. On top of it, the capacity provisioned on premises is the whole dataset in one case and the working set in the other. That part does not appear on an AWS bill.

#### Request charges at 10 reads

The assumptions are those above, with the read count fixed at 10. A working set of 2,048 GiB in 4 MiB objects is 524,288 unique objects and 5,242,880 reads.

| Approach | Line item | Total request charges |
|---|---|---|
| Reading the S3 bucket directly | S3 GET (5,242,880) $1.94 | **$1.94** |
| Reading through an FSx for ONTAP S3 AP | GET through an S3 AP (5,242,880) $0.15, Capacity pool reads (440,402 operations) $0.16 | **$0.31** |
| Reading FSx for ONTAP + FlexCache over NFS / SMB (this architecture) | Capacity pool reads (440,402 operations, cache fill only) $0.16 | **$0.16** |
| A full copy with S3 + DataSync | S3 GET (5,242,880; the whole dataset, once) $1.94, S3 LIST $0.02 | **$1.96** |

**At this scale request charges are not the dominant term.** Transfer under the same conditions is $2,078.72, which is 1,072x the $1.94 of request charges incurred by reading directly. What this architecture does on the read side is carry fewer bytes, not pay a lower request rate.

Reading through FlexCache incurs no S3 requests at all, because the consumers read over NFS or SMB. What remains is the read from the origin's capacity pool while the cache fills, counted in the operation size FabricPool works in, 4 MB.

S3 Files is not in this table. **It is not available to the consumers this architecture is for.** The protocols supported are NFSv4.1 and NFSv4.2 only; NFSv3 and SMB are not ([unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html)). That rules out equipment fixed on NFSv3 and any Windows stage of a pipeline. The supported compute the documentation lists is EC2, Lambda, EKS and ECS, with nothing said about mounting from on premises. The case where the consumers can move into AWS is priced further down.

#### Request charges start to matter when the objects are small

The total read stays the same and only the object size changes. The count changes with it, and so does the charge.

| Average object size | Reads per month | Reading S3 directly | Through an S3 AP | This architecture (FlexCache) | As a share of the transfer charge for reading directly |
|---|---|---|---|---|---|
| 8 KiB | 2,684,354,560 | $993.21 | $78.01 | $0.16 | 47.8% |
| 64 KiB | 335,544,320 | $124.15 | $9.89 | $0.16 | 6.0% |
| 256 KiB | 83,886,080 | $31.04 | $2.60 | $0.16 | 1.5% |
| 1,024 KiB | 20,971,520 | $7.76 | $0.77 | $0.16 | 0.4% |
| 4,096 KiB | 5,242,880 | $1.94 | $0.31 | $0.16 | 0.1% |
| 65,536 KiB | 327,680 | $0.12 | $0.17 | $0.16 | 0.0% |

The rightmost column is the one to read. At a few MiB and above, request charges do not reach 1% of the transfer charge. Down at single-digit KiB they reach tens of percent, and at that point both transfer and requests are problems. **"S3 API calls get expensive" holds in this small-object region, and only there.** For a workload with large objects, bytes moved is the only thing worth attacking.

### Looking at transfer and requests together

There are two charges on the read side, transfer and requests, and they respond to different remedies. Transfer falls by carrying fewer bytes; requests fall by making fewer calls. **Which one dominates decides what to do**, so locate your own workload first.

The working set and dataset sizes are fixed; only average object size and read count vary. Both totals include storage — S3 Standard for reading directly, SSD plus capacity pool plus throughput for this architecture. The two columns that move are transfer and requests.

| Average object | Reads per month | Transfer | Requests | Request share | Total, reading directly | This architecture | Ratio | Dominant term |
|---|---|---|---|---|---|---|---|---|
| 8 KiB | 1 | $233.47 | $99.32 | 12% | $844.79 | $1,332.85 | 0.6x | Reading directly is cheaper |
| 8 KiB | 10 | $2,078.72 | $993.21 | 28% | $3,583.93 | $1,332.85 | 2.7x | Transfer (requests not negligible) |
| 8 KiB | 50 | $9,216.00 | $4,966.06 | 34% | $14,694.06 | $1,332.85 | 11.0x | **Both** |
| 64 KiB | 1 | $233.47 | $12.42 | 2% | $757.89 | $1,332.85 | 0.6x | Reading directly is cheaper |
| 64 KiB | 10 | $2,078.72 | $124.15 | 5% | $2,714.87 | $1,332.85 | 2.0x | Transfer |
| 64 KiB | 50 | $9,216.00 | $620.76 | 6% | $10,348.76 | $1,332.85 | 7.8x | Transfer (requests not negligible) |
| 1,024 KiB | 1 | $233.47 | $0.78 | 0% | $746.25 | $1,332.85 | 0.6x | Reading directly is cheaper |
| 1,024 KiB | 10 | $2,078.72 | $7.76 | 0% | $2,598.48 | $1,332.85 | 1.9x | Transfer |
| 1,024 KiB | 50 | $9,216.00 | $38.80 | 0% | $9,766.80 | $1,332.85 | 7.3x | Transfer |
| 4,096 KiB | 1 | $233.47 | $0.19 | 0% | $745.67 | $1,332.85 | 0.6x | Reading directly is cheaper |
| 4,096 KiB | 10 | $2,078.72 | $1.94 | 0% | $2,592.66 | $1,332.85 | 1.9x | Transfer |
| 4,096 KiB | 50 | $9,216.00 | $9.70 | 0% | $9,737.70 | $1,332.85 | 7.3x | Transfer |

There are two ways to read it. **Down a column is the effect of the read count.** Raising the count raises transfer alone; the request share barely moves. **Across a row is the effect of size.** Making the objects smaller leaves transfer unchanged and raises requests, so the share climbs.

#### What to do about each dominant term

| Dominant term | Symptom | What helps | What does not |
|---|---|---|---|
| Transfer | The same data is read many times, in objects of a few MiB or more | Carry only the working set (FlexCache), move the consumers, or lower the rate with Direct Connect | Batching the objects. The count falls but the bytes moved do not |
| Requests | Objects of single-digit KiB, read a very large number of times | Batch into larger objects, or read by a path that does not go through the S3 API | Negotiating the transfer rate. Most of the money is on the request side |
| Both | Small objects, read repeatedly | Batching (for requests) and caching (for transfer) together. Either alone leaves the other | Addressing only one of the two |
| Neither | Few reads, and no file-protocol requirement | Read S3 directly and carry no file system floor | Introducing a cache. The floor costs more than it saves |

This architecture's column barely moves with size or count because the reads do not go through the S3 API and what is carried is limited to the working set. **The floor is therefore what stands out**, which puts it behind in the low-read region — the rows marked "Reading directly is cheaper".

#### For reference — with the consumers moved into AWS

This architecture assumes the consumers are outside AWS and cannot be moved. If they can be moved it is a different question, so that case is priced here for reference.

**Transfer within a Region is not charged.** The $2,078.72 of transfer in the table above disappears entirely. That single line is larger than anything the choice of storage layer moves.

**Reading S3 directly from EC2**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard, 20,480 GiB) | $512.00 |
| S3 GET (5,242,880) | $1.94 |
| Data transfer | $0.00 |
| **Total (monthly)** | **$513.94** |

**Reading as files from EC2 through S3 Files**

| Line item | Monthly |
|---|---|
| Storage (S3 Standard, 20,480 GiB) | $512.00 |
| S3 GET (5,242,880; above the threshold, so straight from the bucket) | $1.94 |
| S3 Files metadata read | $0.80 |
| S3 Files metadata import | $0.14 |
| S3 Files high-performance storage | $0.00 |
| Data transfer | $0.00 |
| **Total (monthly)** | **$514.88** |

**Reading FSx for ONTAP in the same Region**

| Line item | Monthly |
|---|---|
| SSD storage (4,424 GiB) | $663.60 |
| Throughput capacity (128 MBps) | $115.97 |
| Capacity pool storage (11,469 GiB) | $272.96 |
| Data transfer | $0.00 |
| **Total (monthly)** | **$1,052.53** |

S3 Files differs from reading directly by only $0.94. An average object size of 4 MiB is above the 128 KiB threshold, so the data is not held on high-performance storage and storage charges do not increase. As a way to give POSIX file semantics to data in S3, it is inexpensive.

FSx for ONTAP in the same Region is $1,052.53, 2.0x reading directly, because with the transfer difference gone the file system floor is what is left. The reason to choose FSx for ONTAP here is not cost but a requirement: SMB, NFSv3, ONTAP's data management features, or running alongside on-premises systems.

**Moving the consumers is the most effective way to reduce read-side cost.** If they can move, consider that first. This architecture is for the cases where they cannot: the equipment is on site, proximity to what is being measured is required, or investment in existing facilities has not been written off.

#### Sweeping the read count

Only the number of times the same working set is read changes; every other assumption is held.

| Reads per month | Total read per month | Reading directly | This architecture | Ratio, direct to this architecture |
|---|---|---|---|---|
| 1 | 2,048 GiB | $745.67 | $1,332.69 | 0.6x |
| 5 | 10,240 GiB | $1,680.33 | $1,332.69 | 1.3x |
| 10 | 20,480 GiB | $2,592.66 | $1,332.69 | 1.9x |
| 30 | 61,440 GiB | $6,211.26 | $1,332.69 | 4.7x |
| 50 | 102,400 GiB | $9,737.70 | $1,332.69 | 7.3x |
| 100 | 204,800 GiB | $18,451.40 | $1,332.69 | 13.8x |

At one read, reading directly is cheaper: the same bytes move and no file system floor is carried. As the count rises, only the transfer charge for reading directly rises with it, while the cache side does not. **The break-even point is a read count.**

Over Direct Connect the rate is a flat $0.041 per GB (against $0.114 per GB for the first 10 TB to the internet), which lowers the ratio without changing the structure. Port charges are separate and depend on the facility.

The assumption with the most leverage in this section is the working set as a share of the dataset. The closer it gets to the whole dataset, the less a cache is worth and the smaller the gap to a full copy. The more localised the access, the wider the gap.

### The distribution side — an all-SSD cache volume

Every estimate so far looks only at the collection side, the origin. This architecture places a FlexCache cache volume on the distribution side, which is charged separately.

A cache volume cannot be tiered. ONTAP allows a FabricPool origin to be cached, but **the cache volume itself is not tiered** ([supported and unsupported features](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html)). All of the cache therefore sits on SSD.

That works because the cache is sparse. FlexCache does not replicate all of the origin's data; it holds only the blocks actually read. NetApp's sizing guidance recommends **at least 10%** of the origin, which is also the default at creation ([sizing guidance](https://docs.netapp.com/us-en/ontap/flexcache/sizing-concept.html)). Read-heavy workloads are commonly run at 5-15%, and within that band an all-SSD footprint is affordable.

Below is the monthly cost of the distribution side at a cache ratio of 10%, against a full copy at the same site. The full copy is a normal volume, so it is costed with tiering available to it. Costing it as all-SSD would widen the gap, and would not be a fair comparison.

| Workload | Origin logical | Cache SSD (post-efficiency, 10%) | Cache at 10%, monthly | Cache at 20%, monthly | Full copy, monthly | Ratio, copy to cache |
|---|---|---|---|---|---|---|
| HiL test benches | 39,062 GiB | 2,813 GiB | $537.92 | $959.72 | $3,292.29 | 6.1x |
| EDA / CAE | 43,945 GiB | 1,319 GiB | $313.82 | $511.52 | $1,564.09 | 5.0x |
| Media / rendering | 73,242 GiB | 8,790 GiB | $1,550.44 | $2,868.79 | $4,263.32 | 2.7x |
| Genomics | 93,750 GiB | 6,750 GiB | $1,128.47 | $2,140.97 | $4,402.97 | 3.9x |

The gap is narrowest where a large share of the origin is tiered: the copy can tier too, which blunts the difference in SSD rates. Where most of the data is hot, the copy has to sit on SSD as well and the gap widens.

Monthly cost against cache ratio, shown on the workload with the largest origin, Genomics (93,750 GiB).

| Cache ratio | Cache SSD | Cache, monthly | Note |
|---|---|---|---|
| 10% | 6,750 GiB | $1,128.47 | the lower bound in the sizing guidance, and the default at creation |
| 15% | 10,125 GiB | $1,634.72 |  |
| 20% | 13,500 GiB | $2,140.97 | for comparison when the working set does not fit |
| 25% | 16,875 GiB | $2,647.22 |  |
| 50% | 33,750 GiB | $5,178.47 |  |
| 100% | 67,500 GiB | $10,240.97 | effectively a copy, and more expensive than one because it cannot tier |

A ratio of 100% is not a defensible choice. Putting everything in a cache that cannot tier costs more than putting a full copy in a normal volume that can. Sizing a cache at full size, as a "replacement for a copy", lands here.

### The three options side by side — collection and consumption at the same site

No distribution side is added here. **Copy from a bucket into FSx for ONTAP with DataSync and that FSx for ONTAP already serves NFS and SMB, so there is nothing for a cache to do.** A cache earns its cost only when the consumers sit somewhere other than the file system, and the comparison for that case is cache against full copy, in the table above. This table is the single-site case, where every option is one file system or none.

This table assumes the data is delivered to the consumers as files. If the S3 API is enough for them, no distribution layer is needed at all, and the S3-alone figure in each workload's estimate is the floor.

The third column, S3 Files, mounts an S3 bucket as a file system. There is no FSx for ONTAP and so no fixed floor, and the authoritative copy stays in the bucket. The protocols supported are NFSv4.1 and NFSv4.2; **NFSv3 and SMB are not** ([unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html)). On EC2 it needs the S3 Files mount helper (shipped in `amazon-efs-utils`) and is mounted with the `s3files` file system type ([mounting instructions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-mounting.html)). The supported compute is EC2, Lambda, EKS and ECS ([S3 Files overview](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files.html)). Several constraints here cannot be settled on cost, so read these figures together with [specifications that decide whether S3 Files fits](#specifications-that-decide-whether-s3-files-fits) below.

| Workload | Average object | S3 + DataSync + FSx for ONTAP | FSx for ONTAP S3 AP (this architecture) | S3 + S3 Files |
|---|---|---|---|---|
| Vehicle / IoT telemetry | 64 KiB | $3,629.75 | $2,088.02 | $10,756.38 |
| HiL test benches | 1,024 KiB | $3,763.33 | $3,317.22 | does not meet the requirement |
| EDA / CAE | 256 KiB | $2,835.78 | $2,321.44 | $1,522.08 |
| Media / rendering | 512,000 KiB | $4,721.38 | $4,263.42 | $1,809.34 |
| Genomics | 8,192 KiB | $4,707.12 | $4,406.16 | $2,313.22 |

Object size flips the result. S3 Files does not hold files above its default threshold (128 KiB) on high-performance storage; it streams them straight from the bucket. No storage charge arises, which makes it cheap for a workload reading large objects. Files at or below the threshold are imported onto high-performance storage at $0.36 per GB-Mo, which makes it expensive for small objects.

On the large-object rows the S3 Files figure looks like little more than S3 Standard storage. That is the design, not a missing line. Reads at 1 MiB and above bypass high-performance storage and stream from the bucket, so no file system data charge arises. What remains is the S3 GET and a 4 KiB metadata read, and with large objects the count is low enough not to show. S3 GET and PUT are counted on every row.

**The three grow differently as distribution sites are added.** This architecture adds a cache per site against one origin, so each site adds roughly a tenth of the origin's logical size. The DataSync approach places a full copy per site, so each site adds the whole dataset. S3 Files is one VPC per file system, so a file system is created per site; several file systems can attach to the same bucket, and each is charged for what it actually uses. The more sites, the worse the full-copy approach looks.

Where S3 Files comes out cheaper, the reason to choose this architecture anyway is not cost. It is a requirement: the consumers are equipment whose configuration cannot be changed, SMB is needed, they are outside AWS, or ONTAP's data management features have to reach the data as soon as it is collected. On cost alone, and absent such a requirement, there are cases where S3 Files fits better.

#### Why S3 Files is cheaper for large objects

Laying out the line items for Genomics gives the reason in one line. S3 Files **does not hold the data of above-threshold files on high-performance storage**, so storage is charged at the S3 Standard rate and nothing more. FSx for ONTAP puts the equivalent of the working set on SSD.

| Item | Value |
|---|---|
| Logical data | 93,750 GiB |
| S3 Files storage (all logical data in S3 Standard) | $2,301.20 |
| This architecture, SSD portion only (20,250 GiB x $0.15) | $3,037.50 |
| SSD portion as a multiple of all-S3-Standard | 1.32x |

Putting 30% of the logical data on SSD already exceeds the cost of holding all of it in S3 Standard. The throughput capacity floor is on top of that. S3 Files has no such line.

The same table shows what is given up for it. An above-threshold file in S3 Files is fetched from the bucket on every read. If low latency is needed, the threshold has to be raised, and what is raised above it becomes billable at $0.36 per GB-Mo. The low figure is paid for in read latency.

#### Sweeping the storage efficiency assumption

Efficiency is the assumption that moves the figures in this document most. Sweeping the SSD-tier efficiency on Genomics gives the following, with the capacity pool tier always assumed to be half of it.

| SSD-tier efficiency | Pool-tier efficiency | This architecture, monthly | S3 + S3 Files, monthly | Note |
|---|---|---|---|---|
| 0% | 0% | $6,743.54 | $2,313.22 |  |
| 20% | 10% | $5,575.00 | $2,313.22 |  |
| 40% | 20% | $4,406.16 | $2,313.22 | AWS's published figure for seismic data |
| 60% | 30% | $3,237.63 | $2,313.22 |  |
| 75% | 38% | $2,361.04 | $2,313.22 | AWS's published figure for engineering data |

**The S3 Files column does not move.** ONTAP deduplication and compression do not reach S3 storage charges, so no efficiency assumption changes that figure. The assumption therefore changes only this architecture's figure, and an optimistic value understates its monthly cost.

Be careful expecting a high figure where tiering is enabled. **Background efficiency processing does not run on tiered data.** Only what was applied while the block was on SSD is preserved, and a block tiered before efficiency ran stays in the pool with no reduction at all ([FSx for ONTAP documentation](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/manage-vol-SE.html), [NetApp KB](https://kb.netapp.com/Advice_and_Troubleshooting/Data_Storage_Software/ONTAP_OS/Does_ONTAP_apply_efficiencies_to_blocks_that_are_tiered-out_to_Fabricpool%3F)). With a short cooling period, or an `All` policy, the pool-tier figure tends towards 0%.

For small objects the expiry on high-performance storage is the largest lever. Sweeping it on Vehicle / IoT telemetry gives the following (the default is 30 days; the configurable range is 1 to 365).

| Expiry (days) | Active share | S3 + S3 Files, monthly | Note |
|---|---|---|---|
| 1 | 3% | $4,384.31 |  |
| 3 | 10% | $4,823.76 |  |
| 7 | 23% | $5,702.67 |  |
| 30 | 100% | $10,756.38 | default |
| 90 | 100% | $10,756.38 |  |

Shortening it lowers the figure, but reading a file that has expired triggers another import from the bucket. Where reads are spread evenly over time, what shortening saves comes back as import round trips.

The threshold has the same structure. Raising it lets larger files be read at low latency, and what is raised becomes billable on high-performance storage. This column's low figure is paid for by above-threshold files being read at S3 latency.

### The increment when FSx for ONTAP is already there

In the situation this architecture is for, the consumers require NFS or SMB, so FSx for ONTAP is already there. Adding a way in over S3 is therefore not the greenfield question "S3 or FSx for ONTAP" but "which increment is cheaper".

The assumptions are those of Vehicle / IoT telemetry — small objects, written often above (300 million objects a month at 64 KiB). SSD and throughput are taken as already paid for by the existing workload, so only the increment is shown.

| Increment | Line item | Monthly |
|---|---|---|
| Add an S3 AP | PUT through the S3 AP, nothing else | $324.00 |
| Add an S3 bucket and a sync job | S3 storage + S3 PUT + the sync job's GET + DataSync transfer | $1,865.73 |
| Difference |  | **$1,541.73** |

An S3 Access Point carries no hourly charge of its own, so its increment reduces to request charges. The sync job's increment includes storage for holding the same bytes in two places. That difference does not narrow as capacity grows.

<!-- finops-model:end -->

### Three patterns split by where the source of truth sits — S3 Access Points, S3 Files and server-side copy

Since 2026-11, server-side copy (`CopyObject` / `UploadPartCopy`) joins S3 Access Points and general purpose buckets ([What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/)). Under the common baseline's assumptions, I computed the monthly cost and the 3-year total (36 times the monthly cost, constant prices) of the three patterns below. Prices come from the Price List API for ap-northeast-1 (retrieved 2026-11-25); all 13 prices the common baseline uses had the same values. This is price x quantity arithmetic, not a measurement and not a bill.

| Pattern | Source of truth | Writes | Reads |
|---|---|---|---|
| A | FSx for ONTAP (generation 1 `SINGLE_AZ_1`, 128 MBps) | `PutObject` to S3 Access Points | NFS or SMB (the cost model does not depend on the read protocol) |
| B | An S3 general purpose bucket | S3 `PutObject` | S3 Files |
| C | Same as A | Same as A | The working set is copied to a bucket with `CopyObject` each month and read through S3 Files |

A is Single-AZ (no standby) and B's S3 Standard stores data across multiple AZs, so this comparison does not equalize availability or durability. Multi-AZ FSx for ONTAP is not calculated.

Assumptions added to the common baseline:

- A and C: capacity pool write requests counted as the write volume x the capacity pool share (30%) in 4 MiB units, x $0.0047 / 1,000
- B and C: bucket versioning on, with a rule that expires old versions after 1 day
- C: the copied share is the working-set ratio (5% for P1, 50% for P6, 10% otherwise). All S3 Files reads hit the copied working set. A's capacity pool read request line item (the reads by NFS and SMB clients) is kept (removing it lowers P4 / 64 KiB by $37 a month)
- C: COPY at the destination bucket counted at $0.0047 / 1,000. The source access point side assumed to be in the same class as GET ($0.000029 / 1,000), plus capacity pool reads at the source. The actual class charged on the source side is not checked
- No pattern includes the EC2 clients, same-AZ transfer, the initial full load, backups, snapshots or tax

| Cell | A monthly | B monthly | C monthly | A 3 years | B 3 years | C 3 years |
|---|---:|---:|---:|---:|---:|---:|
| P1 / 64 KiB | $1,783 | $7,928 | $2,344 | $64,192 | $285,420 | $84,396 |
| P1 / 4 MiB | $1,781 | $512 | $1,809 | $64,126 | $18,437 | $65,131 |
| P4 / 64 KiB | $1,819 | $8,755 | $3,724 | $65,466 | $315,187 | $134,075 |
| P4 / 4 MiB | $1,782 | $515 | $1,840 | $64,146 | $18,531 | $66,246 |
| P5 / 64 KiB | $1,837 | $8,876 | $3,743 | $66,131 | $319,547 | $134,740 |
| P5 / 4 MiB | $1,782 | $517 | $1,841 | $64,169 | $18,608 | $66,269 |
| P6 / 64 KiB | $2,226 | $12,048 | $9,143 | $80,119 | $433,724 | $329,160 |
| P6 / 4 MiB | $1,795 | $561 | $2,079 | $64,637 | $20,181 | $74,839 |
| P8 / 64 KiB | $2,155 | $11,020 | $3,277 | $77,571 | $396,708 | $117,979 |
| P8 / 4 MiB | $1,794 | $555 | $1,850 | $64,597 | $19,994 | $66,608 |

Without the added assumptions, A and B match the ten cells of the 2026-10-16 post that used the common baseline ([speed and monthly cost of S3 Files](https://dev.to/aws-builders/i-measured-the-speed-and-monthly-cost-of-amazon-s3-files-which-lets-you-use-s3-as-files-and-how-1970)) to the cent. For P5, P6 and P8, which have writes, A is $0.4 to $7.4 a month higher and B $0.9 to $17.1 higher.

The values at which the order flips, and the monthly cost when one assumption moves. All of them depend on placeholder assumptions (the settings of cells P1, P6 and P8, `efficiency_ssd`, `pool_fraction`, `active_fraction`) and none is a measurement.

- SSD data reduction above which A costs less than B (4 MiB): above 87.8% for P4 and above 86.5% for P6 (baseline 40%, pool tier efficiency 0.5x). P6 is lower than the 0.869 given above, which I think comes from the two added line items (capacity pool write requests, B old versions) entering the subtotal; I have not confirmed this by decomposing the line items
- Keeping B's old versions 30 days instead of 1 day raises B for P6 / 4 MiB from $561 to $1,056 (A stays $1,795)
- Share of S3 Files high-performance storage that is active, below which B costs less than A (64 KiB): 16.7% or less for P1, 5.9% or less for P4, 4.5% or less for P5 (baseline 100%)

The one-month breakdown for P4 (USD). The kinds are capacity (storage), performance (throughput capacity) and API (requests and S3 Files reads and writes).

| Item | Kind | 64 KiB | 4 MiB |
|---|---|---:|---:|
| A: SSD | Capacity | 1,548.30 | 1,548.30 |
| A: throughput capacity | Performance | 115.97 | 115.97 |
| A: capacity pool | Capacity | 116.98 | 116.98 |
| A: capacity pool read requests | API | 37.25 | 0.58 |
| A total | | 1,818.50 | 1,781.83 |
| B: S3 storage | Capacity | 512.00 | 512.00 |
| B: S3 Files high-performance storage | Capacity | 7,372.80 | 0 |
| B: S3 Files file data reads | API | 819.20 | 0 |
| B: metadata reads and GET | API | 51.20 | 2.74 |
| B total | | 8,755.20 | 514.74 |
| C: A total | | 1,818.50 | 1,781.83 |
| C: S3 storage of the copied 2 TiB and old versions | Capacity | 52.91 | 52.91 |
| C: `CopyObject` requests (destination and source) | API | 158.68 | 2.48 |
| C: S3 Files high-performance storage (copied part) | Capacity | 737.28 | 0 |
| C: S3 Files import and reads, GET and metadata | API | 953.22 | 2.88 |
| C: capacity pool reads at the source | API | 3.72 | 0.06 |
| C total | | 3,724.30 | 1,840.16 |

What the tables show:

- C was costed with all of A included, so it comes out higher than A: $28 to $283 a month more at 4 MiB and $561 to $6,918 at 64 KiB
- At 64 KiB the order was A < C < B, because C puts only the working set into S3 Files. Copying everything in P4 makes C $13,043 a month, above B. At 4 MiB the order was B < A < C
- This comparison covers capacity, performance and API charges only. A includes 128 MBps of throughput capacity; S3 Files throughput for B is not costed
- A's SSD (10,322 GiB) uses the common baseline's 20% headroom, which is about 83% utilization. Sizing it to the user guide's recommendation (keep SSD tier utilization from staying above 80%, [Managing storage capacity](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/managing-storage-capacity.html)) plus the up to 16% reserved for ONTAP overhead on the same page gives 12,800 GiB, which raises A's and C's monthly cost by $371.70 in every cell. The order from cheapest does not change at 64 KiB or at 4 MiB

Monthly cost with a different capacity pool share for A (USD, other assumptions unchanged):

| Cell | B | A (30%) | A (80%) | A (90%) | C (30%) | C (90%) |
|---|---:|---:|---:|---:|---:|---:|
| P1 / 64 KiB | 7,928 | 1,783 | 875 | 694 | 2,344 | 1,259 |
| P1 / 4 MiB | 512 | 1,781 | 871 | 688 | 1,809 | 716 |
| P4 / 64 KiB | 8,755 | 1,819 | 970 | 800 | 3,724 | 2,713 |
| P4 / 4 MiB | 515 | 1,782 | 872 | 690 | 1,840 | 748 |
| P6 / 64 KiB | 12,048 | 2,226 | 1,451 | 1,296 | 9,143 | 8,251 |
| P6 / 4 MiB | 561 | 1,795 | 899 | 719 | 2,079 | 1,003 |

With 90% on the capacity pool, A's monthly cost was 39 to 44% of the 30% case (58% for P6 / 64 KiB). At 4 MiB, B was still lower.

The measured propagation waits and attribute handling are in the Hub's records ([S3 Access Points writes read over NFS and SMB](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/s3-access-points-write-read-over-nfs-versions.md), [S3 Files and FSx for ONTAP joined by server-side copy](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/s3-files-and-access-points-bridged-by-copy.md), both in Japanese).

### Break-even map for pattern P4

This is the figure for "[Baseline assumptions and sensitivity](#baseline-assumptions-and-sensitivity)". `tools/build_breakeven_map.py` generates the figure from the model; the text of this subsection is hand-written and sits outside the generated block.

![Two panels for P4, at 64 KiB and 4 MiB. One axis per assumption shows the baseline value, the sourced value, the mechanical search range, and the value at which the lower subtotal changes sides. The values are in the tables in the same section, and each panel has a line of counts of assumptions with sourced points (axis ends and values from 1,000 up to 10,000 are written differently from the tables)](../../../_assets/images/s3burst-s3files-breakeven-map-en@2x.png)

Dark-theme figure: [Break-even map (dark)](../../../_assets/images/s3burst-s3files-breakeven-map-en-dark@2x.png)

- **What the figure is**: for pattern P4 at 64 KiB and 4 MiB, one axis per assumption shows where moving that assumption alone makes the lower of the FSx for ONTAP subtotal and the S3 Files subtotal change sides. It compares two subtotals only, not monthly totals.
- **Where the values come from**: positions and values are generated from `python3 tools/finops_model.py --sensitivity-json`. The same facts are in two tables of the generated section, and `tests/test_breakeven_map.py` fails when the figure and the model disagree.
- **How to read it**: line length does not represent uncertainty. The kind of evidence is told apart by shape. A thick filled bar is a sourced value, a thin short line is a reused or observed value (a point, not a range), an outline-only bar is a range searched mechanically, and a diamond is a value at which the lower side changes.
- **Why P4 is the example**: among the patterns with no writes that are not labeled placeholders, P4 is the only one in the sensitivity set. The set of assumptions that flip the result, and their values, differ by pattern. For the other patterns, see the tables in the generated section.
- **Direction and counts**: the lower side is opposite at 64 KiB and at 4 MiB, but that is the result under the baseline assumptions and can reverse when they change. The figure shows by counts that the S3 Files side has a lower share of assumptions with sourced points (the definition follows note 2 of "[Notes against misreading](#notes-against-misreading)"). The denominator is the number of assumptions tried at that size that moved a P4 subtotal, not the total number of assumptions. A count records whether a sourced point exists and does not express how reliable an assumption is. It covers both continuous assumptions and choices such as the deployment type or a tier. The per-panel counts derive from the same facts as the "range basis" column of the table in "[Subtotals when one assumption moves at a time](#subtotals-when-one-assumption-moves-at-a-time)". The FSx for ONTAP subtotal reads from the file system and includes no S3 Access Points read charge. Among the assumptions drawn as axes, only the FSx for ONTAP side has a sourced range (a bar with two or more sourced points); the S3 Files side has none.
- **Limits of detection**: a change of sides is detected from a sign change between grid points, so two changes inside one interval are not seen. The method is described in "[Assumption values at which the lower subtotal changes sides](#assumption-values-at-which-the-lower-subtotal-changes-sides)". An axis whose right end reads "upper limit of the applicable range" was searched up to the limit where the model holds and shows nothing beyond it.
- **Inputs the figure does not show**: `noncurrent_version_gib` (S3 Files side, added to the subtotal as extra S3 Standard storage) and `snapshot_gib` (FSx for ONTAP side, accepted as input but not put into the formula) are on no axis and in no count. See "[Items not included](#items-not-included)".
- **Regeneration**: when the model's output changes, rewrite the drawio files and the PNGs with `python3 tools/build_breakeven_map.py --export`.
- **Groups and notation**: the groups in the figure (assumptions that move the FSx for ONTAP subtotal, and so on) are decided per size. The "side moved" column of the assumption-list table in the generated section covers both sizes together and equals the union of the per-panel classifications. Some notation differs between the figure and the tables: axis-end labels (a power of two is written `2^k`; any other value uses the fewest digits that return it, and a value that does not return is rounded), values from 1,000 up to 10,000 (integers with a separator in the figure, `e` notation in the tables), and how the exponent of `e` notation is written.

## Cost of S3 Access Point reads with tiering in view

**This section looks at the point where billing changes with the tier (SSD / capacity pool), set
beside how S3 Files is metered.** The estimates above cover the monthly cost of the collect side.
Here a single scenario — "write one file over the S3 API, read it N times over the same S3 API
path" — puts the **items billed per read** side by side for the two approaches. No verdict on which
is faster or cheaper. What is placed side by side is the billed item, the unit, the unit price
(where obtained), and the count in that scenario (where known).

**Fixed cost and usage-based cost do not share a column** (the shared-column rule in AGENTS.md). The
FSx for ONTAP side is dominated by the throughput-capacity and SSD fixed cost; the S3 Files side is
usage-based. So below, only the **per-read usage cost** is placed side by side, and the fixed cost
is stated separately.

### Items billed per read (the object is already written over the S3 API)

Unit prices come from the [price table above](#unit-prices); the retrieval date, Region and
effective date are stated there.

| Approach | Tier the object is on | Items billed on read | Unit price | Count per read |
|---|---|---|---|---|
| FSx for ONTAP S3 AP | **SSD (hot)** | GET via S3 AP | $0.000029 / 1,000 | 1 GET |
| FSx for ONTAP S3 AP | **Capacity pool (cold, Tiering All)** | GET via S3 AP **plus capacity-pool read request** | GET $0.000029 / 1,000, pool read $0.00037 / 1,000 | 1 GET + ? (the billed count per GET is unconfirmed; see below) |
| S3 Files | High-performance storage (below threshold, ingested) | S3 Files data read | $0.04 / GB | min 32 KiB, rounded up to 1 KiB |
| S3 Files | Bucket direct (1 MiB or larger, or not ingested) | S3 GET + 4 KiB metadata read | GET at the Amazon S3 price, metadata read $0.04 / GB | 1 GET + 4 KiB |

**The billed capacity-pool read-request count is left blank.** How many read requests one `GetObject`
generates against the capacity pool depends on the block-level read granularity and is not in the
pricing page. **A guessed number would be quoted, so it stays blank until the billed request count per GET is confirmed.** The "4 MB unit" wording for FabricPool gives a rough bound, but a bound is not a
count.

The measurement was taken, but it produced no count. In the
[S-5 measurement](../../../ja/verification/s3files-throughput-measured.md) (Japanese)
(the section on the capacity-pool read-request count), the volume-level `CapacityPoolReadOperations` was 0 over a window of 33 reads of objects that sat on
the capacity pool. With a numerator of 0, no per-read count can be derived. That volume was created
with tiering NONE and changed to ALL afterwards, and **the relation between the 0 in the cold window
and that path has not been identified.** Because volume-level metrics exist, later measurements can
count the requests without waiting for Cost Explorer to populate.

The CloudWatch operation count and the billed count were reconciled on another day and file system ([reconciliation](../../../ja/verification/fsx-ontap-cpool-read-operations-measured.md) (Japanese); read 2026-11-30, ap-northeast-1, first-generation Single-AZ). Billed capacity-pool read requests carry a baseline of about 5,650 per file system per day, billed on days with no reads. Net of the baseline, the billed increase matched CloudWatch for writes and was about 3% higher for reads (one day, one volume). A cost computed from CloudWatch counts therefore understates the bill by that baseline.

A later measurement did produce the CloudWatch operation count. It read from ALL volumes on two file systems from an EC2 instance inside the VPC
(2026-10-20, ap-northeast-1, ONTAP 9.19.1P3, 128 MBps, parallelism 1; [measurement record](../../../ja/verification/fsx-ontap-cpool-read-operations-measured.md) (Japanese)).
In the four Single-AZ batches that read only the ALL volume (30 objects each), `CapacityPoolReadOperations` was 34.67 to 36.73 per object at 4 MiB,
7.13 and 7.63 at 1 MiB, and 0 at 64 KiB. Of 35 batches, including those that read ALL and SSD alternately, 18 had 0 operations, and the cause was not investigated.
**These are CloudWatch operation counts, not billed requests.** The relation between the two is unconfirmed, so the blank in the table above stays blank and the model keeps one request.

A sibling repository's measurement shows capacity-pool read operations on the first read of volumes created with ALL. On a file system of the same type (another day, other volumes, a Lambda outside a VPC), `CapacityPoolReadOperations` was about 5.4 to 5.6 per object at 1 MiB, 29.8 to 33.2 at 5 MiB, and 0 at 64 KiB ([capacity pool reads per invocation](https://github.com/Yoshiki0705/FSx-for-ONTAP-Observability-integrations/blob/main/docs/en/s3ap-throughput-benchmark.md#capacity-pool-reads-per-invocation-derived)). **These are CloudWatch operation counts, not billed requests**, and the relation between the two is unconfirmed in that record as well. The blank in the table above therefore stays blank.

### Items billed for storage (the fixed-cost side, monthly)

| Approach | Storage item | Unit price |
|---|---|---|
| FSx for ONTAP S3 AP (the part on SSD) | SSD storage Single-AZ | $0.15 / GB-Mo |
| FSx for ONTAP S3 AP (the part on capacity pool) | Capacity pool storage Single-AZ | $0.0238 / GB-Mo |
| FSx for ONTAP S3 AP (bandwidth fixed cost) | Throughput capacity Single-AZ gen 1 | $0.906 / MBps-Mo (min 128 MBps) |
| S3 Files (source of truth) | S3 Standard | $0.025 / GB-Mo (first 50 TiB) |
| S3 Files (active set only) | High-performance storage | $0.36 / GB-Mo (min billed 10 KiB, expires at 30 days by default) |

**The asymmetry lines up directly.** FSx for ONTAP carries the SSD and throughput-capacity fixed
cost, and the tiered part moves to the capacity pool (cheaper than S3 Standard). S3 Files adds the
active-set high-performance storage (14.4x S3 Standard) on top of the S3 Standard source of truth.
**Which is cheaper depends on the active ratio and the tiering ratio, and cannot be stated from unit
prices alone.**

### Why Tiering All bills on both

The Observability-side user's point — "with Tiering All, both the S3 request charge and the capacity
pool read-request charge apply" — matches the pricing page (S3 requests and Capacity pool usage are
separate items). **As billing items, both the GET via S3 AP ($0.000029 / 1,000) and the
capacity-pool read that fetches the cold block ($0.00037 / 1,000) can apply** (documented). When the
capacity-pool read actually occurs is not settled: it occurs in some cases and not in others, and the cause is not identified
(it was 0 in the S-5 cold window; in the 2026-10-20 measurement, 17 of 35 batches had one or more and 18 had none).
The billed count is not produced, so the total per read cannot be written yet.

### How to choose (within this section)

- **Reading only the working set resident on SSD** generates no capacity-pool read; only the GET via
  S3 AP applies ($0.000029 / 1,000, 1/12.76 of the S3-bucket price).
- Reading objects placed on the capacity pool under Tiering All: whether a capacity-pool read is
  incurred has not been settled by this repository's measurement. In S-5 (a volume created with
  NONE and changed to ALL), `CapacityPoolReadOperations` was 0 over 33 reads in the cold window. In the 2026-10-20 measurement from an EC2 instance inside the VPC,
  four batches that read only ALL at 4 MiB had 34.67 to 36.73 operations per object, while 18 of 35 batches, including those that read ALL and SSD alternately, had 0. In a
  sibling repository's measurement, six of eight volumes created with ALL and written directly had
  capacity-pool reads on the first read, and two (DIR, in two experiments) had none; five volumes changed from
  NONE to ALL had none for up to 60 minutes (one file system, one day;
  [what the numbers support](https://github.com/Yoshiki0705/FSx-for-ONTAP-Observability-integrations/blob/main/docs/en/s3ap-throughput-benchmark.md#what-the-tiering-path-numbers-support-and-what-they-do-not)). The write path is not sufficient, and neither a cause nor a
  mechanism is identified. The re-reads of the volume that did have reads (K1) caused 9 operations at about
  3 minutes and none from about 8.4 minutes on. Whether this can dominate the usage cost of read-heavy
  workloads is to be judged once the relation to billed requests is settled. This document does not say
  that a capacity-pool read is incurred on every read.
- **S3 Files drops reads of 1 MiB or larger to bucket-direct**, so for large objects neither the
  high-performance storage nor its read charge applies — only the S3 GET. Small objects land on
  high-performance storage and incur the data-read charge ($0.04 / GB, min 32 KiB).
- The condition for not choosing this architecture (S3 AP + FlexCache) at the same granularity: if
  the consuming side is satisfied by the S3 API and needs no file protocol, there is no reason to
  carry the FSx for ONTAP fixed cost. Back to the [how-to-choose](#the-conclusion) table.

### Stage of this section

| Item | Stage |
|---|---|
| Unit prices and billing model for SSD / capacity pool / S3 Files | documented (unit prices with the retrieval and effective dates in the [price table](#unit-prices)) |
| That the S3 GET and the capacity-pool read can both appear as billing items under Tiering All | documented (the pricing page's item structure) |
| How many capacity-pool reads one `GetObject` generates, as billed | unconfirmed (S-5 had `CapacityPoolReadOperations` at 0 in the cold window, so no count came out. 2026-10-10, one run. A later measurement produced the CloudWatch operation count, but its relation to billed requests is unconfirmed. [operation-count record](../../../ja/verification/fsx-ontap-cpool-read-operations-measured.md) (Japanese). S-5: [measured record](../../../ja/verification/s3files-throughput-measured.md) (Japanese)) |
| That `CapacityPoolReadOperations` is 34.67 to 36.73 for one 4 MiB `GetObject` when only the ALL volume is read | verified (one Single-AZ file system, one day, four batches of 30 objects. 2026-10-20, ONTAP 9.19.1P3, 128 MBps, EC2 inside the VPC, parallelism 1. [operation-count record](../../../ja/verification/fsx-ontap-cpool-read-operations-measured.md) (Japanese). A CloudWatch operation count, not a billed count. Of 35 batches, including those that read ALL and SSD alternately, 18 had 0, and the cause is unconfirmed) |
| Capacity-pool reads occur on the first read of some volumes created with ALL and not of others; on volumes changed from NONE to ALL they did not occur for up to 60 minutes | verified (a sibling repository's measurement; one file system, one day, thirteen volumes) ([evidence tiers](https://github.com/Yoshiki0705/FSx-for-ONTAP-Observability-integrations/blob/main/docs/en/s3ap-throughput-benchmark.md#evidence-tiers-of-the-tiering-path-statements). Six directly written volumes with reads, two directly written without, five switched without. CloudWatch operation counts, not billed requests. Neither the write path, the elapsed time, nor the other volumes' reads is shown to be the cause) |
| p50 measured in S-5 (SSD side 46.5 / 58.6 / 116.0 ms; after the change to ALL 56.4 / 74.0 / 121.3 ms; 64 KiB / 1 MiB / 5 MiB) | verified (one sample) (2026-10-10; local measurement with the internet round trip included. [measured record](../../../ja/verification/s3files-throughput-measured.md) (Japanese). The SSD side is 166-407 requests, the ALL side n=10. Not interleaved; the cold-side script and the raw samples were not kept) |
| That "cold is 5-15 ms slower than SSD" can be read as a delay from reading the capacity pool | unverified (the reads did not reach the capacity pool: `CapacityPoolReadOperations` was 0 in the cold window. The 5 MiB difference of +5.3 ms is smaller than the 9.0 ms p50-to-p90 spread on the SSD side, so it is not distinguishable even within the one run) |
| The ALL − SSD difference for 4 MiB reads that reached the capacity pool, from an EC2 instance inside the VPC | verified (+110.4 ms on the Multi-AZ gen 1 preferred AZ, one file system, one day, four batches of 30 pairs; +122.4 ms in one Single-AZ batch that reached it. 2026-10-20, ONTAP 9.19.1P3, 128 MBps, parallelism 1. [latency record](../../../ja/verification/fsx-ontap-tier-latency-in-vpc-measured.md) (Japanese). The conditions differ from the S-5 +5.3 to +15.4 ms, so it does not replace that value. The difference in batches with 0 operations is not a capacity-pool delay. Clients on premises were not measured) |

## Value that does not appear in the cost, and its reverse

A FinOps decision does not close on the invoice alone. If the same figure buys different things, the
figure is not enough to compare on. What is gained and what is given up for it are laid out at the
same granularity.

| Gained | What it is | How it bears on cost |
|---|---|---|
| Freshness | Data is on the volume at the moment it is written. There is no structure in which a sync job's interval becomes the delay | Does not show in the figures. Where freshness is a requirement, the alternative has to shorten its interval, and transfer and requests rise by that much |
| A single source of truth | The same bytes are not held in two places. A deletion happens once | Double capacity disappears. So does the structure in which a divergence keeps widening |
| A consolidated write path | Writes are consolidated onto the S3 Access Point on the origin. Authorization takes the form of both the S3 AP side and the ONTAP side having to allow it | Effort in review cycles. Does not appear on the invoice. **What the audit log records is the identity fixed on the access point, not the calling IAM principal.** If per-principal tracing is a requirement, budget for splitting access points or for correlating with AWS CloudTrail |
| Fewer things to operate | Detecting sync failures, re-running partial ones, and confirming that renames and deletes propagated leave routine operations | Does not appear on the invoice. Human cost, and the cost of judgement during an incident |
| ONTAP's data management features reach data as soon as it is collected | Collected data can be protected with Snapshot as it is, cloned for verification with FlexClone, and replicated with SnapMirror | No additional licence. Building the equivalent out of S3 mechanisms lands on other billed items |
| A verification copy costs no capacity and is still readable over S3 | A file-granularity clone appears as a new key on the same access point; a volume-granularity clone can carry its own access point and its own policy. **Both share blocks** (measured: logical 1,350,942,720 B against physical 277,200,896 B) | No capacity provisioned per duplicate. The same thing on S3 charges storage for every duplicate plus the copy requests. Detail in [FlexClone is a third efficiency mechanism](#flexclone-is-a-third-efficiency-mechanism) |
| A duplicate can be given its own authorization boundary | A volume-granularity clone takes a separate access point, so its identity and policy are separate from the parent's. A write to the clone does not appear on the parent (measured) | Does not appear on the invoice. Building the same separation on S3 means copying the bytes into another bucket or prefix |
| Less carried to the distribution side | FlexCache pulls only the blocks requested from the origin. All of the data is not placed at the site | Roughly a tenth of the origin in SSD is enough on the distribution side. The difference from a full copy is in the distribution table under [estimates](#estimates) |

| Given up | What it is |
|---|---|
| S3-specific features | Event notifications, lifecycle and versioning are out of scope. Design a substitute with polling or the ONTAP native audit log. **FPolicy is not a substitute** — writes through the access point raise no notification (measured 2026-08-26) |
| Freedom in a flat namespace | Object names are constrained. Not suited to a workload that leans on names which are not NAS-friendly |
| Elastic bandwidth | Throughput capacity is chosen in advance. It does not stretch with demand the way S3 does |
| A choice of storage classes | There is no model that cuts the storage rate steeply in exchange for a retrieval charge. The one tier available is the capacity pool |
| Object access on the distribution side | The cache side does not offer the S3 API |
| Tiering on the cache side | A cache volume cannot be tiered. A working set that grows becomes SSD cost directly |
| Locality of a cache miss | A miss goes back to the origin, consuming its throughput and, across an AZ or Region, transfer charges |

None of the first four rows appears on an invoice. Compared on cost alone, a workload handling large
objects infrequently shows little difference. In that case the basis for choosing is in reading the
second table against the first.

## Specifications that decide whether S3 Files fits

Some workloads in the estimates above come out cheaper on S3 Files. Choosing on the figure alone
would be a mistake, so the specification constraints that do not appear in the cost are collected
here. All of it is what the AWS documentation states, not measured in this architecture.

### Supported protocols and versions side by side

In a design that delivers files, the NFS version the consumers can speak decides the options. The
three options cover different ranges.

| Option | Protocols supported | Source |
|---|---|---|
| FSx for ONTAP (origin / cache) | NFS v3, v4.0, v4.1, v4.2 and SMB. NVMe and iSCSI are available too | [How FSx for ONTAP works](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/how-it-works-fsx-ontap.html) |
| S3 Files | NFSv4.1 and NFSv4.2. **NFSv3 and SMB are out of scope** | [Unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html) |
| Amazon EFS (what S3 Files is built on) | NFSv4.0 and NFSv4.1 | [What is EFS](https://docs.aws.amazon.com/efs/latest/ug/whatisefs.html) |

S3 Files is built on EFS, and the supported versions do not match. EFS's v4.0 is out of scope, and
v4.2 is in instead. A shared foundation is not grounds for inferring a version; check each in its own
documentation.

Where there is equipment fixed on NFSv3, that difference narrows the options as it stands. The same
holds for a stage of the pipeline that uses SMB: everything other than FSx for ONTAP drops out.

### The protocol and what it assumes of the consumers

| Item | What it is | Source |
|---|---|---|
| Protocols supported | NFSv4.1 and NFSv4.2. **NFSv3 and SMB are out of scope** | [Unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html) |
| Locking | Advisory throughout. Mandatory locking and deny share are not supported | Same |
| NFS ACLs | Not supported. POSIX permission bits are | Same |
| Kerberos | Not supported. Authentication that assumes AD integration cannot be brought over | Same |
| `nconnect` | Not supported. Multiple connections cannot be tuned through a mount option | Same |
| How to mount | On EC2 the mount helper (`amazon-efs-utils`) is required, and it is mounted with the `s3files` type | [Mounting instructions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-mounting.html) |
| Supported compute | EC2, Lambda, EKS, ECS | [S3 Files overview](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files.html) |
| VPC | One VPC per file system, one mount target per AZ | [Unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html) |

SMB and NFSv3 being out of scope bears directly on the situation this architecture is for. An
existing Windows stage, or equipment fixed on NFSv3, cannot be a consumer.

### Synchronisation delay

| Direction | Behaviour | Source |
|---|---|---|
| Bucket to file system | S3 event notifications are watched and changes appear **usually within seconds**. That applies only to files whose data is currently on high-performance storage; a file evicted by expiry is not updated until it is next accessed | [How synchronisation works](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-synchronization.html) |
| File system to bucket | After writes stop, it waits **about 60 seconds** and exports in a batch | [Performance specifications](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-performance.html) |

The 60 seconds on the export side is not a wait but a period of **write inactivity**. In the
documentation's example, an application appending every 30 seconds for five minutes has its export
begin in the sixth minute. Nothing reaches the bucket while the appends continue. For a file written
without a break, such as a log, freshness as seen from the S3 API lags by that much.

Where collection happens over the S3 API and the consumers only read, the seconds on the import side
are what matter. Design the consumers to write back and the 60 seconds on the export side becomes
the freshness downstream.

| Synchronisation rate limit | Value | Source |
|---|---|---|
| Import | 2,400 objects/second and 700 MB/second per file system | [Performance specifications](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-performance.html) |
| Export | 800 files/second and 2,700 MB/second per file system | Same |

Changes beyond the synchronisation rate are queued and processed in order. A rising `PendingExports`
is what indicates that state ([best practices](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-best-practices.html)).

### What is counted

The S3 Files figure can look like storage and nothing else, so the line items are made explicit. With
large objects **the request count is low enough not to show in the figure**, but it is counted.

| Item | Files at or below the threshold | Files above the threshold |
|---|---|---|
| S3 Standard storage (the authoritative copy stays in the bucket) | Counted | Counted |
| S3 PUT (collection) | Counted | Counted |
| S3 GET | Counted. The first read is streamed from the bucket, and that is what triggers the import | Counted. Every read is a stream from the bucket |
| S3 Files high-performance storage | Counted, for the active share only | Does not arise. The data is not held there |
| S3 Files write | Counted: the import (data plus metadata) | Counted: metadata only |
| S3 Files read | Counted: reads after import, plus metadata | Counted: metadata only |

A read of 1 MiB or more is streamed straight from the bucket even when the data is on
high-performance storage, and no file system data charge arises ([how metering works](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-metering.html)).
That specification is why the large-object estimates lean towards storage.

**Some things are not counted**, so do not use these figures as an estimate as they stand.

| Not counted | What it is |
|---|---|
| Metadata storage | File metadata is held on high-performance storage and is not removed when the data expires ([how synchronisation works](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-synchronization.html)). It accumulates in proportion to object count. At 4 KiB each, 300 million files is about 1,144 GiB, or about 2,861 GiB if the 10 KiB minimum billable size applies. Which basis is billed is not stated in the documentation, so the item is named without asserting a figure |
| Non-current version storage | S3 versioning is mandatory, so these accumulate. Expiring them through lifecycle has to be designed separately |
| Splitting of large reads | Where one read is split into several GETs internally, the GET count is higher than estimated. The granularity of the split is not documented |
| Cross-Region data transfer | A single Region is assumed |

### Consistency and conflicts

| Item | What it is | Source |
|---|---|---|
| Which side wins | The bucket is authoritative. If the file system side and the bucket side change the same file at once, the file system's copy is moved to a lost and found directory | [Best practices](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-best-practices.html) |
| Recommendation | Fix the write path to either the file system or the bucket, not both | Same |
| Versioning | **S3 versioning is mandatory** on the linked bucket. A change on the file system side is written as a new version | [How synchronisation works](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-synchronization.html) |

Versioning being mandatory bears on cost. Storage for non-current versions accumulates, so expiring
them through lifecycle has to be designed. `chmod` and `chown` create a new version too. The estimates
above do not include this.

### Namespace and structural constraints

This overlaps with what the architecture's [S3 AP design guide](../limits/s3ap-design-guide.md)
covers.

| Item | Value | Source |
|---|---|---|
| Path components | Directory and file names up to 255 bytes | [Unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html) |
| Object keys | Beyond 1,024 bytes in total, the object cannot be exported | Same |
| Keys that cannot be POSIX | `foo//bar`, `foo/./bar`, `foo/../bar`, and keys containing a null byte are inaccessible | Same |
| Hard links | Not supported | Same |
| Directory depth | Up to 1,000 levels | Same |
| Rename and move | S3 has no rename, so every object under the prefix is copied and deleted. Renaming a directory of 100,000 files takes minutes to reach the bucket | [How synchronisation works](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-synchronization.html) |
| Large prefixes | Naming a prefix large enough for a rename to take up to four hours (about 12 million objects) is an error. `--AcceptBucketWarning` overrides it | Same |

Laying a large number of objects flat in one folder makes renames and the first listing heavy. This is
the same consideration as making the entry point an S3 AP: either choice needs a directory design.

### The relationship to storage classes

| Item | What it is | Source |
|---|---|---|
| The archive classes | Objects in S3 Glacier Flexible Retrieval, S3 Glacier Deep Archive, and the archive and deep archive tiers of Intelligent-Tiering **cannot be read from the file system**. They have to be restored over the S3 API first | [Unsupported features and quotas](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html) |
| S3 ACLs | Changes made on the file system side are not preserved | Same |

Not being able to read the archive classes bears on how much freedom the cost design has. Drop a tier
to the archive classes to cut the storage rate and it can no longer be read as a file. With S3 Files
as the delivery path, data that has to be readable as a file stays in the Standard classes.

### The corresponding constraints on this architecture

So that the comparison is not written strictly on one side only, this architecture's constraints are
listed at the same granularity.

| Item | What it is |
|---|---|
| Operations supported by the collect layer | Not all of S3. Event notifications, lifecycle and versioning are out of scope ([limits](../limits/s3-access-point.md)) |
| Writing on the serve layer | A cache is writable. The default write-around responds after the origin has committed, so its latency is high. Write-back is asynchronous and fast, with the conditions above attached |
| Tiering on the serve layer | A cache volume cannot be tiered |
| Object access on the serve layer | The cache side does not offer the S3 API |
| Version assumed by the collect layer | ONTAP 9.17.1 or later |
| Fixed cost | The throughput capacity and SSD floor, every month |

## Writing on the distribution side — the two FlexCache modes

A cache volume is not read-only; it can be written to. There are two modes, and freshness and latency
come out differently under the default and the alternative.

| Mode | Behaviour | Source |
|---|---|---|
| write-around (default) | The write is forwarded from the cache to the origin. The client is not answered until the origin has committed it to storage and replied. It crosses the network both ways, so its latency is higher than write-back | [Replication with FlexCache](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html) |
| write-back (ONTAP 9.15.1 and later) | The write is committed on the cache side and answered immediately, and written to the origin **asynchronously**. Writes run at close to local speed | Same |

The AWS documentation points to write-back for write-heavy workloads that need low latency, and to
write-around for read-heavy workloads that are not latency-sensitive, or where there are more than
ten origin volumes. Specify `-is-writeback-enabled true` at creation, or change it later with
`volume flexcache config modify -is-writeback-enabled` (advanced privilege required)
([creating a FlexCache](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/create-flexcache.html)).

On freshness, it is the property of the default write-around that matters. Because it answers only
after the origin has committed, **there is no window in which a write on the cache side is absent
from the origin**. It is not a structure that waits for an asynchronous batch, so nothing lags as
seen from the source of truth. It is a design that takes freshness in exchange for latency.

### Conditions attached to write-back

Enabling it adds conditions. They are design constraints rather than cost, so they are collected
here.

| Item | What it is | Source |
|---|---|---|
| ONTAP version | Available from 9.15.1, but 9.17.1P1 carries important improvements and is strongly recommended on both the origin and the cache. 9.15.1 is not recommended for production | [Write-back guidelines](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-guidelines.html) |
| Configuration | A single constituent for the whole cache volume is recommended. Multiple constituents invite unintended evictions | Same |
| The verified range | Tested with files under 100 GB and a WAN round trip between cache and origin within 200 ms | Same |
| Rename | Renaming a file evicts it from the cache. No other operation can proceed until the dirty data has drained to the origin | Same |
| Attributes that can be changed | The cache side can set timestamps, mode bits, NT ACLs, owner, group and size. Anything else is forwarded to the origin and can cause an eviction | Same |
| Snapshots on the origin | Taking a snapshot on the origin reclaims outstanding dirty data from every associated write-back cache. Heavy writing means several retries | Same |
| SMB | On a write-back-enabled cache, SMB opportunistic locks (oplocks) for writing are not supported | Same |
| Free space on the origin | At 20% or less free on the origin volume it switches to write-around automatically. The threshold is evaluated against both the origin's reported figure and the aggregate's physical free space, so an over-provisioned configuration switches earlier than expected | Same |
| Network | A narrow or lossy inter-cluster network affects write-back performance strongly | Same |
| Resources on the origin | 128 GB of RAM and 20 or more CPUs per origin node are strongly recommended. For a scale-up FSx for ONTAP configuration, 1,024 GiB or more of SSD is cited as the reference point | [TCO case study](https://aws.amazon.com/blogs/storage/how-a-customer-reduced-storage-tco-by-28-with-amazon-fsx-for-netapp-ontap/) <!-- allow:neutrality the source URL and the article's own title, not how the reader is addressed --> |
| Licence | FlexCache needs no additional licence, write-back included | Same |
| Peering | Inter-cluster peering between origin and cache, and SVM peering with the FlexCache option, are required | Same |

This architecture collects into the origin over an S3 AP and describes the distribution side as
read-heavy, not because a cache cannot be written to, but because that avoids carrying the conditions
above. Where the distribution side genuinely has heavy writes, write-back is an option. In that case,
include the version requirement and the origin-side resources in the estimate.

## The effect on surrounding workloads

Adding an entry point for collection affects the existing NFS and SMB workloads. Cost moves in order
to absorb that effect, so looking at the request rate alone leads to the wrong decision.

| Effect | What it is | How it shows in cost |
|---|---|---|
| Shared throughput capacity | S3 AP requests and NFS / SMB traffic both come out of the same file system's throughput capacity | Running short of headroom means one step up. From 128 to 256 MBps on Single-AZ first generation is +$115.97 a month |
| Too much concurrency | Measured in a sister repository: against a 128 MBps file system, concurrency 25 gave a P99 of 894 ms and concurrency 50 stretched to 1,703 ms | The latency reaches the file clients on the same file system too. Trying to solve it by raising concurrency works in the wrong direction |
| Shared IOPS | 3 IOPS per GiB of SSD is included. Collection that writes many small objects consumes IOPS | Beyond what is included, additional IOPS are charged |
| Tiering against reads | Capacity pool read requests cost more per request than a GET through an S3 AP | Tiering aggressively to cut storage gives it back on the request side for data that is read often |
| The cost of the distribution side (FlexCache) | A cache is another file system, or another platform. It cannot be tiered, so all of it is SSD | Inside AWS that is one more floor. With a small origin the cache sits at the 1 TiB SSD floor. On premises it becomes that platform's cost |
| Cache misses return to the origin | A read of a block not in the cache goes to the origin | It consumes the origin's throughput. A cache too small for the working set raises the miss rate, which leads to reinforcing the origin |
| Backup capacity | More collected means more to back up | GB-Mo of backup storage rises with it |
| Snapshots | Frequent writes and deletes increase the blocks a snapshot holds | SSD consumption rises, which feeds back into how much SSD is provisioned |

The first two rows matter most in practice. Adding collection degrades latency on the distribution
side, and stepping throughput up to deal with it can cancel out the difference won on request rates.
In a design that puts collection and distribution on the same file system, put throughput headroom in
the estimate as a cost item from the start.

## Licensing

| Item | How it works | Source |
|---|---|---|
| ONTAP's data management features | FlexCache, SnapMirror, Snapshot, FlexClone, deduplication and compression are included in the FSx for ONTAP price. There is no separate licence to procure | For FlexCache, the AWS Storage Blog states "included with your ONTAP purchase ... No extra license is required" ([source](https://aws.amazon.com/blogs/storage/how-a-customer-reduced-storage-tco-by-28-with-amazon-fsx-for-netapp-ontap/)) <!-- allow:neutrality the source URL and the article's own title, not how the reader is addressed --> |
| SnapLock | A separate licence item. The AWS Storage Blog lists the cost components as "SSD storage, SSD IOPS, Capacity Pool usage, throughput capacity, backups, and SnapLock licensing", and SnapLock usage appears in the billing report in GB-Month | [Sizing](https://aws.amazon.com/blogs/storage/how-to-size-an-amazon-fsx-for-netapp-ontap-file-system/) and [the billing report](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/FSxONTAP-Billing.html) |
| The S3 AP itself | There is no per-access-point hourly charge. What is charged is requests and data transfer | [FSx for ONTAP pricing](https://aws.amazon.com/fsx/netapp-ontap/pricing/) |
| Where the distribution side is not FSx for ONTAP | Placing a cache on on-premises ONTAP or similar adds that platform's licensing and maintenance | [Portability](../../portability.md) |

Where compliance retention is a requirement, estimate SnapLock as a separate item. The estimates
above do not include it. The Tokyo rate could not be read from the Price List API, so the item is
named without a figure.

Where the fixed cost sits differs by approach. In an approach with a gateway or FUSE in the path, the
software licence and a permanently running instance are the permanent cost. Here, committing
throughput capacity in advance plays the same role. Neither is an approach without a fixed cost; they
differ in where it sits.

## Making the cost visible

The usage types to follow in Cost Explorer. The prefix is `APN1-` for the Tokyo Region and differs
elsewhere.

| What you want to see | Service | Usage type |
|---|---|---|
| SSD storage (Single-AZ first generation) | FSx for ONTAP | `APN1-Storage.SAZ_2N:SSD` |
| SSD storage (Single-AZ second generation) | FSx for ONTAP | `APN1-Storage.SAZ_2N2:SSD` |
| SSD storage (Multi-AZ first / second generation) | FSx for ONTAP | `APN1-Storage.MAZ:SSD` / `APN1-Storage.MAZ2:SSD` |
| Throughput capacity (Single-AZ first / second generation) | FSx for ONTAP | `APN1-ThroughputCapacity.SAZ_2N` / `APN1-ThroughputCapacity.SAZ_2N2` |
| Additional SSD IOPS (Single-AZ first generation) | FSx for ONTAP | `APN1-ProvisionedSSDIOPS.SAZ_2N` |
| Capacity pool storage | FSx for ONTAP | `APN1-Storage.SAZ_2N:CPoolStd` |
| Capacity pool reads / writes | FSx for ONTAP | `APN1-Requests.SAZ_2N:CPoolStdRd` / `APN1-Requests.SAZ_2N:CPoolStdWr` |
| Backup | FSx for ONTAP | `APN1-BackupUsage` |
| **PUT / COPY / POST / LIST through an S3 AP** | **S3** | `APN1-Requests-FSXONTAP-Tier1` |
| **GET and all other requests through an S3 AP** | **S3** | `APN1-Requests-FSXONTAP-Tier2` |

The two bold rows need attention. Requests through an S3 AP are destined for an FSx for ONTAP volume
and yet are **billed as Amazon S3**. A report narrowed to FSx for ONTAP alone loses the cost of the
collection path entirely. To follow what collection costs, put the FSx for ONTAP usage types and the
S3-side usage types containing `FSXONTAP` in the same report.

## Levers for reducing cost

| Lever | When it works | Side effect |
|---|---|---|
| Batch into larger objects | Request charges exceed storage charges | It stops matching the consumers' read unit. Too coarse and refetching rises |
| Lower the tiering threshold | A large share of the data is read rarely | Capacity pool read requests rise. Counterproductive for data that is read often |
| Right-size throughput from measurement | It is over-provisioned | It falls in steps, and cutting too far affects the existing NFS / SMB |
| Enable storage efficiency | Data that compresses or deduplicates | No effect on already-compressed material |
| Shorten the retention period | There is room in the retention requirement | It can conflict with audit requirements |
| Choose Single-AZ | A single AZ satisfies the availability requirement | It stops on an AZ failure. DR has to be designed separately, and access from outside the preferred AZ carries transfer charges |
| Choose the first generation | You have no use for the second generation's ceilings | The deployment type cannot be changed, so needing the ceilings later means migration work |
| Move collection onto an S3 AP and fold the sync job away | A sync job is part of routine operations | If S3-specific features were in use, a substitute is required |
| Size the cache to the working set | The distribution side does not need all of the data | Too small raises the miss rate and consumes the origin's throughput |
| Make the cache side Single-AZ | The cache can be rebuilt from the origin | Distribution stops while it is rebuilt. Have a recovery procedure ready |
| Do not back up the cache side | The cache is not the source of truth | It assumes the origin's backup design |

The last lever also has a part that does not appear in the cost. Monitoring sync jobs, re-running
partial failures, and confirming that deletions propagated leave the list of operational items. That
part does not appear on the invoice, and the invoice is not all that FinOps covers.

## When this architecture does not suit on cost

| Condition | Why |
|---|---|
| Large average object size, few requests | The difference in request rates does not bite. The cost difference is small and the basis for choosing moves to operations |
| The S3 API is enough for the consumers | There is no reason to carry the FSx for ONTAP floor |
| Mostly long-term retention, rarely read | The Glacier storage rate and retrieval charge model can fit better. If the data is already in FSx for ONTAP, first check whether the capacity pool is enough |
| The data volume is small | The monthly floor cannot be recovered |
| S3-specific features are needed | Event notifications, lifecycle and versioning are out of scope ([limits](../limits/s3-access-point.md)) |
| The S3 API is needed on the distribution side | This architecture does not offer it ([comparison with the alternatives](alternatives.md)) |
| The consumers are limited to Linux compute in AWS and read large objects | S3 Files comes out cheaper: there is no floor, and above-threshold files are streamed straight from the bucket |

## Assumptions and limits

| Item | What it is |
|---|---|
| Scope of the unit prices | Tokyo Region, on demand, excluding tax. Savings Plans, private pricing and the free tier are not included |
| Where the unit prices come from | The AWS Price List API. The date applicability starts is the `effective` column of the unit price table |
| Usage | All assumed. Estimates, not measurements |
| Storage efficiency | The SSD tier uses AWS's published per-workload figures. The capacity pool tier is assumed to be 50% of the SSD tier, which is not a sourced value ([how storage efficiency is handled](#how-storage-efficiency-is-handled)) |
| Cache ratio | Assumed as a share of the origin's logical data. The default is 10%, matching the lower bound of NetApp's sizing guidance and the default at creation. 20% is shown alongside for comparison |
| The S3 Files threshold and expiry | The defaults are assumed (128 KiB, 30 days). Both are configurable and both move cost and latency |
| S3 Files versioning | Mandatory, but storage for non-current versions is not included in the estimates |
| S3 Files metadata storage | It remains on high-performance storage, but the billing basis is not stated in the documentation, so it is not included in the estimates. It is not negligible where the object count is high |
| Whether S3 Files is available | Judged per workload, on whether the consumers are Linux compute in AWS that can have the mount helper installed |
| The cache's availability configuration | Single-AZ is assumed, on the premise that a cache can be rebuilt from the origin |
| Not included in the estimates | SnapLock, additional SSD IOPS, snapshot reserve, cross-Region data transfer, Direct Connect port charges, and on-premises equipment and licences |
| Data transfer | Included in the read-side estimates. The rate is the tiered internet rate, or flat for Direct Connect. On-premises circuit costs are not included |
| The cache refetch rate | Assumed as a share of the working set. Treated as a plausible range for read-heavy reference workloads, but not measured on real equipment. The actual value is set by change frequency and the eviction configuration |
| The working set share | Assumed at a tenth of the whole dataset. Likewise treated as a plausible range rather than measured. The larger this share, the less a cache is worth and the smaller the gap to a full copy |
| The latency figures | Measured in the sister repository [FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns). They change with the environment |
| Recalculating | `make finops-write` (`python3 tools/finops_model.py --write`) |

Unit prices change. Before using the figures in this document as an estimate, check what is currently
assumed with `python3 tools/finops_model.py --show-prices` and compare it against the Price List API.

## Related documents

| Document | What it covers |
|---|---|
| [Comparison with the alternatives](alternatives.md) | Comparison on axes other than cost, and what each costs you |
| [How to choose](../decision-trees/choosing-this-architecture.md) | A flowchart for the adoption decision |
| [Limits — the collect layer](../limits/s3-access-point.md) | Size and naming limits, and what is out of scope |
| [S3 AP design guide](../limits/s3ap-design-guide.md) | Concurrency design, directory design |
| [The shape of the architecture](../../architecture.md) | What this architecture solves and does not solve |
| [Verification status](../../verification-status.md) | The definition of each stage and the current state |

---
<!-- lang-switcher:start -->
🌐 [日本語](../../../ja/reference/comparison/finops-s3-vs-s3ap.md) | [English](finops-s3-vs-s3ap.md) | [🏠 Repository home](../../README.md)
<!-- lang-switcher:end -->
