# Verification record — the FlexCache data path with Google Cloud NetApp Volumes as the Cache (NFS, SMB, and S3 Access Points)
<!-- lang-switcher:start -->
🌐 [日本語](../../ja/verification/flexcache-gcnv-data-path.md) | [English](flexcache-gcnv-data-path.md) | [🏠 Repository home](../README.md)
<!-- lang-switcher:end -->

Japanese is the authoritative version of this repository for technical accuracy; report any
discrepancy you find here.

This records a measurement of FlexCache with Amazon FSx for NetApp ONTAP (FSx for ONTAP from here on)
as the Origin and the ONTAP mode of Google Cloud NetApp Volumes (GCNV) as the Cache, built across AWS
and Google Cloud over HA VPN. It measures when a write to the Origin becomes readable on the Cache.
FlexCache is an ONTAP feature that keeps a cached copy of a remote
volume's data (the Origin) in a nearby volume (the Cache). p50 is the median of the 30 measurements.
This combination is not among the FlexCache supported configurations in the AWS documentation. It is
written for readers considering FlexCache across AWS and Google Cloud, and keeps what worked on real
systems and the settings it took to get there.

The measurements between two FSx for ONTAP file systems are in
[when an S3 Access Point write becomes visible on the cache](flexcache-s3ap-visibility.md). The
connection, the client, and the read method differ, so the values are not put in one table here; the
page is linked only.

## Conclusion

The values below come from one measurement (2026-12-17, 64 B, concurrency 1, n=30) with FSx for ONTAP
in AWS ap-northeast-1 as the Origin and GCNV in Google Cloud asia-northeast1 as the Cache, joined by
HA VPN. They are not generalized.

| What you want to know | Answer |
|---|---|
| Time for a write to the Origin to become readable on the Cache | p50 21.7 ms over NFS and p50 48.9 ms over SMB (row 1, row 4). Both are tens of ms |
| Time for an object written through S3 Access Points to become visible on the Cache | p50 12.5 ms over Cache NFS (UNIX root) and p50 25 ms over Cache SMB (`WINDOWS` identity) (row 3, row 6) |
| Time for a write to the Cache to become readable on the Origin | The write was forwarded to the Origin and read there at p50 34.5 ms over NFS and p50 26.3 ms over SMB (row 2, row 5) |
| When you quote an SMB value | p50 moved between 25 and 548 ms with the method used to read the Cache over SMB. Quote the read method with the value |
| When you build this configuration | The order and prerequisites are in "Design considerations"; what went wrong is in "Pitfalls and workarounds" |
| Values for conditions not listed here | This measurement cannot answer them; see "What was not measured" |

## Design considerations

These are the items to decide before building this configuration. Some were confirmed by measurement and some rest on the GCNV documentation; the row states the source for the latter.

### Order and prerequisites

| Item | Content |
|---|---|
| Order of setup (the peering comes last) | Private services access (Google Cloud's private connection to its managed services; range /20) → storage pool (ONTAP mode) → HA VPN (gateway, peer gateway, Cloud Router, four tunnels, BGP) → add the private services access range to the Cloud Router custom advertisements → peering |
| Cluster peer passphrase | Not a value AWS issues. On the AWS side, the passphrase is passed as the ARN of a Secrets Manager secret (`PassphraseSecretArn`), and the same value was placed in Google Secret Manager. `-generate-passphrase` on the GCNV side expires in one hour and prints the value on screen, so it was not used |
| How the AWS-side peers were created | The AWS-side cluster peer and SVM peer were created with the AWS API (`create-cluster-peer` and `create-storage-virtual-machine-peer`) and paired with GCNV. They were not created in the ONTAP CLI. Creating them from the console and from CloudFormation was not tried. ONTAP REST was used only to change the setting that allows an unauthenticated peer and to check before deletion |
| How the GCNV-side peer is created | Through ONTAP REST (Google's proxy API). The reason is in the `cluster peer create` row of "Pitfalls and workarounds" |
| Minimum size of the Cache (FlexCache) | 100 GB on the GCNV side. Below that the job fails, and the error states the minimum |
| Access-time updates on the Origin | The GCNV documentation requires them to be disabled on the Origin. The UNIX volume was already disabled. For the new NTFS volume, access-time updates were disabled by running `volume modify -atime-update false` |
| Export policy of a GCNV SVM | 0 rules by default. To read over NFS, add a rule that allows the client range |
| SMB setup | On GCNV ONTAP mode, a workgroup-mode CIFS server, local users, and a share could be created through the REST proxy. One SVM can have one CIFS server; a second one returned an ONTAP error. SMB could be mounted on the Origin and on the Cache with NTLM for a workgroup local user, without Active Directory |
| FSx for ONTAP S3 Access Points | An access point could be created with a `WINDOWS` identity (a workgroup local user) and accepted PutObject to the NTFS volume. The FSx for ONTAP REST path for local users is `/api/protocols/cifs/local-users` |
| Write to the Cache | Worked as write-around (forwarded to the Origin and committed there) |
| Security style of the Cache of an NTFS Origin | It became `ntfs` (observed once, with GCNV as the Cache and FSx for ONTAP as the Origin). The observation between two FSx for ONTAP file systems is in the [inheritance record](../../ja/verification/flexcache-security-style-inheritance.md) (Japanese) |

## Pitfalls and workarounds

| Symptom | Cause | Workaround, and what was confirmed |
|---|---|---|
| `cluster peer create` cannot be used through the CLI proxy on the GCNV side | `cluster peer create` needs interactive input | Created it with ONTAP REST (Google's proxy API) |
| The REST proxy returns 400 | An ONTAP path was passed in `fields=` | Do not pass an ONTAP path in `fields=`. Wrap the REST body in `{"body": {...}}`; the response also comes back wrapped in `body` |
| The State of the SVM peer in the AWS API stays INITIATED for a while after creation | Not confirmed | During that time ONTAP (the FSx for ONTAP REST, and `vserver peer show` on GCNV) showed peered. Later the same day, the FSx for ONTAP console showed PEERED. The time from INITIATED to PEERED was not measured (observed once) |
| The job to create the Cache failed (20 GB) | Below the 100 GB minimum | Create it at 100 GB or more. A failed volume name cannot be reused for 180 seconds, so use another name or wait |
| Mounting over NFS against the LIF named `san` stops without a response | Not confirmed | The LIF for NAS is the one named `ilbnas` |
| `gcloud netapp storage-pools execute` returns 0 items | A Region was passed in `--location` | Pass a zone in `--location` |
| ping reached neither the NFS LIF of FSx for ONTAP nor the NAS LIF of GCNV (5 attempts from the client VM, 100% loss) | On the FSx for ONTAP side, the security group allowed ICMP only from the GCNV private services access range, not from the VM range. Why the GCNV LIF does not respond was not confirmed | The round-trip time could not be taken in this measurement. To reach the FSx for ONTAP LIF, allow ICMP from the client VM range in the security group. Whether that makes the GCNV LIF respond was not confirmed |

## Measurement results

### Measurement conditions

| Item | Value |
|---|---|
| Date measured | 2026-12-17 (one session) |
| Origin Region | AWS ap-northeast-1 (Tokyo) |
| Cache Region | Google Cloud asia-northeast1 (Tokyo) |
| Origin | FSx for ONTAP, SINGLE_AZ_1, **ONTAP 9.18.1P6**. One UNIX volume and one NTFS volume in the SVM |
| Cache | A FlexCache volume in a GCNV storage pool (Flex service level, Unified, zonal, **ONTAP mode**, 1,024 GiB) |
| Connection | HA VPN on the Google Cloud side and a virtual private gateway on AWS. Four tunnels (two AWS VPN connections × 2), BGP. The Cloud Router ASN is 65010 and the AWS side is 64526 |
| Client | Google Compute Engine e2-small (Debian 12), default VPC |
| Mount | NFSv3 (`actimeo=0`); SMB through cifs.ko with `vers=3.0,cache=none` |
| SMB authentication | NTLM with a workgroup local user (no Active Directory) |
| Object size | 64 B |
| Concurrency | 1 |
| Trials and timeouts | n=30, 0 timeouts |
| What was measured | The time for a write to the Origin to become readable on the Cache. The reverse direction (a write to the Cache, read on the Origin) was also measured |

### Measured values

Conditions: 64 B files, concurrency 1, n=30. "Same VM" means the write and the read were timed on
one client against one clock. "Two VMs" means the writer and the waiting reader were separate VMs and
their timestamps were compared.

| Row | Writer → reader | Read method | min (ms) | p50 (ms) | max (ms) | Clock |
|---|---|---|---|---|---|---|
| 1 | NFS write to the Origin → NFS on the Cache | Read repeatedly right after the write | 21.3 | 21.7 | 23.6 | Same VM |
| 1c | Control: NFS write to the Origin → NFS on the Origin | Read repeatedly right after the write | 30.1 | 30.8 | 31.8 | Same VM |
| 2 | NFS write to the Cache → NFS on the Origin | Read repeatedly right after the write | 33.7 | 34.5 | 49.6 | Same VM |
| 3 | S3 Access Points (UNIX root) PutObject → NFS on the Cache | The reader starts polling before the write and keeps reading | 8.7 | 12.5 | 24.4 | Two VMs |
| 4 | SMB write to the Origin → SMB on the Cache | Read repeatedly right after the write | 38.9 | 48.9 | 49.7 | Same VM |
| 4c | Control: SMB write to the Origin → SMB on the Origin | Read repeatedly right after the write | 15.5 | 15.9 | 17.0 | Same VM |
| 5 | SMB write to the Cache → SMB on the Origin | Read repeatedly right after the write | 26.0 | 26.3 | 26.8 | Same VM |
| 6 | S3 Access Points (`WINDOWS` identity, workgroup local user, NTFS) PutObject → SMB on the Cache | The reader starts polling before the write and confirms the name with a directory listing | 20 | 25 | 38 | Two VMs |

The difference between row 1 (Cache NFS, p50 21.7 ms) and row 1c (Origin NFS, p50 30.8 ms) is an
observation that reading from the Cache was shorter than reading from the Origin. The reason was not
isolated.

### How the SMB read method changes the value

The method the reader used against the Cache over SMB changed the value by 12 to 22 times.

| Waiting method | p50 (ms) | Range (ms) |
|---|---|---|
| Keep opening a file name that does not exist yet | 466 to 548 | 29 to 1,026 |
| Keep opening a file name that does not exist yet, with the Cache mounted `actimeo=0` | 328 | The spread did not change |
| Confirm the name with `os.listdir()`, then open | 39 | 22 to 49 |
| Confirm the name with `os.listdir()`, then open, with S3 Access Points as the writer (two VMs) | 25 | 20 to 38 |

With the method that gave p50 466 to 548 ms, the spread was the same whether the writer was S3 Access
Points or an SMB write used as a control (n=30). The extra spread of about one second is not a delay in
how the Cache shows the file. It appeared with a read method that keeps opening a name that does not
exist. Whether the cause is the cifs.ko client or the ONTAP CIFS server was not isolated.

The 39 ms in this table and p50 48.9 ms in row 4 of the "Measured values" table come from separate
measurement runs and are not a re-measurement under the same condition. Row 4 starts reading after the
write has finished; the 39 ms method starts polling before the write and reads after the name appears
in a directory listing.

### Clocks of the two VMs

Rows 3 and 6 compare the writer's and the reader's timestamps, which come from two VMs. Both synchronized to NTP with chrony and showed a
difference under 1 ms from their own NTP source. The NTP error itself was not measured, so allow a few
ms of error. When you compare rows whose clock columns differ (a same-VM row and a two-VM row), check
this error and the difference in the read method column.

## What was not measured

| Question | Reason category | Note |
|---|---|---|
| The breakdown of the round trip | Technically difficult | ICMP did not pass, so the round-trip time itself could not be taken. The cause is in the ping row of "Pitfalls and workarounds" |
| Values at a remote site or with higher latency | Out of scope | One measurement with AWS and Google Cloud both in Tokyo |
| Higher concurrency, large files, throughput | Out of scope | Concurrency 1 and 64 B files. Throughput is tracked in [Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) |
| NFS with the default `actimeo` | Out of scope | NFS used `actimeo=0` only. Tracked in [Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254). Over SMB, `actimeo=0` did not change the spread |
| FPolicy and auditing on the Cache | Out of scope | Tracked in [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) |
| SMB joined to Active Directory | Out of scope | NTLM for workgroup local users only |
| Creating the AWS-side cluster peer and SVM peer from the console and from CloudFormation | Out of scope | Only creation through the AWS API was done |
| Other Regions, the direction with GCNV as the Origin, SnapMirror | Out of scope | |

## Related documents

| Document | Contents |
|---|---|
| [When an S3 Access Point write becomes visible on the cache](flexcache-s3ap-visibility.md) | Two FSx for ONTAP file systems, VPC peering, client in the same subnet |
| [Inheritance record](../../ja/verification/flexcache-security-style-inheritance.md) (Japanese) | Security style inheritance at Cache creation (two FSx for ONTAP file systems) |
| [All directions](cross-protocol-directions.md) | Every write and read direction across S3, NFS, and SMB |
| [Verification status](../verification-status.md) | The stage of each claim |
| [Connectivity to other clouds](../multi-cloud-connectivity.md) | The path between AWS and other clouds |

---

<!-- lang-switcher:start -->
🌐 [日本語](../../ja/verification/flexcache-gcnv-data-path.md) | [English](flexcache-gcnv-data-path.md) | [🏠 Repository home](../README.md)
<!-- lang-switcher:end -->
