# Verification record — the FlexCache data path with Google Cloud NetApp Volumes as the Cache (NFS, SMB, and S3 Access Points)

<!-- lang-switcher:start -->
🌐 [日本語](../../ja/verification/flexcache-gcnv-data-path.md) | [English](flexcache-gcnv-data-path.md) | [🏠 Repository home](../README.md)
<!-- lang-switcher:end -->

Japanese is the authoritative version of this repository for technical accuracy; report any
discrepancy you find here.

This records a measurement of FlexCache with Amazon FSx for NetApp ONTAP (FSx for ONTAP from here on)
as the Origin and the ONTAP mode of Google Cloud NetApp Volumes (GCNV) as the Cache, built across AWS
and Google Cloud over HA VPN. It measures when a write to the Origin becomes readable on the Cache.

It also measures the ways to create the peers, write-back on the Cache, the cause of the spread in values when waiting over SMB, and the round-trip time from the client to each LIF.

FlexCache is an ONTAP feature that keeps a cached copy of a remote
volume's data (the Origin) in a nearby volume (the Cache). p50 is the median of the 30 measurements. A LIF is the network endpoint (a logical interface with an IP address) that an SVM presents to clients. fsync is the operating system call that commits written data to storage. An SVM is an ONTAP storage virtual machine, and a cluster peer and an SVM peer are the relationships between two ONTAP clusters and between two SVMs. Write-around forwards a write on the Cache to the Origin and commits it there (the default); write-back accepts it on the Cache first. cifs.ko is the SMB client of the Linux kernel.

This combination is not among the FlexCache supported configurations in the AWS documentation. It is
written for readers considering FlexCache across AWS and Google Cloud, and keeps what worked on real
systems and the settings it took to get there.

The measurements between two FSx for ONTAP file systems are in

[when an S3 Access Point write becomes visible on the cache](flexcache-s3ap-visibility.md). The
connection, the client, and the read method differ, so the values are not put in one table here; the
page is linked only.

## Conclusion

The values below come from FSx for ONTAP in AWS ap-northeast-1 as the Origin and GCNV in Google Cloud asia-northeast1 as the Cache, joined by HA VPN. Each value was observed in one run on one of two measurement days. 64 B files, concurrency 1, and n=30 are common to all of them. The dates and ONTAP versions are split in the "Measurement conditions" table. Dates are in Japan time, except that the 2026-12-17 measurement did not record its time basis. The values are not generalized.

| What you want to know | Answer |
|---|---|
| Time for a write to the Origin to become readable on the Cache | p50 21.7 ms over NFS and p50 48.9 ms over SMB (rows 1 and 4 of "Measured values"; 2026-12-17). Both are tens of ms |
| Time for an object written through S3 Access Points to become visible on the Cache | p50 12.5 ms over Cache NFS (UNIX root) and p50 25 ms over Cache SMB (`WINDOWS` identity) (rows 3 and 6 of "Measured values"; 2026-12-17) |
| Time for a write to the Cache to become readable on the Origin | The write was forwarded to the Origin and read there at p50 34.5 ms over NFS and p50 26.3 ms over SMB (rows 2 and 5 of "Measured values"; 2026-12-17) |
| When you quote an SMB value | p50 changes with the read method: 25 to 548 ms on 2026-12-17 and 37 to 532 ms on 2026-12-18. Quote the read method with the value |
| Why SMB spreads to about one second | Explained by the Linux SMB client (cifs.ko) re-checking a name that does not exist only once per second. The measurements cannot rule out a contribution from the server side. Changing the mount options did not change it (2026-12-18) |
| Whether write-back on the Cache shortens writes | It did not (writing 64 B new files one at a time). The p50 until fsync returned was 9.18 ms with write-back and 4.56 ms with write-around (2026-12-18) |
| How to create the AWS-side peers | The AWS API, the console, and CloudFormation each created them and paired with GCNV. The SVM peer needed approval on the GCNV side. The differences are in "Comparison of peer creation paths" (2026-12-18) |
| Unauthenticated cluster peers | Only the ONTAP CLI could create one. The AWS API and CloudFormation failed when `PassphraseSecretArn` was omitted. The order for going back is in "Unauthenticated cluster peers and returning to required authentication" (the 0:00 hour of 2026-12-19 Japan time; 12-18 in UTC) |
| Round-trip time from the client to the LIFs | The ping to the NFS LIF of FSx for ONTAP averaged 3.95 ms. The NAS LIF of GCNV did not respond to ICMP (2026-12-18) |
| When you build this configuration | The order and prerequisites are in "Design considerations"; what went wrong is in "Pitfalls and workarounds" |
| Values for conditions not listed here | Concurrency, files larger than 64 B, other Regions, and SMB joined to Active Directory are not answered by this measurement. See "What was not measured" |

## Design considerations

These are the items to decide before building this configuration. Some were confirmed by measurement and some rest on the AWS, GCNV, and NetApp documentation; the row states the source for the latter.

### Order and prerequisites

| Item | Content |
|---|---|
| Order of setup (the peering comes last) | Private services access (Google Cloud's private connection to its managed services; range /20) → storage pool (ONTAP mode) → HA VPN (gateway, peer gateway, Cloud Router, four tunnels, BGP) → add the private services access range to the Cloud Router custom advertisements → peering |
| Cluster peer passphrase | Not a value AWS issues. On the AWS side, the passphrase is passed as the ARN of a Secrets Manager secret (`PassphraseSecretArn`), and the same value was placed in Google Secret Manager. `-generate-passphrase` on the GCNV side expires in one hour and prints the value on screen, so it was not used |
| How the AWS-side peers were created | The AWS API, the console, and CloudFormation each created them, and they paired with GCNV. None of the paths used the ONTAP CLI. The differences by path are in the next section. ONTAP REST was used only to change the setting that allows an unauthenticated peer and to check before deletion |
| How the GCNV-side peer is created | Through ONTAP REST (Google's proxy API). The reason is in the `cluster peer create` row of "Pitfalls and workarounds" |
| Minimum size of the Cache (FlexCache) | 100 GB on the GCNV side. Below that the job fails, and the error states the minimum |
| Access-time updates on the Origin | The GCNV documentation requires them to be disabled on the Origin. The UNIX volume was already disabled. For the new NTFS volume, access-time updates were disabled by running `volume modify -atime-update false` |
| Export policy of a GCNV SVM | 0 rules by default. To read over NFS, add a rule that allows the client range |
| SMB setup | On GCNV ONTAP mode, a workgroup-mode CIFS server, local users, and a share could be created through the REST proxy. One SVM can have one CIFS server; a second one returned an ONTAP error. SMB could be mounted on the Origin and on the Cache with NTLM for a workgroup local user, without Active Directory |
| FSx for ONTAP S3 Access Points | An access point could be created with a `WINDOWS` identity (a workgroup local user) and accepted PutObject to the NTFS volume. The FSx for ONTAP REST path for local users is `/api/protocols/cifs/local-users` |
| Write to the Cache | Worked as write-around (forwarded to the Origin and committed there) by default. The requirements for write-back are in "Requirements and creation of write-back" |
| Security style of the Cache of an NTFS Origin | It became `ntfs` (observed once, with GCNV as the Cache and FSx for ONTAP as the Origin). The observation between two FSx for ONTAP file systems is in the [inheritance record](../../ja/verification/flexcache-security-style-inheritance.md) (Japanese) |

### Comparison of peer creation paths

The AWS-side cluster peer and SVM peer were each created once through three paths: the AWS API, the console, and CloudFormation (2026-12-18, `AllowedSvmMode` set to `ALL`, with `PassphraseSecretArn`). The required input items come from the AWS documentation (read in full on 2026-12-18); everything else is observation. The durations are in "Peer durations" under "Measurement results".

| Item | AWS API | Console | CloudFormation |
|---|---|---|---|
| Input items for the cluster peer | `FileSystemId`, `PeerAddresses`, `AllowedSvmMode`, `PassphraseSecretArn`. The API reference includes `AllowedSvmMode` and `PassphraseSecretArn` | Three: the local file system, the intercluster IP, and the ARN of the passphrase secret. There is no `AllowedSvmMode` field, and the value after creation was `ALL` | The reference reads `AllowedSvmMode` as required and `PassphraseSecretArn` as optional for `AWS::FSx::ClusterPeer` |
| Input items for the SVM peer | `StorageVirtualMachineId`, `PeerSvmName`, `Applications` | The local file system and SVM, the peer SVM name, and one or more applications. There is also a field for the peer cluster name | `StorageVirtualMachineId`, `PeerSvmName`, `Applications` |
| Failure when the order is wrong | Without a cluster peer, creating an SVM peer returns BadRequest synchronously | Missing input gets a message per field. A failure after creation shows only a red flash, and the reason is read from describe | The first deployment, without the GCNV-side cluster peer, ended with SvmPeer in CREATE_FAILED (`(no access)`) and rolled back. The second, with the GCNV side created first, succeeded in 52 seconds |
| Deletion | Deleting the SVM peer on the AWS side also deletes the GCNV-side SVM peer. The GCNV-side cluster peer remains and has to be deleted through REST | Not deleted from the console | Deleting the stack deletes both the SVM peer and the cluster peer on the FSx for ONTAP side. The GCNV-side cluster peer remains and has to be deleted through REST (the same as when deleted through the API) |
| Template check | Not applicable | Not applicable | cfn-lint 1.56.2 does not include `AWS::FSx::ClusterPeer` and returns E3006. `aws cloudformation validate-template` passes |

The AWS user guide states that an SVM peer becomes active without approval when all SVMs are allowed. When the SVM peer was created from the FSx for ONTAP side, approval on the GCNV side was needed on every path.

### Behavior of `AllowedSvmMode`

The possible values are `ALL`, `NONE`, and `SPECIFIED`. `SPECIFIED` requires `AllowedSvmIds` (confirmed in the API reference). Describe of the cluster peer returned `AllowedSvmMode` for every value. The table shows the result of creating an SVM peer once for each value (2026-12-18).

| `AllowedSvmMode` | SVM peer created from the FSx for ONTAP side with the AWS API | SVM peer created from the GCNV side with ONTAP |
|---|---|---|
| `ALL` | Created | Peered in about 10 seconds (no approval) |
| `SPECIFIED` (includes the FSx for ONTAP SVM) | Created | Peered in about 7 seconds (no approval) |
| `NONE` | Created | Stayed initiated on the GCNV side and pending on the FSx for ONTAP side. No rejection error appeared |
| `SPECIFIED` (does not include the FSx for ONTAP SVM) | Created | Stayed initiated on the GCNV side and pending on the FSx for ONTAP side. No rejection error appeared |

`AllowedSvmMode` decides whether a request to create an SVM peer from the other side's ONTAP is accepted without an approval step. It did not affect a request created from the FSx for ONTAP side with the AWS API.

### Unauthenticated cluster peers and returning to required authentication

An unauthenticated cluster peer can be created only when `is-unauthenticated-access-permitted` of `cluster peer policy` (the peer authentication setting from here on) is true. Before the measurement it was false on both FSx for ONTAP and GCNV (`is-unencrypted-access-permitted` was true), and FSx for ONTAP had four cluster peers, all using authentication. This measurement was in the 0:00 hour of 2026-12-19 Japan time (12-18 in UTC). The result of each path (once each) was as follows.

| Path | Could it create an unauthenticated cluster peer? |
|---|---|
| ONTAP CLI (ONTAP REST for FSx for ONTAP, the CLI proxy for GCNV) with `-no-authentication true` | Yes. It is rejected while the peer authentication setting is false, so it has to be set to true on both sides |
| AWS API | Omitting `PassphraseSecretArn` was rejected by the SDK (boto3) before sending, with `ParamValidationError`. With the SDK validation turned off, the service returned `BadRequest: ... Member must not be null` |
| CloudFormation | Omitting `PassphraseSecretArn` ended in CREATE_FAILED in 4 seconds (the reference reads it as optional) |
| GCNV REST | When the authentication fields are omitted, ONTAP generates a passphrase. Specifying `authentication.in_use=none` returns 400 |

For an unauthenticated peer, `AuthenticationStatus` in the AWS API has neither State nor InUse, and `AllowedSvmMode` is null. It took 1 to 2 minutes to appear in the AWS API (observed once).

Setting the peer authentication setting back to false is rejected while any unauthenticated cluster peer remains. The only condition for the rejection was whether an unauthenticated cluster peer remained. The order for returning is the following four steps (once each).

1. Delete the Cache (unmount, offline, delete).
2. Delete the SVM peer with the AWS API (about 30 seconds).
3. Delete the unauthenticated cluster peer with the AWS API (10 seconds).
4. Set the peer authentication setting of FSx for ONTAP back to false. This succeeded.

After steps 1 and 2 it was still rejected. The peer authentication setting on the GCNV side was rejected with the same message while an unauthenticated peer remained, and it could be set back to false after the GCNV-side peer was deleted through REST. The other path the rejection message points to (changing the peer to use authentication with `cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication`) was not run. The peer authentication setting was set back to its original value (false) after the measurement.

### Requirements and creation of write-back

A Cache with write-back accepts writes on the Cache before they are committed on the Origin. The following comes from the ONTAP documentation and from creating it on GCNV. The sources are the docs.netapp.com FlexCache write-back [overview](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-overview.html) and [enablement procedure](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-writeback-enable-task.html), [guidelines](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-guidelines.html), [architecture](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-architecture.html), and [prerequisites](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-prerequisites.html) pages. I read all five in full on 2026-12-18 and 2026-12-19 (the day of each page was not recorded).

| Item | Content |
|---|---|
| Requirements | ONTAP 9.15.1 or later (overview). The advanced privilege is required. Enable it with `-is-writeback-enabled true` at creation, or with `volume flexcache config modify`. Disable it before deleting (enablement procedure) |
| Version recommendation | ONTAP 9.15.1 is not recommended for production workloads. ONTAP 9.17.1P1 or later is recommended on both the Origin and the Cache (prerequisites, guidelines) |
| When it falls back to write-around automatically | When the free space of the Origin volume drops to 20% or less, it switches to write-around automatically (guidelines) |
| Propagation over NFSv3 | The data is propagated to the Origin when another Cache accesses it, or when the file has been idle for 2 minutes or more (up to 5 minutes) (architecture) |
| When the Cache is disconnected | For a file whose exclusive lock delegation (the write authority a Cache holds per file) is held by the write-back Cache, reads hang at every site while the Cache is disconnected from the Origin. If the disconnection lasts and an administrator manually revokes that delegation at the Origin, the dirty data of the disconnected Cache for that file is lost (architecture). The pages I read do not say whether a failure of the Cache loses unpropagated data |
| Creating it with gcloud on GCNV | `gcloud netapp volumes create ... --cache-parameters ... write-back-enabled=true` was rejected for a pool in ONTAP mode. The error was `INVALID_ARGUMENT: cannot create volume in ONTAP Mode storage pool via the GCNV Create Volume API. Use the ONTAP Mode API ...` |
| Creating it with the GCNV CLI proxy | With `gcloud netapp storage-pools execute`, putting `set -privilege advanced;` and one space at the start of the command let `volume flexcache create ... -is-writeback-enabled true` through. Creation took about 17 seconds. No setting was needed on the Origin side |

The measured values for write-back are in "Write times with write-back" under "Measurement results".

### Order of deletion

Delete the Cache, the SVM peer, and the cluster peer in this order (2026-12-18). If the SVM peer is deleted while the Cache remains, the AWS API accepts the request and ONTAP rejects it asynchronously with error 9896084. If the cluster peer is deleted while the SVM peer remains, BadRequest is returned synchronously.

## Pitfalls and workarounds

| Symptom | Cause | Workaround, and what was confirmed |
|---|---|---|
| `cluster peer create` cannot be used through the CLI proxy on the GCNV side | `cluster peer create` needs interactive input | Created it with ONTAP REST (Google's proxy API) |
| The REST proxy returns 400 | An ONTAP path was passed in `fields=` | Do not pass an ONTAP path in `fields=`. Wrap the REST body in `{"body": {...}}`; the response also comes back wrapped in `body` |
| The State of the SVM peer in the AWS API stays INITIATED for a while after creation | Not confirmed | During that time ONTAP (the FSx for ONTAP REST, and `vserver peer show` on GCNV) showed peered. The FSx for ONTAP console showed PEERED. The time from INITIATED to PEERED was not measured (observed once) |
| An SVM peer created from ONTAP does not appear in the AWS describe | Not confirmed | An SVM peer created from the GCNV side with ONTAP did not appear in the AWS describe under the two conditions whose watching time is on record (about 5 minutes and 2 minutes 45 seconds). To check the state from the AWS side, create it with the AWS API |
| The job to create the Cache failed (20 GB) | Below the 100 GB minimum | Create it at 100 GB or more |
| A Cache with the same name cannot be created again right after a deletion or a failure | A name that just failed or was just deleted cannot be reused for 180 seconds | Use another name, or wait 180 seconds |
| Creating a write-back Cache returns `unable to parse command` | The command was not run with advanced privilege | Put `set -privilege advanced;` and one space at the start of the CLI proxy command |
| Creating a write-back Cache with gcloud returns `INVALID_ARGUMENT` | A pool in ONTAP mode cannot create it with the GCNV Create Volume API | Create it with the CLI proxy ("Requirements and creation of write-back") |
| Creating an unauthenticated cluster peer is rejected | `cluster peer policy` does not permit unauthenticated access. The error is `Creation of an unauthenticated peering relationship is currently forbidden.` | Set the peer authentication setting (`is-unauthenticated-access-permitted`) to true on both sides |
| The peer authentication setting cannot be set back to false | An unauthenticated cluster peer remains. The full text of ONTAP error 4653209 (the two line breaks in the message are written here as spaces) is `Cannot change the policy to require authenticated peering while any unauthenticated relationships exist. Command to list incompatible cluster peer relationships: cluster peer show -auth-status-admin no-authentication Command to authenticate a cluster peer relationship: cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` | Delete the unauthenticated cluster peer, then set the peer authentication setting back to false. The order is in "Unauthenticated cluster peers and returning to required authentication" |
| Waiting over SMB gives a p50 of about 500 ms and a range that spreads to about one second | Explained by cifs.ko re-checking a name that does not exist only once per second | Confirm the name with `os.listdir()`, then open. Mount options do not change it ("Cause of the spread to about one second over SMB") |
| Mounting over NFS against the LIF named `san` stops without a response | Not confirmed | The LIF for NAS is the one named `ilbnas` |
| `gcloud netapp storage-pools execute` returns 0 items | A Region was passed in `--location` | Pass a zone in `--location` |
| ping reached neither the NFS LIF of FSx for ONTAP nor the NAS LIF of GCNV (5 attempts from the client VM, 100% loss; 2026-12-17) | On the FSx for ONTAP side, the security group allowed ICMP only from the GCNV private services access range, not from the VM range | After the security group also allowed ICMP from the client VM range, the FSx for ONTAP LIF responded (2026-12-18, 100 attempts, 0% loss). The NAS LIF of GCNV responded 0 times in 5 attempts, and the reason was not confirmed. Measure the time to a GCNV LIF with the TCP connect time to port 2049 |
| cfn-lint returns E3006 for `AWS::FSx::ClusterPeer` | cfn-lint 1.56.2 does not include this resource type | `aws cloudformation validate-template` passes |

## Measurement results

### Measurement conditions

| Item | 2026-12-17 | 2026-12-18 |
|---|---|---|
| Measurements covered | Rows 1 to 6 of "Measured values" and "How the SMB read method changes the value" | "Round-trip time", "Write times with write-back", "Cause of the spread to about one second over SMB", and "Peer durations". The unauthenticated cluster peer measurement was in the 0:00 hour of 2026-12-19 Japan time (12-18 in UTC) |
| Origin Region | AWS ap-northeast-1 (Tokyo) | Same |
| Cache Region | Google Cloud asia-northeast1 (Tokyo) | Same |
| Origin ONTAP | FSx for ONTAP, SINGLE_AZ_1, **ONTAP 9.18.1P6**. One UNIX volume and one NTFS volume in the SVM | FSx for ONTAP, SINGLE_AZ_1, **ONTAP 9.19.1P4D3** |
| Cache ONTAP | A FlexCache volume in a GCNV storage pool (Flex service level, Unified, zonal, **ONTAP mode**, 1,024 GiB). The version was not recorded | A pool of the same configuration with **ONTAP 9.19.1P5**. The Cache is 100 GB |
| Connection | HA VPN on the Google Cloud side and a virtual private gateway on AWS. Four tunnels (two AWS VPN connections × 2), BGP. The Cloud Router ASN is 65010 and the AWS side is 64526 | Same |
| Client | Google Compute Engine e2-small (Debian 12), default VPC | Same. The kernel is Debian 6.1.0-58 |
| Mount | NFSv3 (`actimeo=0`); SMB through cifs.ko with `vers=3.0,cache=none`. The full mount options were not recorded | NFSv3 (`actimeo=0`); SMB with `vers=3.0,cache=none`. `/proc/mounts` showed the defaults `actimeo=1,closetimeo=1,serverino,soft`. The full options of 2026-12-17 were not recorded, so they cannot be called the same |
| SMB authentication | NTLM with a workgroup local user (no Active Directory) | Same |
| Object size | 64 B | Same |
| Concurrency | 1 | Same |
| Trials and timeouts | n=30, 0 timeouts | n=30 (the round-trip and peer measurements use the count stated on each row). The write-back measurement had 0 timeouts |
| What was measured | The time for a write to the Origin to become readable on the Cache. The reverse direction (a write to the Cache, read on the Origin) was also measured | As listed under "Measurements covered" |

Dates are in Japan time, except that the 2026-12-17 measurement did not record its time basis. Each value was observed in one run on one of the two days (the TCP connect time and the write-back fsync were run twice, and the write-back table shows the first run). When you compare values from the two dates, check that the ONTAP version of the Origin differs (9.18.1P6 and 9.19.1P4D3).

### Measured values

Conditions: 2026-12-17, ONTAP 9.18.1P6 (Origin), 64 B files, concurrency 1, n=30. "Same VM" means the write and the read were timed on
one client against one clock. "Two VMs" means the writer and the waiting reader were separate VMs and
their timestamps were compared.

| Row | Writer → reader | Read method | min (ms) | p50 (ms) | max (ms) | Clock |
|---|---|---|---|---|---|---|
| 1 | NFS write to the Origin → NFS on the Cache | The read starts after the write finishes (the reader does not wait ahead) | 21.3 | 21.7 | 23.6 | Same VM |
| 1c | Control: NFS write to the Origin → NFS on the Origin | The read starts after the write finishes (the reader does not wait ahead) | 30.1 | 30.8 | 31.8 | Same VM |
| 2 | NFS write to the Cache → NFS on the Origin | The read starts after the write finishes (the reader does not wait ahead) | 33.7 | 34.5 | 49.6 | Same VM |
| 3 | S3 Access Points (UNIX root) PutObject → NFS on the Cache | The reader starts polling before the write and keeps reading | 8.7 | 12.5 | 24.4 | Two VMs |
| 4 | SMB write to the Origin → SMB on the Cache | The read starts after the write finishes (the reader does not wait ahead) | 38.9 | 48.9 | 49.7 | Same VM |
| 4c | Control: SMB write to the Origin → SMB on the Origin | The read starts after the write finishes (the reader does not wait ahead) | 15.5 | 15.9 | 17.0 | Same VM |
| 5 | SMB write to the Cache → SMB on the Origin | The read starts after the write finishes (the reader does not wait ahead) | 26.0 | 26.3 | 26.8 | Same VM |
| 6 | S3 Access Points (`WINDOWS` identity, workgroup local user, NTFS) PutObject → SMB on the Cache | The reader starts polling before the write and confirms the name with a directory listing | 20 | 25 | 38 | Two VMs |

The difference between row 1 (Cache NFS, p50 21.7 ms) and row 1c (Origin NFS, p50 30.8 ms) is an
observation that reading from the Cache was shorter than reading from the Origin. The reason was not
isolated.

### Round-trip time

Conditions: 2026-12-18, ONTAP 9.19.1P4D3 (Origin) and 9.19.1P5 (Cache), from the client VM to each LIF. ping used `-c 100 -i 0.2`. The TCP time is the time to connect to and close port 2049, repeated at 50 ms intervals. For ICMP to the FSx for ONTAP LIF, the security group allowed the client VM range.

| Measurement | Target | n | min (ms) | p50 (ms) | Mean (ms) | max (ms) |
|---|---|---|---|---|---|---|
| ICMP ping (0% loss) | NFS LIF of FSx for ONTAP | 100 | 3.721 | Not recorded | 3.950 (mdev 0.205) | 5.780 |
| TCP 2049 connect and close (first) | NAS LIF of GCNV | 100 | 1.09 | 1.44 | 1.61 | 11.48 |
| TCP 2049 connect and close (first) | NFS LIF of FSx for ONTAP | 100 | 3.87 | 4.70 | 4.74 | 11.99 |
| TCP 2049 connect and close (second) | NAS LIF of GCNV | 100 | 1.20 | 1.65 | 1.86 | 7.50 |
| TCP 2049 connect and close (second) | NFS LIF of FSx for ONTAP | 100 | 3.78 | 4.56 | 4.61 | 11.76 |

The ICMP ping to the NAS LIF of GCNV got no response in 5 attempts.

- Row 1 of "Measured values" (NFS write to the Origin → NFS on the Cache, p50 21.7 ms; ONTAP 9.18.1P6) is about 5.5 times the mean ping to FSx for ONTAP of 3.95 ms (ONTAP 9.19.1P4D3). How many NFS round trips make it up cannot be separated, because packets were not captured.
- The TCP connect time to the NAS LIF of GCNV was about one third of that to the NFS LIF of FSx for ONTAP. The LIF is named `ilbnas`, which suggests an internal load balancer. If the connection is accepted at a point closer to the VM than the ONTAP node, this value is not the round trip to the ONTAP node. That was not confirmed.

### Write times with write-back

Conditions: 2026-12-18, ONTAP 9.19.1P4D3 (Origin) and 9.19.1P5 (Cache), NFSv3 `actimeo=0`, 64 B new files, concurrency 1, n=30, three write targets measured in alternation. Two runs showed the same trend. The fsync and open-to-close values are from the first run, and the last row (until readable on the Origin) was run only once.

| Measurement | Cache with write-back | Cache with write-around | Directly to the Origin |
|---|---|---|---|
| p50 until fsync returned (ms, range) | 9.18 (9.01 to 10.16) | 4.56 (4.41 to 4.71) | 4.34 (4.13 to 4.51) |
| p50 from open to close (ms) | About 28 | About 28 | About 24 |
| p50 from the write on the Cache until it was readable on the Origin (ms, range; 0 timeouts) | 59.21 (57.94 to 60.54) | 50.67 (49.49 to 52.15) | Not applicable |

After a write, the first stat taken on the Origin after an idle wait took 8 to 12 ms longer than the control at 30 seconds and at 150 seconds, and was about the same as the control at 360 seconds (n=2 per delay). The propagation interval could not be determined.

Under this condition, write-back did not shorten the write time. fsync became longer. I expected fsync with write-back not to wait for a round trip to the Origin, but fsync became longer. Packets were not captured. The expectation is that the round trip to obtain the write delegation (the authority the Origin gives a Cache to write a file) from the Origin appears in fsync with write-back and in close with write-around (not confirmed).

### How the SMB read method changes the value

Conditions: 2026-12-17, ONTAP 9.18.1P6 (Origin). The method the reader used against the Cache over SMB changed the value (466 to 548 ms for the method that keeps opening a name that does not exist, against 39 ms for the method that confirms the name with `os.listdir()`: 12 to 14 times. The 466 to 548 ms range covers the SMB-written control and the S3 Access Points writer).

| Waiting method | p50 (ms) | Range (ms) |
|---|---|---|
| Keep opening a file name that does not exist yet | 466 to 548 | 29 to 1,026 |
| Keep opening a file name that does not exist yet, with the Cache mounted `actimeo=0` | 328 | The spread did not change |
| Confirm the name with `os.listdir()`, then open | 39 | 22 to 49 |
| Confirm the name with `os.listdir()`, then open, with S3 Access Points as the writer (two VMs) | 25 | 20 to 38 |

With the method that gave p50 466 to 548 ms, the spread was the same whether the writer was S3 Access
Points or an SMB write used as a control (n=30). The extra spread of about one second is not a delay in
how the Cache shows the file. It appeared with a read method that keeps opening a name that does not
exist. The next section explains the spread by the cifs.ko side.

The 39 ms in this table and p50 48.9 ms in row 4 of the "Measured values" table come from separate
measurement runs and are not a re-measurement under the same condition. Row 4 starts reading after the
write has finished; the 39 ms method starts polling before the write and reads after the name appears
in a directory listing.

### Cause of the spread to about one second over SMB

Conditions: 2026-12-18, ONTAP 9.19.1P4D3 (Origin) and 9.19.1P5 (Cache), SMB on the Cache (NTFS, workgroup, `vers=3.0,cache=none`), n=30, the same VM. The values come from waiting in these four ways.

| Waiting method | p50 (ms) | Range (ms) |
|---|---|---|
| (a) Keep opening a name that does not exist | 498 | 29 to 1,009 |
| (b) Confirm the name with `os.listdir()`, then open | 41 | 25 to 56 |
| (c) Repeat `ls` of `smbclient` until the name exists | 37 | 9.6 to 248 |
| (d) The method of (a) with different mount options | Next table | Next table |

For (c), starting `ls` once costs a p50 of 58 ms (53 to 132 ms) for a file that already exists. Subtracting that cost makes the value negative, so the subtracted value is not used. (d) is in the next table.

| Mount options with the method of (a) | p50 (ms) | Range (ms) |
|---|---|---|
| Default | 532 | 36 to 1,020 |
| `noserverino` | 518 | 33 to 1,016 |
| `nosharesock` | 528 | 35 to 1,028 |
| `actimeo=0,acdirmax=0` | 527 | 38 to 1,034 |

A control that bypasses the Cache was also measured. With `smbclient put` as the writer and the Origin SMB awaited with the method of (a), p50 was 532 ms (17 to 998 ms). With the same writer and the Cache awaited, p50 was 483 ms (13 to 1,001 ms). On an Origin where the writer and the waiter use the same mount, p50 was 3.7 ms, probably because the file the client created enters its own cache, but this was not confirmed. It therefore does not work as a control.

The traffic was also measured. Opening a name that does not exist for 10 seconds made about 1 million opens, and CREATE in `/proc/fs/cifs/Stats` increased by only 10 (once per second). tcpdump over the same interval showed 31 lines. One open took about 9 µs, so it does not wait for a reply from the server.

The finding is as follows. The spread is explained by cifs.ko, the Linux SMB client, asking the server about a name that does not exist only once per second. The measurements cannot rule out a contribution from the server side: the Origin and the Cache are both ONTAP CIFS servers, so this control cannot separate it.

- Mechanism: `cifs_d_revalidate` in `fs/cifs/dir.c` of upstream Linux v6.1 re-validates a name that does not exist (a negative dentry) at a fixed 1 second and does not consult `actimeo` (read on 2026-12-18). The kernel of the measured VM is Debian 6.1.0-58, and the difference from this source was not checked. Whether the source I read and the VM kernel behave the same is not confirmed.
- Shape of the values: a p50 of about 500 ms is half of a 1-second period. The pattern where the value grows by about 43 ms and wraps can be explained by the phase shift between the writer's period (about 3.04 seconds) and the waiter's period (1 second). A check with a different writer period was not done.
- Workaround: when waiting with `listdir` or `smbclient`, the Cache shows the change in tens of ms.

### Peer durations

Conditions: 2026-12-18, ONTAP 9.19.1P4D3 (FSx for ONTAP) and 9.19.1P5 (GCNV), `AllowedSvmMode` set to `ALL`, with `PassphraseSecretArn`, once per path.

| Path | Until the create call returned | Until the cluster peer was available with authentication ok | SVM peer: from approval on the GCNV side until PEERED was confirmed |
|---|---|---|---|
| AWS API | 0.3 seconds | About 10 minutes (after the GCNV side became Available) | After the approval, INITIATED at 16:43 and PEERED at 16:46 (checks are per minute) |
| Console | Not recorded | About 3 minutes 49 seconds | 47 seconds |
| CloudFormation | Not recorded | Within 70 seconds (an upper bound, because checking started late) | About 5 minutes |

- The cause of the variation in time (3 to 10 minutes for the cluster peer, 47 seconds to 5 minutes for the SVM peer) was not confirmed. In the four `AllowedSvmMode` measurements, the cluster peer became available in 10 to 50 seconds. How many seconds after the AWS side the GCNV side was created, and whether a peer had just been deleted, may have an effect, but they were not separated.
- The SVM peer created with the AWS API (Japan time, 2026-12-18) was created at 16:40:17 and approved on the GCNV side at 16:41:36. The State in the AWS API was checked only twice, at 16:43 (INITIATED) and 16:46 (PEERED), so the moment it became PEERED is known only to lie between 16:43 and 16:46. That is within 6 minutes of creation and within 5 minutes of the approval.
- An SVM peer created from the GCNV side with ONTAP became peered in about 7 to 10 seconds (for `ALL`, and for `SPECIFIED` that includes the SVM). It did not appear in the AWS describe under the two conditions whose watching time is on record (about 5 minutes with `NONE`, and 2 minutes 45 seconds with `SPECIFIED` that includes the SVM).
- The unauthenticated cluster peer took 1 to 2 minutes from creation to appear in the AWS API. Of the four steps in "Returning to required authentication", deleting the SVM peer took about 30 seconds and deleting the cluster peer took 10 seconds.

### Clocks of the two VMs

Rows 3 and 6 compare the writer's and the reader's timestamps, which come from two VMs. Both synchronized to NTP with chrony and showed a
difference under 1 ms from their own NTP source. The NTP error itself was not measured, so allow a few
ms of error. When you compare rows whose clock columns differ (a same-VM row and a two-VM row), check
this error and the difference in the read method column.

## What was not measured

<!-- spoke-checked: gcnv -->
<!-- spoke-checked: protocol -->

| Question | Reason category | Note |
|---|---|---|
| How many round trips make up one NFS read | Time | The round-trip time from the client to the LIF of FSx for ONTAP was measured. Packets were not captured |
| The round-trip time to the ONTAP node of GCNV | Technically difficult | The NAS LIF of GCNV does not respond to ICMP. The TCP connect time may not be the round trip to the ONTAP node |
| Values at a remote site or with higher latency | Out of scope | One measurement with AWS and Google Cloud both in Tokyo |
| Higher concurrency, large files, throughput | Time | Concurrency 1 and 64 B files. Throughput is tracked in [Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) |
| With write-back: large files, repeated writes to the same file, concurrency, SMB | Time | The write-back measurement covers only writing 64 B new files over NFS one at a time |
| Data not yet propagated when a write-back Cache fails | Out of scope | The operation loses data, so it was not run |
| NFS with the default `actimeo`, and NFS with mount options other than `actimeo=0` | Out of scope | NFS used `actimeo=0` only. Tracked in [Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254). The spread of about one second over SMB did not change with `actimeo=0`, `noserverino`, or `nosharesock` |
| A check that changes the SMB writer's period, and other SMB mount options such as `closetimeo` | Time | The explanation of the shape of the spread of about one second was not checked with a different period |
| That the ONTAP CIFS server contributes nothing to the spread of about one second | Time | The Origin and the Cache are both ONTAP CIFS servers, so the control that changed the waiting method cannot separate the server side |
| Changing an unauthenticated cluster peer to use authentication with `cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` | Time | It needs the same passphrase to be placed on both sides, so it was not run |
| The condition under which an SVM peer created from ONTAP appears in the AWS describe | Time | It did not appear under the two conditions whose watching time is on record (about 5 minutes and 2 minutes 45 seconds) |
| FPolicy and auditing on the Cache | Out of scope | Tracked in [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) |
| SMB joined to Active Directory | Out of scope | NTLM for workgroup local users only |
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
