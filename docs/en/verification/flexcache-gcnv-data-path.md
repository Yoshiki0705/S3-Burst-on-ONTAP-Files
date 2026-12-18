# Verification record — the FlexCache data path with Google Cloud NetApp Volumes as the cache (NFS, SMB, and S3 Access Points)
<!-- lang-switcher:start -->
🌐 [日本語](../../ja/verification/flexcache-gcnv-data-path.md) | [English](flexcache-gcnv-data-path.md) | [🏠 Repository home](../README.md)
<!-- lang-switcher:end -->

Japanese is the authoritative version of this repository for technical accuracy; report any
discrepancy you find here.

This records a measurement of FlexCache with Amazon FSx for NetApp ONTAP (FSx for ONTAP from here on)
as the origin and the ONTAP mode of Google Cloud NetApp Volumes (GCNV) as the cache, with AWS and
Google Cloud joined by HA VPN. It measures when a write to the origin becomes readable on the cache.
This combination is not among the FlexCache supported configurations in the AWS documentation. The
record exists to keep what worked on real systems, and the settings it took to get there.

The measurements between two FSx for ONTAP file systems are in
[when an S3 Access Point write becomes visible on the cache](flexcache-s3ap-visibility.md). The
connection, the client, and the read method differ, so the values are not put in one table here; the
page is linked only.

## Verification environment

| Item | Value |
|---|---|
| Date measured | 2026-12-17 (one session) |
| Origin Region | AWS ap-northeast-1 |
| Cache Region | Google Cloud asia-northeast1 |
| Origin | FSx for ONTAP, SINGLE_AZ_1, **ONTAP 9.18.1P6**. One UNIX volume and one NTFS volume in the SVM |
| Cache | A FlexCache volume in a GCNV storage pool (Flex service level, Unified, zonal, **ONTAP mode**, 1,024 GiB) |
| Connection | HA VPN on the Google Cloud side and a virtual private gateway on AWS. Four tunnels (two AWS VPN connections × 2), BGP. The Cloud Router ASN is 65010 and the AWS side is 64526 |
| Client | Google Compute Engine e2-small (Debian 12), default VPC |
| Mount | NFSv3 (`actimeo=0`); SMB through cifs.ko with `vers=3.0,cache=none` |
| SMB authentication | NTLM with a workgroup local user (no Active Directory) |
| Object size | 64 B |
| Concurrency | 1 |
| Trials and timeouts | n=30, 0 timeouts |
| What was measured | The time for a write to the origin to become readable on the cache. The reverse direction (a write to the cache, read on the origin) was also measured |

## Results

Conditions: 64 B files, concurrency 1, n=30, units in ms. "Same VM" means the write and the read were
timed on one client against one clock. "Two VMs" means the writer and the waiting reader were separate
VMs and their timestamps were matched.

| # | Writer → reader | Read method | min | p50 | max | Clock |
|---|---|---|---|---|---|---|
| 1 | NFS write to the origin → NFS on the cache | Read repeatedly right after the write | 21.3 | 21.7 | 23.6 | Same VM |
| 1c | Control: NFS write to the origin → NFS on the origin | Same | 30.1 | 30.8 | 31.8 | Same VM |
| 2 | NFS write to the cache → NFS on the origin | Same | 33.7 | 34.5 | 49.6 | Same VM |
| 3 | S3 Access Points (UNIX root) PutObject → NFS on the cache | Wait first, then read repeatedly | 8.7 | 12.5 | 24.4 | Two VMs |
| 4 | SMB write to the origin → SMB on the cache | Read repeatedly right after the write | 38.9 | 48.9 | 49.7 | Same VM |
| 4c | Control: SMB write to the origin → SMB on the origin | Same | 15.5 | 15.9 | 17.0 | Same VM |
| 5 | SMB write to the cache → SMB on the origin | Same | 26.0 | 26.3 | 26.8 | Same VM |
| 6 | S3 Access Points (`WINDOWS` identity, workgroup local user, NTFS) PutObject → SMB on the cache | Wait first, confirm the name with a directory listing | 20 | 25 | 38 | Two VMs |

The difference between row 1 and row 1c is an observation that reading from the cache was shorter than
reading from the origin. The reason was not isolated.

### How the SMB read method changes the value

The method the reader used against the cache over SMB moved the value by an order of magnitude.

| Waiting method | p50 | Range |
|---|---|---|
| Keep opening a file name that does not exist yet | 466 to 548 ms | 29 to 1,026 ms |
| The same method, with the cache mounted `actimeo=0` | 328 ms | The spread did not change |
| Confirm the name with `os.listdir()`, then open | 39 ms | 22 to 49 ms |
| The same `os.listdir()` method, with S3 Access Points as the writer (two VMs) | 25 ms | 20 to 38 ms |

With the method that gave p50 466 to 548 ms, the spread was the same whether the writer was S3 Access
Points or an SMB write used as a control (n=30). The extra spread of about one second is not a delay in
how the cache shows the file. It appeared with a read method that keeps opening a name that does not
exist. Whether the cause is the cifs.ko client or the ONTAP CIFS server was not isolated. The 39 ms in
this table and p50 48.9 ms in row 4 of the table above come from separate measurements and are not a
re-measurement under the same condition.

### Clocks of the two VMs

Rows 3 and 6 match timestamps from two VMs. Both synchronized to NTP with chrony and showed a
difference under 1 ms from their own NTP source. The NTP error itself was not measured, so allow a few
ms of error.

## What was learned while rebuilding the setup

These are behaviors and settings found while re-creating the peering.

| # | What was found |
|---|---|
| 1 | The order was: private services access (range /20) → storage pool (ONTAP mode) → HA VPN (gateway, peer gateway, Cloud Router, four tunnels, BGP) → add the private services access range to the Cloud Router custom advertisements → peering |
| 2 | The cluster peer passphrase is not a value AWS issues. AWS was given the ARN of a Secrets Manager secret (`PassphraseSecretArn`), and the same value was placed in Google Secret Manager. `-generate-passphrase` on the GCNV side expires in one hour and prints the value on screen, so it was not used |
| 3 | The cluster peer on the GCNV side could not be made with the CLI proxy, because `cluster peer create` needs interactive input. It was made with ONTAP REST through Google's proxy API. The REST body is wrapped in `{"body": {...}}` and the response comes back wrapped in `body`. Passing an ONTAP path in `fields=` returns 400 |
| 4 | The State of the SVM peer in the AWS API was INITIATED for a while after creation. During that time ONTAP (the FSx for ONTAP REST, and `vserver peer show` on GCNV) showed peered. Later the same day, the FSx for ONTAP console showed PEERED. The time from INITIATED to PEERED was not measured (observed once) |
| 5 | The minimum size of the cache (FlexCache) on the GCNV side is 100 GB. 20 GB made the job fail, and the error states the minimum. A failed volume name cannot be reused for 180 seconds |
| 6 | The default export policy of a GCNV SVM has 0 rules. To read over NFS, add a rule that allows the client range |
| 7 | The LIF for NAS is the one named `ilbnas`. Mounting over NFS against the LIF named `san` stops without a response |
| 8 | ICMP passed neither the AWS security group nor the GCNV side, so the round-trip time itself could not be taken |
| 9 | The GCNV documentation requires atime updates to be disabled on the origin. The origin here was already disabled. For the new NTFS volume, `volume modify -atime-update false` was added |
| 10 | A write to the cache worked as write-around (forwarded to the origin and committed there) |
| 11 | On GCNV ONTAP mode, a workgroup-mode CIFS server, local users, and a share could be created through the REST proxy. One SVM can have one CIFS server; a second one returned an ONTAP error. The FSx for ONTAP REST path for local users is `/api/protocols/cifs/local-users` |
| 12 | The cache of an NTFS origin took the `ntfs` security style (observed once, with GCNV as the cache and FSx for ONTAP as the origin). The observation between two FSx for ONTAP file systems is in the [inheritance record](../../ja/verification/flexcache-security-style-inheritance.md) (Japanese) |
| 13 | SMB could be mounted on the origin and on the cache with NTLM for a workgroup local user, without Active Directory. An FSx for ONTAP S3 Access Points access point could be created with a `WINDOWS` identity (a workgroup local user) and accepted PutObject to the NTFS volume |
| 14 | `gcloud netapp storage-pools execute` on GCNV takes a zone in `--location`. Passing a Region returns 0 items |

## What can be read from this

- On this path (HA VPN, AWS and Google Cloud in the same Region area), a write to the origin became
  visible on the cache in tens of ms over both NFS and SMB
- Objects written through S3 Access Points also became visible as files on the cache in a similar time,
  with both the UNIX and the `WINDOWS` identity (p50 12.5 ms over NFS, p50 25 ms over SMB)
- A write to the cache was forwarded to the origin and became readable there in tens of ms over NFS
  and SMB
- For SMB reads, p50 moved between 25 and 548 ms with the waiting method. When you quote an SMB value,
  quote the read method with it

## What cannot be read from this

| Question | Why this measurement cannot answer it |
|---|---|
| The breakdown of the round trip | ICMP did not pass, so the round-trip time itself could not be taken |
| Values at a remote site or with higher latency | One measurement between AWS and Google Cloud in the same Region area |
| Higher concurrency, large files, throughput | Concurrency 1 and 64 B files. This session did not run the question tracked in [Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) |
| NFS with the default `actimeo` | NFS used `actimeo=0` only. This session did not run the question tracked in [Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254). Over SMB, `actimeo=0` did not change the spread |
| FPolicy and auditing on the cache | Outside this session. Tracked in [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) |
| SMB joined to Active Directory | NTLM for workgroup local users only |
| Other Regions, the direction with GCNV as the origin, SnapMirror | Outside this session |
| The difference between two measurements | The clock and the read method differ by row. When comparing, check the clock and read method columns |

## Related documents

| Document | Contents |
|---|---|
| [When an S3 Access Point write becomes visible on the cache](flexcache-s3ap-visibility.md) | Two FSx for ONTAP file systems, VPC peering, client in the same subnet |
| [Inheritance record](../../ja/verification/flexcache-security-style-inheritance.md) (Japanese) | Security style inheritance at cache creation (two FSx for ONTAP file systems) |
| [All directions](cross-protocol-directions.md) | Every write and read direction across S3, NFS, and SMB |
| [Verification status](../verification-status.md) | The stage of each claim |
| [Connectivity to other clouds](../multi-cloud-connectivity.md) | The path between AWS and other clouds |

---

<!-- lang-switcher:start -->
🌐 [日本語](../../ja/verification/flexcache-gcnv-data-path.md) | [English](flexcache-gcnv-data-path.md) | [🏠 Repository home](../README.md)
<!-- lang-switcher:end -->
