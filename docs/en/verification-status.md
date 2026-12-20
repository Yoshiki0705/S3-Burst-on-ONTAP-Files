# Verification status — separating verified from unverified

<!-- lang-switcher:start -->
🌐 [日本語](../ja/verification-status.md) | [English](verification-status.md) | [🏠 Repository home](README.md)
<!-- lang-switcher:end -->

Japanese is the authoritative version of this repository for technical accuracy; report any
discrepancy you find here.

This repository is public. So that an unverified item is never read as a guarantee of behaviour, the
stage is stated explicitly and nothing unverified is written in the assertive form.

| Stage | Meaning |
|---|---|
| verified | Reproduced in a real environment. The environment (ONTAP version, Region, configuration) is stated alongside |
| documented | Stated in AWS or vendor documentation. Not confirmed against real hardware |
| unverified | Not confirmed. Either documented but not followed through on hardware, or not documented at all |
| unconfirmed | No statement found in public documentation. This is not the same as "cannot be done" |

"The documentation says so" and "it works" are different claims. Do not cite the first as the second.

## Pages to open before recording something as unconfirmed

**This verdict has been wrong twice, both times because the search stopped at one page.**

| Verdict | Where it was actually stated | Why the search stopped |
|---|---|---|
| Whether a FlexCache cache volume can be tiered (2026-09-06) | [Supported and unsupported features for ONTAP FlexCache volumes](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html) | Search terms were refined, the sizing and overview pages that came back were read, and that was that. **The feature-support page was never opened** |
| Whether the S3 access point object size limit still read in GB (2026-09-11) | The Limitations section of [Access point compatibility](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html) | A page named `restrictions-limitations` seemed like where limits would be, and its absence there ended the search. **A page name was treated as a table of contents** |

**Same shape both times: one page not having it was taken as evidence that nothing did.**

Before recording a capability, a limit or a support question as unconfirmed, open all of the
following. **Keep going after the first hit** — the size limit was on the API page while the
restrictions page carried three different limits.

| Kind | Examples |
|---|---|
| Feature support | `supported-unsupported-features`, `... compatibility` |
| API / operation support | `... object-api-support`. **Read past the table into the Limitations section** |
| Restrictions and quotas | `restrictions-limitations`, `limits`, `quotas` |
| Task pages | `using-...`, `managing-...`. A constraint is sometimes only in a note inside a procedure |
| Teardown | A separate page from creation. Reversibility is documented nowhere else |

**And when writing "not found", name the pages that were opened.** If they cannot be named, it was
recall rather than research.

> **A vendor saying a documentation fix has been submitted is not publication; carry it as
> unreflected.** But **check again later.** On 2026-09-11 the GiB wording an article had described as
> "being corrected" had in fact landed. Carrying something as unreflected is not the same as stopping
> checking.

## The scope of the central claim

The central claim of this architecture is when an object written to the origin through the S3 Access
Point becomes readable over NFS / SMB on a FlexCache cache volume. **The verified scope and the
unverified scope are stated separately.**

| Scope | Stage |
|---|---|
| Cache on **FSx for ONTAP** (same Region, VPC peering), NFSv3, UNIX, 64 B, `actimeo=0` | **verified** (2026-08-09, ap-northeast-1, ONTAP 9.18.1P3D1 on both clusters, n=30). Across three measurements p50 ranges from 7 to 14 ms; the representative figure is 8 ms |
| The same conditions over SMB (AWS Managed AD joined, `cache=none`) | **verified** (2026-08-10, same environment, n=30) |
| Cache on **on-premises ONTAP** (this architecture's main path) | **unverified**. Present in AWS's supported configurations, not followed through on hardware (real-environment re-verification tracked in [Issue #244](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/244)) |
| A remote site or a high-latency path | Between two FSx for ONTAP file systems across Regions, **read throughput only is verified** ([measurement record](../ja/verification/throughput-iops-concurrency.md) (Japanese), inter-Region FlexCache section. 2026-09-01, origin in ap-northeast-1, cache in ap-northeast-3, measured round trip 9.7 ms). **The time until an object written through S3 Access Points becomes readable from the cache over that path is unverified**; the 8 ms above was measured under sub-millisecond network latency. An on-premises cache at a remote site is also unverified |
| NTFS security style, mount options other than `actimeo=0`, more than one cache | Unverified |

**Do not state "the central claim is verified" in one word.** What was verified had FSx for ONTAP on
the cache side too; the on-premises ONTAP cache held out as the main path is unverified. This section
is the single source for the stage, and other documents link here.

## Current state

| Item | Stage | Basis |
|---|---|---|
| Supported operations and measured size limits of the FSx for ONTAP S3 Access Point | verified | Measured in the sibling repository [FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns). 5 GiB for a single `PutObject`, 50 GiB for a whole object, and the limit is judged at `CompleteMultipartUpload` |
| On an Active Directory joined SVM, every data operation through the S3 Access Point needs reachability to an AD domain controller | verified | Same repository. `HeadBucket` succeeds even when AD is unreachable, so it is a false positive |
| Presigned URLs through the S3 Access Point (`PutObject` / `HeadObject` / `GetObject`) | verified | [Measurement record](../ja/verification/s3ap-operations.md) (Japanese). 2026-08-19, ap-northeast-1, SINGLE_AZ_1 / 128 MBps, UNIX, from a client outside AWS, 64 B, concurrency 1, n=30 over 4 runs. All three succeed, under SigV4 and under SigV2. **AWS's compatibility table lists `Presign` as Supported (checked 2026-10-08; documented), which agrees with the measurement.** At the time of the measurement this repository recorded the table as `Not supported`; when it changed was not determined. The ONTAP release could not be determined |
| `UploadPartCopy` (including between a bucket and an access point, and between access points) | documented. Measured by FSx-for-ONTAP-Adoption-Playbook in one environment. Not re-measured in this repository | [What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/) (announced 2026-11-22, checked 2026-11-24). Same Region only; when the destination is an FSx for ONTAP volume, `SSE-FSX` and `FSX_ONTAP` only. FSx-for-ONTAP-Adoption-Playbook succeeded on 2026-11-24 in ap-northeast-1, first-generation `SINGLE_AZ_1`, ONTAP 9.19.1P4, with 8 MiB, two parts, and a source key containing `/`, and confirmed a matching SHA-256 ([record](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/s3-access-point-constraints.md) (Japanese)). **Objects larger than 8 MiB, copies across accounts, and access points on FlexCache volumes have not been checked.** When this repository measured a source inside the same access point on 2026-08-19, it returned `NoSuchKey` ([measurement record](../ja/verification/s3ap-operations.md) (Japanese); `CopyObject` given the identical `CopySource` succeeded in the same run). That result did not reproduce on 2026-11-24, so read it as that day's result and not as a current limitation |
| Multipart size boundaries on an S3 Access Point with `NetworkOrigin=Internet` (5 GiB part, exactly 50 GiB whole object) | verified (one configuration, one run each) | [Measurement record](../ja/verification/s3ap-multipart-internet-origin.md) (Japanese). 2026-10-07, ap-northeast-1, first-generation SINGLE_AZ_1 / 128 MBps, UNIX, AD-joined SVM, c5n.2xlarge, aws-cli 2.33.15. A part of exactly 5 GiB succeeds; 5 GiB + 1 byte and 5 GiB + 1 MiB fail. **The +1 MiB failure did not come back as an S3 error response; on the client it surfaced as a connection error (`SSL validation failed`)** (what the server did was not observed). Exactly 50 GiB succeeds, with `CompleteMultipartUpload` taking 2,513 seconds. **The over-50 GiB judgement at `CompleteMultipartUpload` was not observed** (the part limit rejected it first; the stage of the "Supported operations and measured size limits" row is unchanged). How the connection stayed open is an unverified hypothesis. The ONTAP release was not recorded |
| NFS direct write against write through the S3 Access Point, same configuration | verified (one configuration; the S3 Access Point side is one run per concurrency, variance not converged) | [Measurement record](../ja/verification/s3ap-multipart-internet-origin.md) (Japanese). Same day and environment, 10 GiB of incompressible data. NFS direct write (`dd bs=1M conv=fsync`) gave 124.4 to 125.5 MiB/s over two runs; through the S3 Access Point (`aws s3 cp`, concurrency 1 / 8 / 32) gave 37.9 / 16.4 / 49.1 MiB/s, 13 to 39% of NFS. **That the path is the limiter is an inference, and its breakdown was not measured.** The 50 GiB upload in the same session averaged 95.0 MiB/s, so these three points are not the path's ceiling. They do not meet the discipline of the [protocol measurements](../ja/verification/perf-matrix-results.md) (Japanese), so they are not placed in those tables |
| FlexCache with FSx for ONTAP as origin and on-premises ONTAP as cache | documented / not confirmed on hardware | Stated in AWS's [supported configurations](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html) |
| How an object written through the S3 Access Point appears over NFS on the **same volume** | verified | [Verification record](verification/s3ap-nfs-visibility.md). 2026-08-09, ap-northeast-1, SINGLE_AZ_1 / 128 MBps, UNIX, NFSv3, `actimeo=0`, n=30. S3 to NFS is p50 9 ms; NFS to S3 is p50 873 ms (64 B). **The ONTAP version could not be determined** (the record explains why) |
| Whether a partial object mid-multipart-upload is visible on the file side | verified | Same record. It does not appear over NFS until `CompleteMultipartUpload` |
| The effect of NFS client mount options on visibility | verified | Same record. A deletion propagates in 7 ms with `actimeo=0` and in 2,171 ms on a default mount. The defaults are `acdirmin=30` / `acdirmax=60` |
| NFS write (origin) until readable through the S3 Access Point | verified | [All-directions comparison](verification/cross-protocol-directions.md). p50 44 ms (boto3 persistent session). **The initial 873 ms was a mismeasurement of CLI startup cost and is withdrawn** |
| NFS write (origin) until readable over FlexCache cache NFS | verified | Same record. p50 6 ms. An NFS write commits directly to the origin, so it is faster than going through S3 |
| Whether an ONTAP S3 NAS bucket (FlexCache duality — **separate mechanisms** from the S3 Access Point) can be used on FSx for ONTAP | **regular volume: works / FlexCache: works with `-is-s3-enabled true`** | [All-directions comparison](verification/cross-protocol-directions.md). On a regular volume, NFS write to ONTAP S3 `GetObject` succeeded (the S3 user can be created through the CLI). On a FlexCache volume `GetObject` and `ListObjectsV2` return AccessDenied by default, and succeeded after `flexcache config modify -is-s3-enabled true` at advanced privilege (2026-08-10). ONTAP 9.18.1P3D1, FSx for ONTAP. Source: [Enable S3 access to NAS FlexCache volumes](https://docs.netapp.com/us-en/ontap/flexcache/enable-flexcache-duality.html) |
| How an object written through the S3 Access Point appears on the **FlexCache cache volume** | **verified** | [FlexCache verification record](verification/flexcache-s3ap-visibility.md). 2026-08-09, ap-northeast-1, ONTAP 9.18.1P3D1 on both clusters, over VPC peering, UNIX, NFSv3, `actimeo=0`, n=30. **S3 to FlexCache NFS is p50 8 ms** (boto3 persistent session; across three measurements it ranges from 7 to 14 ms, and the spread is the measurement method on the S3 client side). Within one session FlexCache adds +5 ms. A partial multipart is not visible until `CompleteMultipartUpload`. A deletion propagates in 9 ms |
| How content written through NFS, SMB, and S3 Access Points appears on the cache when Google Cloud NetApp Volumes (ONTAP-mode) is the **cache** and FSx for ONTAP is the origin | **verified (one session per condition)** | [Verification record with Google Cloud NetApp Volumes as the cache](verification/flexcache-gcnv-data-path.md). Conditions: three days, 2026-12-17 (ONTAP 9.18.1P6), 2026-12-18 and 2026-12-19 (both ONTAP 9.19.1P4D3 origin, 9.19.1P5 cache), AWS ap-northeast-1 to Google Cloud asia-northeast1 over HA VPN. 64 B, concurrency 1, n=30 (reads of small files: 10,000 files of 4 KiB at concurrency 1, 8, and 32). The values, the fact that SMB values depend on the read method (the cause is on the Linux SMB client side; in the packets of 2026-12-19 the interval of about one second appeared in client-side latency), the write time of a write-back cache, the ways to create the peers, authenticated cluster peers, the RPC breakdown of NFS, SMB joined to Active Directory, and reads of small files are in the record. The conditions differ from the FSx for ONTAP to FSx for ONTAP values, so they are not set side by side |
| The mapping between security style and fan-out protocol, and its inheritance at cache creation | unverified | The basis is Azure NetApp Files' cache volume requirements. Whether the same rule holds on this architecture's main path has not been confirmed ([decisions that come first](design-first-decisions.md)) |
| Whether Cloud Volumes ONTAP / ONTAP Select / Azure NetApp Files / Google Cloud NetApp Volumes can be the cache when FSx for ONTAP is the origin | **Google Cloud NetApp Volumes: measured on real systems in this repo (one session per condition on 2026-12-17, 2026-12-18, and 2026-12-19, [record](verification/flexcache-gcnv-data-path.md)). CVO / ONTAP Select / ANF: unconfirmed** (each cloud's requirements known; researched 2026-09-20, Google Cloud NetApp Volumes updated 2026-11-04) | The basis is split across the next four rows: AWS's supported configurations, the ANF and Google Cloud NetApp Volumes requirements, another record of Google Cloud NetApp Volumes as the cache, and CVO and ONTAP Select |
| └ AWS's supported configurations | documented | **AWS's [supported configurations](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html) list exactly three** (on-premises ONTAP as origin with FSx for ONTAP as cache, the reverse, and FSx for ONTAP to FSx for ONTAP). **The other side's documentation states requirements for an "external ONTAP origin" without naming platforms.** |
| └ ANF and Google Cloud NetApp Volumes requirements | documented | ANF: [cache requirements](https://learn.microsoft.com/en-us/azure/azure-netapp-files/cache-requirements) demand **ONTAP 9.15.1 or later on the source cluster**, encryption on the origin volume, cluster peering, Standard network features, REST only. Google Cloud NetApp Volumes: [creating a FlexCache](https://cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume) demands a **FlexVol or FlexGroup on an ONTAP cluster**, **access-time updates disabled on the origin**, and peering initiated from Google Cloud NetApp Volumes with **`cluster peer create` and `vserver peer create` run on the origin cluster**. **Google Cloud NetApp Volumes can be an origin only in ONTAP-mode; the FSx-for-ONTAP-Adoption-Playbook repository (the adoption playbook) records this peering/cache direction at `documented` tier in its [Google Cloud NetApp Volumes peering open-items note](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/en/reference/gcp-to-fsx-ontap-peering-and-replication-open-items.md).** The requirements in this row were checked against these primary sources |
| └ Another record of Google Cloud NetApp Volumes as the cache | third-party record, separate from this repository's measurement | A third-party hands-on record, a Qiita series (in Japanese) on building HA VPN, peering, and FlexCache for Google Cloud NetApp Volumes ONTAP-mode, describes one observation in another project of Google Cloud NetApp Volumes (ONTAP-mode) as cache and FSx for ONTAP as origin: cluster/SVM peering over HA VPN, Google Cloud NetApp Volumes-side cache volume creation, and an NFS read from a GCE instance. This repository's own measurements (2026-12-17, 12-18, and 12-19) are in the [verification record](verification/flexcache-gcnv-data-path.md). Neither AWS (for FSx for ONTAP) nor Google (for Google Cloud NetApp Volumes) names this combination in its documentation |
| └ CVO and ONTAP Select | CVO: not service documentation. ONTAP Select: not named | For CVO, an AWS [blog](https://aws.amazon.com/blogs/storage/caching-data-using-amazon-fsx-for-netapp-ontap/) says it can be an origin, which **is not service documentation**. **ONTAP Select is named by none of the three** |
| **The reverse** — Google Cloud NetApp Volumes or ANF as origin with FSx for ONTAP as cache | **Google Cloud NetApp Volumes is documented, conditionally (2026-09-20). ANF is unconfirmed** | **Google Cloud NetApp Volumes: [ONTAP-mode volumes can be an origin or a cache; all other volumes can only be caches](https://cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume).** So Google Cloud NetApp Volumes can be an origin only in ONTAP mode, and **cannot** at the ordinary service levels. **ANF documents itself as the cache and states nothing about being an origin.** Neither appears in AWS's table. **On real systems: NFS with Google Cloud NetApp Volumes (ONTAP mode) as the origin and FSx for ONTAP as the cache (64 B, concurrency 1, n=30) was measured once on 2026-12-19 ([verification record](verification/flexcache-gcnv-data-path.md)).** Being ONTAP-based is not the basis for either ([portability](portability.md), [connectivity to other clouds](multi-cloud-connectivity.md)) |
| Cluster peering over a managed service (AWS Interconnect – multicloud), and a FlexCache read over that path | unconfirmed | The service is documented — GA for Google Cloud, Azure and OCI (Azure since 2026-11, per AWS's announcement). **The only Japanese pair is Tokyo with Google Cloud's Tokyo, so following it on hardware over Azure, OCI or Osaka means building an environment in a Region that is paired** ([cross-cloud connectivity](multi-cloud-connectivity.md)) |
| Whether AWS Interconnect – multicloud's physical link encryption is MACsec | unconfirmed | The product page names no standard. MACsec is named only by an AWS executive quoted on a Microsoft blog, and is **not corroborated in the service documentation** ([cross-cloud connectivity](multi-cloud-connectivity.md)) |
| Behaviour as the number of caches per origin grows | unverified | AWS documentation recommends write-around above 10 origin volumes, which may bear on how many fan-out targets to design for |
| The relationship between ONTAP 9.18.1 FlexCache duality and attaching an S3 Access Point to a volume | treated as separate mechanisms | The implementer and the enabling procedure both differ. The support status of one is never used as evidence for the other. This architecture uses neither, so there is no design impact |
| Performance characteristics on each platform | not measured | If measured, state the environment, object size, concurrency and throughput configuration alongside |
| Cost | not measured | State a sample run and a production estimate separately |
| Do operations through the S3 Access Point raise an **FPolicy** notification? | Verified (they do not) | [Verification record](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns/blob/main/docs/errata-fpolicy-s3ap-coverage.en.md). 2026-08-26, ap-northeast-1, ONTAP 9.18.1P3D1. With both UNIX and WINDOWS identity: 0 over a 90-second quiet window, 0 across 9 S3 Access Point data-plane calls, and the file-protocol control on the same volume did fire. An FPolicy event accepts only `cifs`, `nfsv3` or `nfsv4`; `s3` returns HTTP 400 |
| Can **FPolicy `mandatory`** block an operation through the S3 Access Point? | Verified (it cannot) | Same record. Under a synchronous engine with `mandatory=true`, an NFSv3 write is denied with `Permission denied` while PUT, GET, LIST and DELETE through the access point on the same volume all succeed. Disabling the policy lets the identical NFS write through, which is the control |
| Are operations through the S3 Access Point recorded in the **ONTAP native audit log**? | Verified (they are) | Same record. Recorded as `Source=HTTP` (object operations) and `Source=S3` (LIST). But `SubjectUserName` and `SubjectDomainName` are `Not Present` and `SubjectIP` is an AWS service-side address, so **the requester is not recorded**. `HeadObject` produced nothing across six calls. An audit ACE (SACL) is required. **Recording was confirmed on an NTFS volume carrying a SACL (`Everyone` / `audit_success`)**; enabling auditing alone records nothing |
| Does **ARP** detect writes through the S3 Access Point? | Verified (it does) | Same record. ARP 5.0, the generation that needs no learning period. 150 high-entropy files written through the access point were recorded as suspects with reason `High Entropy`, and `attack_probability` reached `moderate`. **`attack_probability` lags the writes by more than ten minutes**, so reading `none` over a short window is a false negative. **Blocking by ARP was not measured** |
| Do FPolicy, auditing or ARP fire on the **cache side**? | Unverified | All of the above was observed on the origin. Writes in this architecture arrive at the origin, so cache-side behaviour remains a separate question. NetApp's FlexCache feature table lists FPolicy on the cache from NFS 9.7 and SMB 9.14.1, auditing from 9.7, and **ARP as not supported** ([support matrix](support-matrix.md#features-available-on-the-origin-but-not-on-the-cache)). None of this has been checked on hardware. Confirming cache-side FPolicy and auditing is tracked in [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) |
| Do qtrees, quotas, FlexClone, FlexGroup and a FlexGroup clone work on a volume with an access point attached? | Verified (all of them do) | [Interoperability](reference/limits/s3ap-interoperability.md). 2026-08-26, ap-northeast-1, ONTAP 9.18.1P3D1, SINGLE_AZ_1 / 128 MBps. FlexClone at both volume and file granularity. **The four items NetApp records as unsupported for ONTAP S3 do not appear as restrictions on this path.** The real trap is an NTFS volume + UNIX identity on an SVM with no CIFS server: the attachment reaches `AVAILABLE` and then every data operation returns `AccessDenied` |
| Can the outcome of a file-granularity FlexClone (`POST /api/storage/file/clone`) be judged from the API response? | Verified (it cannot) | Same record. It returns 202 and a job UUID, but the UUID resolves to `404 entry doesn't exist` and appears in none of the 166 visible jobs. **Control:** the same `fsxadmin` retrieves volume-create and volume-clone jobs as `state=success`. A call with a non-existent destination directory also returns 202 and creates nothing. Judge by the destination file |
| How long does a volume created through the ONTAP API take to appear in the AWS API? | Verified (range only; no upper bound established) | Same record. Polled every 20 s with no gaps: a FlexGroup at 599 s, a FlexClone volume at 1,177 s. A separate run was still absent at 1,258 s (the series has a hole). **The three disagree, so this is not an upper bound.** AWS documents "several minutes" |
| When an FSx for ONTAP NFS mount does not get the `rsize` / `wsize` it asked for | Verified | [Throughput measurement record](../ja/verification/throughput-iops-concurrency.md#転送サイズ-1-mib-での再測定2026-09-18-倍率の不変) (Japanese). **With `tcp-max-xfer-size` at its default of 65536**, an explicit 1048576 still becomes 65536 on both NFSv4.1 and NFSv3. **The request is lowered silently and the mount succeeds.** This is the limit under the default value, not a limit of the file system: raising `tcp-max-xfer-size` to 1048576 lets `rsize=1048576` through |

## How performance and cost figures are handled

A figure that was not measured is not written. A figure that was measured is written with all of the
following:

- the date measured
- the Region
- the ONTAP version
- the file system generation, configuration and throughput setting
- the object size and concurrency
- **the kind of payload** (incompressible, or compressible) and the volume's inline efficiency setting
- **the SSD IOPS setting** (`AUTOMATIC` or `USER_PROVISIONED`, and the value)
- **the client-side mount options** (for NFS, whether `nconnect` is set)
- what was measured (client side, a service metric, or an ONTAP counter)

A figure missing any of these cannot be reproduced, so it is useless for comparison and for
estimation alike. Where the sibling repository holds a figure, it is not copied across unless the
environment is stated with it.

> **A note on figures**: some documents in the sibling repository state a measured time for a write
> through the S3 Access Point to become readable over NFS on the cache side. This repository treats
> that as unverified, as the table above shows. The reason is that the measurement conditions
> (cluster configuration, cache settings, object size) have not been confirmed to match this
> architecture's main path. It is not a statement that the figure is wrong.

> **Do not read a same-volume measurement as the FlexCache answer**: the figures in the
> [verification record](verification/s3ap-nfs-visibility.md) are for a single volume
> accessed both through the S3 Access Point and over NFS. FlexCache is not in the path. The former is
> a precondition for the latter, but the former's figure cannot be quoted as the latter's answer.
> Keeping those two apart is half the reason this table exists.

### Why stating the payload is required

**The kind of payload** was added to that list afterwards, and the reason is an actual result.

**A figure measured with a compressible payload cannot be compared against a storage-side limit.**
With inline compression, dedup and compaction enabled on the volume, `/dev/zero` and a repeated
single byte never reach the disks, and a read of them is reconstructed rather than served. In the
measurements, **a 280 GiB read came back at 1.5 times the step's disk throughput and 4 times the
default level.**

So every figure in this table is one of two kinds.

| Kind | What it may be compared against |
|---|---|
| Incompressible (`--body random`, an AES-CTR block) | A storage-side limit |
| Compressible (`--body fill`, `/dev/zero`) | **Only other figures collapsed the same way.** Never read as a share of a limit |

**As things stand, only part of the 2048 MBps step has been re-measured incompressibly.** The
128 MBps step and the FlexCache side still rest on compressible payloads, and the rows concerned say
so.

## Measurements still outstanding, in priority order

**This list was replaced on 2026-09-02, after A to I were all carried out.** The record is
[in Japanese](../ja/verification/throughput-iops-concurrency.md#残していた-9-件を測ったこの記録の数値を-5-つ訂正します) (Japanese).
**Five of the nine corrected a figure that had been published above.**

| # | Item | Result |
|---|---|---|
| A | A control with the payload as the only variable | **Done.** On writes it changes **0.5% (S3) and 4.7% (NFS)**. **The earlier "at least 17%" was wrong and is withdrawn.** Reads change by a factor of four; the asymmetry follows from writes actually sending the bytes while reads can be reconstructed before they are returned |
| B | Re-measure the 128 MBps step incompressibly | **Done.** warm 297.8 against cold 297.2, **a ratio of 1.00.** "warm 1164.1 against cold 751.0, ratio 1.55" is withdrawn |
| C | Re-measure the FlexCache side incompressibly | **Done.** Resident 882.7 to 907.1 against a direct origin read of 383.3, so **FlexCache is 2.31 times faster.** "53% of the origin" had it backwards. **Raising only the origin to 2048 MBps on 2026-09-18 turns it around again: the origin is 8.1 times faster.** The ratio is set by the pair of throughput steps, not by FlexCache alone |
| D | Re-measure small-object IOPS at 40,000 SSD IOPS | **Done.** With the step 16 times higher and SSD IOPS 13 times higher, **not one of the six points rose and writes fell 25%.** The earlier judgement stands |
| E | How to restore inline compression | **Done. It can be restored.** `{"efficiency":{"compression":"inline"}}` then `{"efficiency":{"dedupe":"both"}}` on the documented endpoint. **The condition is that `efficiency.op_state` is `idle`.** The private CLI cannot express it |
| F | Whether S3 Files hits the single-flow limit | **Done. It does not.** Reads reach **451.3 MB/s** at 8 streams and do not rise at 16. 450 MB/s is 3.6 Gbps, below the single-flow limit. The local `efs-proxy` is what stops it (67.3% CPU at 16 streams). The mount's peer is **127.0.0.1**, so `nconnect` structurally cannot reach the service link, and requesting it **hangs the mount** |
| G | Extend the client ladder past four | **Done. No bend through eight.** Writes 8.23x, reads 8.04x, per-host unchanged, 4,783.2 MB/s in total at eight hosts -- 38.3 Gbps. **Each host used its own prefix, so the per-prefix request limit was not tested** |
| H | The part of the 41% inside ONTAP | **Done. It was observable after all.** Not through the ONTAP REST API, but **CloudWatch publishes `CPUUtilization`.** At 417 MB/s through the S3 Access Point the CPU is 21-24%; at 800 MB/s over NFS it is 18-23%. **Twice the throughput at the same CPU, so the cost is outside ONTAP** |
| I | Time-of-day and day-to-day repeatability | **Done, and the result is a caution.** The same environment and conditions repeat to **within 0.2%** (four replicate pairs). The single-flow ceiling also reproduced on a different day and a different file system. But **the 280 GiB read went 2,042.1 to 2,667.2, up 30.6%, and the "99.7% of the step" coincidence did not reproduce** |

**Newly opened**

| Item | Why it is needed | Scale |
|---|---|---|
| ~~Read at least twice the cache in one pass~~ | **Measured (2026-09-17).** An 800 GiB volume and a 512 GiB file, 2.15x this step's 238 GiB cache: `AUTOMATIC` 3,072 read 256.47 MB/s and 40,000 read 1,246.67 MB/s (**4.86x**). **The 7.14x does not reproduce.** The low point saturates at `DiskIopsUtilization` 112% with 82 to 103% of the bytes coming from disk. **The high point has no established ceiling** (disk throughput 67%, IOPS 43%, network 43%, and going from 8 to 64 threads moves it from 1,071 down to 958). [The re-measurement](../ja/verification/throughput-iops-concurrency.md#キャッシュを超える作業セットでの再測定2026-09-17) (Japanese) | Done |
| ~~What holds the high point at about 1,250 MB/s~~ | **Identified (2026-09-19/20): not a resource, but two client-side settings.** Transfer size (`rsize` 64 KiB to 1 MiB moves 1,195.27 to **1,446.66**, +21%) and concurrency (8 to 16 threads reaches **1,646.17**, then flat to 64). **From 16 threads on, `FileServerDiskThroughputUtilization` pins at 102.6%** (77.2% at eight) while **only the response time doubles** with each doubling (8.208, 16.420, 32.838 ms). **IOPS at 50.9% and network at 66.3% are not saturated at any point.** So what saturates is **the file system side**, and one client reaches the same 102.6% that two clients reached. **"The ceiling is on the client side" (from the two-client run of 2026-09-19) holds only for the configuration measured there; it was not a per-client resource limit.** No saturated client-side device can be named, because there was not one. [The measurement](../ja/verification/throughput-iops-concurrency.md#スレッド数を振った結果--1195-を決めていたのは設定-2-つ2026-09-1920) (Japanese) | Done |
| ~~What holds the 4 KiB front end at 6,144 MBps / 200,000 IOPS~~ | **Identified (2026-09-20): it is the client.** Changing only how the same working set is split, on one file system: **more volumes gives +1.0%, a second SVM +26.3%, a second client +52.7%**. **At two clients the disk side reaches 96.6% of the provisioned 200,000** -- the state one client already produced at 50,000 provisioned IOPS (99.1%). **So the server was never the limit at 200,000; one client was.** The lever is not threads (512 to 1,024 gives +8.9%) but **how many distinct server IPs the client talks to, and how many clients there are**. Amplification is 1.54-1.67 across all five shapes and does not move. **Not a reproduction of F-10's 94,949.6** (baseline 81,313.9, 14% lower; F-10's working set was never recorded, so like-for-like is not available). [Measurement](../ja/verification/throughput-iops-concurrency.md#4-kib-ランダム読みの天井の所在2026-09-20) (Japanese) | Done |
| ~~The 15% gap between about 1,650 (one client) and about 1,901 (two)~~ | **Closed (2026-09-20, no new resources). The premise was wrong.** **This configuration publishes no metric containing `Balance` at all** (0 of 77 on both file systems), so there was no burst allowance to equalise. And `DiskReadBytes / (utilization / 100)` converges on **2,048 MB/s, the specified throughput capacity**, at every minute — on the first generation the utilization figure is a ratio against the **specified value**, so above 100% means it delivered more than that, not that a credit was consumed. **Both sessions pinned server-side `DataReadBytes` at about 2,040 MB/s**, the same ceiling, with read amplification at 102 to 106% in both. **The 15% difference in the client-reported totals is not a difference in what the file system delivered.** [Detail](../ja/verification/throughput-iops-concurrency.md#保持された-cloudwatch-で閉じた-2-点2026-09-20) (Japanese) | Done ($0) |
| ~~Server-side counters disagree with the client-side tool~~ | **Closed (2026-09-20). It was a measurement-method finding, not a product discrepancy.** Start the window on a minute boundary and compare only the whole minutes wholly inside it, and **the two agree to within 0.2% in both directions** (300 s window: vdbench 271.04 against CloudWatch 271.57, +0.20%; 900 s window: 326.70 against 326.07, -0.19%). **The earlier disagreement came from taking, as the server-side figure, minutes that carried load for only part of their 60 seconds** -- visible in the very minutes this run excludes (216.85 at the start and 58.47 at the end, against a steady 271). **Nothing about FSx for ONTAP needs restating.** [Measurement](../ja/verification/throughput-iops-concurrency.md#窓を分境界に合わせた-2-系統の比較2026-09-20) (Japanese) | Done |
| ~~The SMB gap between a 300-second and a 900-second window (1,698.42 against 1,488.03)~~ | **Closed (2026-09-20). It does not reproduce.** Re-measured at 6,144 MBps, the long window is **4.0% HIGHER** (short 1,375.4 against long 1,430.3 MB/s). The original had the long window 12.4% lower, so **the direction is opposite**. The channel count was 4 at all 14 readings (a second confirmation after 31 at 1,536 MBps), and varying only the duration moves a write by 1.9%. **Refuted from three directions, so the original pair reads as a one-off rather than a property of the window length.** **Limitations**: the long window aborted at about 480 s when vdbench's format phase hit `data_errors=50`, so it is a 300-against-480 comparison; and the absolute level is not comparable because the shape differs (16 files of 40 GiB against a single-file overwrite). [Measurement](../ja/verification/throughput-iops-concurrency.md#smb-の窓長-124-の再現不成立2026-09-20) (Japanese) | Done |
| ~~Vary only the run duration~~ | **Measured (2026-09-20). The duration is not the cause.** On second-generation 1,536 MBps with 50,000 provisioned IOPS, each duration run twice and interleaved, **writes came to 1,270.2 / 1,273.3 / 1,294.4 MB/s at 30 / 60 / 90 s, a spread of 1.9%** -- and **two runs at the same duration differ by more than that** (4.4% at 30 s). **The 16% is carried by what else differed: 3,072 against 40,000 provisioned IOPS, payload compressibility, and the file system instance.** Reads put 30 / 90 / 300 s within 1.4% of each other and **60 s alone 8.6% higher**, reproduced in both passes and not monotonic in duration. **Limitation**: the original pair was a first-generation 2048 MBps write, so the magnitudes do not transfer. [Measurement](../ja/verification/throughput-iops-concurrency.md#測定時間だけを振った結果--16-の不在2026-09-20) (Japanese) | Done |
| ~~FlexCache incompressibly at the 2048 MBps step~~ | **Measured (2026-09-18), and it inverts.** With the origin at 2048 and the cache at 128, resident read 210.59 against a direct origin read of 1,706.67 MB/s -- **the origin is 8.1 times faster**. The first-fill penalty also falls from 2.88x to **+1.5%**, because both paths stop at the cache's own ceiling. **The resident figure is a burst figure** (cache-side disk 190 to 214%, network 325 to 365%) and **the direct origin read is a warm control** (origin-side `DiskReadBytes` is 0). ONTAP 9.18.1P6 on both clusters. [Details](../ja/verification/throughput-iops-concurrency.md#origin-を-2048-mbps-に上げたときの向きの逆転2026-09-18) (Japanese) | Done |
| Burst balance at the 128 MBps step | Incompressible warm and cold both land at 297-317, consistent with that step's disk-throughput burst range of 128-600 MBps. **The burst balance was not read directly** | Existing environment |

**J. The irreversible family is deliberately not measured.** SnapLock, snapshot locking, S3 Object
Lock. **Not enabled without an instruction naming the retention value.** In the sibling repository a
128 MiB SnapLock audit log volume made an entire file system undeletable for six months and produced
no usable finding. **A verification environment is not the place for an irreversible operation; it is
the worst place for one.**

### Why the ONTAP version could not be stated

The ONTAP version could not be determined for the measurement above. `DescribeFileSystems` on
FSx for ONTAP did not return `FileSystemTypeVersion` for the existing file system in question, and
the ONTAP REST API does not return the version without credentials.

**This gap closes if the environment is created fresh.** The
[collect-side template](../../environments/aws-origin/template.yaml) creates the `fsxadmin`
credentials at the same time as the file system, makes them readable from the verification host, and
provides a route to ONTAP on port 443. Borrowing an existing environment to measure in can leave this
kind of information unobtainable after the fact.

## Raising a stage

- unconfirmed to documented: attach the source URL
- documented to verified: attach the environment information above and the confirmation procedure
- Lowering a stage is always fine. Evidence is required only for raising one

## Related documents

| Document | Contents |
|---|---|
| [Index of measurement records](../ja/verification/README.md) (Japanese) | Every record and plan, labelled with its stage |
| [PoC checklist](poc-checklist.md) | The order in which to confirm unverified items |
| [Support matrix](support-matrix.md) | What the public documentation states |
| [Decisions that come first](design-first-decisions.md) | Judgements that are unconfirmed but expensive to reverse |
| [Delegation ledger](../ja/reference/tr-integration/delegation-ledger.md) (Japanese) | For each finding taken from a NetApp Technical Report, whether it is written up in the adoption playbook or in this repository, with a link to the playbook note |
| [Issue #235](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/235) | Tracks measuring metadata operations, directory listing and FlexCache replication cost under a high file count |

---

<!-- lang-switcher:start -->
🌐 [日本語](../ja/verification-status.md) | [English](verification-status.md) | [🏠 Repository home](README.md)
<!-- lang-switcher:end -->
