# Verification record — the FlexCache data path with Google Cloud NetApp Volumes as the Cache (NFS, SMB, and S3 Access Points)

<!-- lang-switcher:start -->
🌐 [日本語](../../ja/verification/flexcache-gcnv-data-path.md) | [English](flexcache-gcnv-data-path.md) | [🏠 Repository home](../README.md)
<!-- lang-switcher:end -->

Japanese is the authoritative version of this repository for technical accuracy; report any
discrepancy you find here.

This records a measurement of FlexCache with Amazon FSx for NetApp ONTAP (FSx for ONTAP from here on)
as the Origin and the ONTAP mode of Google Cloud NetApp Volumes as the Cache, built across AWS
and Google Cloud over HA VPN. It measures when a write to the Origin becomes readable on the Cache.

It also measures the ways to create the peers, write-back on the Cache, the cause of the spread in values when waiting over SMB, the round-trip time from the client to each LIF, authenticated cluster peers, the RPC breakdown of an NFS read, the direction with Google Cloud NetApp Volumes as the Origin, SMB joined to Active Directory, where the delay occurs over SMB, and reads of many small files.

FlexCache is an ONTAP feature that keeps a cached copy of a remote
volume's data (the Origin) in a nearby volume (the Cache). p50 is the median of the 30 measurements. A LIF is the network endpoint (a logical interface with an IP address) that an SVM presents to clients. fsync is the operating system call that commits written data to storage. An SVM is an ONTAP storage virtual machine, and a cluster peer and an SVM peer are the relationships between two ONTAP clusters and between two SVMs. Write-around forwards a write on the Cache to the Origin and commits it there (the default); write-back accepts it on the Cache first. cifs.ko is the SMB client of the Linux kernel. An RPC is one request and its response between an NFS client and server. Server-side latency is the time from sending an SMB2 request to receiving its response, excluding waiting inside the client; it includes the network round trip and the server's processing. Client-side latency is the waiting inside the client between receiving a response and sending the next request.

This combination is not among the FlexCache supported configurations in the AWS documentation. It is
written for readers considering FlexCache across AWS and Google Cloud, and keeps what worked on real
systems and the settings it took to get there.

The measurements between two FSx for ONTAP file systems are in

[when an S3 Access Point write becomes visible on the cache](flexcache-s3ap-visibility.md). The
connection, the client, and the read method differ, so the values are not put in one table here; the
page is linked only.

## Conclusion

The values below come from FSx for ONTAP in AWS ap-northeast-1 as the Origin and Google Cloud NetApp Volumes in Google Cloud asia-northeast1 as the Cache, joined by HA VPN. The one row on the direction with Google Cloud NetApp Volumes as the Origin swaps the two roles. Each value was observed in one run on one of three measurement days (2026-12-17, 12-18, and 12-19). Unless stated otherwise, the files are 64 B, the concurrency is 1, and n=30. Only the reads of many small files use 10,000 files of 4 KiB at concurrency 1, 8, and 32. The dates and ONTAP versions are split in the "Measurement conditions" table. All dates are in Japan time. The values are not generalized.

| What you want to know | Answer |
|---|---|
| Time for a write to the Origin to become readable on the Cache | p50 21.7 ms over NFS and p50 48.9 ms over SMB (rows 1 and 4 of "Measured values"; 2026-12-17). Both are tens of ms |
| Time for an object written through S3 Access Points to become visible on the Cache | p50 12.5 ms over Cache NFS (UNIX root) and p50 25 ms over Cache SMB (`WINDOWS` identity) (rows 3 and 6 of "Measured values"; 2026-12-17) |
| Time for a write to the Cache to become readable on the Origin | The write was forwarded to the Origin and read there at p50 34.5 ms over NFS and p50 26.3 ms over SMB (rows 2 and 5 of "Measured values"; 2026-12-17) |
| When you quote an SMB value | p50 changes with the read method: 25 to 548 ms on 2026-12-17, 37 to 532 ms on 2026-12-18, and 38.0 to 550.8 ms on 2026-12-19 (Cache). Quote the read method with the value |
| Why SMB spreads to about one second | Explained by the Linux SMB client (cifs.ko) re-checking a name that does not exist only once per second. In the packets, server-side latency (request to response, including the network round trip and server processing) for a request for a name that does not exist was p50 0.39 ms, and client-side latency (the delay incurred on the client side) until the next request was p50 1,003 ms (Cache, n=30, 2026-12-19). Changing the mount options did not change it (2026-12-18) |
| Whether write-back on the Cache shortens writes | It did not (writing 64 B new files one at a time). The p50 until fsync returned was 9.18 ms with write-back and 4.56 ms with write-around (2026-12-18) |
| How to create the AWS-side peers | The AWS API, the console, and CloudFormation each created them and paired with Google Cloud NetApp Volumes. The SVM peer needed approval on the Google Cloud NetApp Volumes side. The differences are in "Comparison of peer creation paths" (2026-12-18) |
| Unauthenticated cluster peers | Only the ONTAP CLI could create one. The AWS API and CloudFormation failed when `PassphraseSecretArn` was omitted. The order for going back is in "Unauthenticated cluster peers and returning to required authentication" (the 0:00 hour of 2026-12-19 Japan time; 12-18 in UTC) |
| Round-trip time from the client to the LIFs | The ping to the NFS LIF of FSx for ONTAP averaged 3.95 ms. The NAS LIF of Google Cloud NetApp Volumes did not respond to ICMP (2026-12-18) |
| Authenticated cluster peers | The AWS API, the console, and CloudFormation each created one. On the Google Cloud NetApp Volumes side, ONTAP REST created it, while `cluster peer create` through the CLI proxy ended with `Interrupted` in about 2 seconds. The AWS API returned available after 4 minutes 22 seconds (first API run), 12 minutes 19 seconds (second API run), and 9 minutes 37 seconds (console). ONTAP showed Available / ok at the check 8 to 12 seconds after the Google Cloud NetApp Volumes-side creation in all three runs (once each, 2026-12-19) |
| RPC breakdown of an NFS read | One cold read on the Cache is 9 RPCs. The RPC response times total p50 18.30 ms, most of the p50 19.90 ms of the whole round trip. LOOKUP is p50 8.44 ms and READ is p50 4.17 ms (64 B, concurrency 1, n=30, `actimeo=0`, 2026-12-19) |
| Google Cloud NetApp Volumes as the Origin and FSx for ONTAP as the Cache | A write to the Google Cloud NetApp Volumes Origin became readable on the FSx for ONTAP Cache at p50 49.5 ms (min 45.3, max 55.1; NFS, 64 B, concurrency 1, n=30, 2026-12-19). The p50 of 2.8 ms from a write on the Cache until it was readable on the Origin was timed from after the write completed, so it is not the time of the write to the Cache itself |
| SMB joined to Active Directory | The SVMs of FSx for ONTAP and Google Cloud NetApp Volumes joined the same AWS Managed Microsoft AD, and a domain user could mount the Cache and the Origin over SMB with both NTLMv2 and Kerberos. The interval of about one second stayed the same when the authentication method changed. The p50 of the method that keeps opening a name that does not exist, on the Cache, was 501.0 ms for the workgroup, 550.8 ms for NTLMv2, and 490.8 ms for Kerberos (n=30, once each, 2026-12-19) |
| Reads of many small files | Reading 10,000 files of 4 KiB one by one (concurrency 1), a cold Cache took p50 18.0 to 18.4 ms per file (`actimeo=0` and the default attribute cache; pool at 1,024 IOPS / 64 MiB/s). Some Cache values at higher concurrency are capped by the performance setting of the Google Cloud NetApp Volumes pool (1,024 IOPS / 64 MiB/s) and are not a limit of FlexCache itself. In the same procedure with the pool raised to 8,192 IOPS / 128 MiB/s, the cold Cache with `actimeo=0` reached 292.5 files/s at concurrency 8 and 581.5 files/s at concurrency 32 (once each, 2026-12-19) |
| Points to check by use case | "Points to check by use case" covers four cases: many small files, large files, reading right after a write, and a remote site. Large files and a remote site were not measured, and only the conditions are written |
| When you build this configuration | The order and prerequisites are in "Design considerations"; what went wrong is in "Pitfalls and workarounds" |
| Values for conditions not listed here | Throughput for large files, a remote site, other Regions, and other service levels are not answered by this measurement. See "What was not measured" |

## Design considerations

These are the items to decide before building this configuration. Some were confirmed by measurement and some rest on the AWS, Google Cloud NetApp Volumes, and NetApp documentation; the row states the source for the latter.

### Order and prerequisites

| Item | Content |
|---|---|
| Order of setup (the peering comes last) | Private services access (Google Cloud's private connection to its managed services; range /20) → storage pool (ONTAP mode) → HA VPN (gateway, peer gateway, Cloud Router, four tunnels, BGP) → add the private services access range to the Cloud Router custom advertisements → peering |
| Cluster peer passphrase | Not a value AWS issues. On the AWS side, the passphrase is passed as the ARN of a Secrets Manager secret (`PassphraseSecretArn`), and the same value was placed in Google Secret Manager. `-generate-passphrase` on the Google Cloud NetApp Volumes side expires in one hour and prints the value on screen, so it was not used |
| How the AWS-side peers were created | The AWS API, the console, and CloudFormation each created them, and they paired with Google Cloud NetApp Volumes. None of the paths used the ONTAP CLI. The differences by path are in the next section. ONTAP REST was used only to change the setting that allows an unauthenticated peer and to check before deletion |
| How the Google Cloud NetApp Volumes-side peer is created | Through ONTAP REST (Google's proxy API). The reason is in the `cluster peer create` row of "Pitfalls and workarounds" |
| Minimum size of the Cache (FlexCache) | 100 GB on the Google Cloud NetApp Volumes side. Below that the job fails, and the error states the minimum |
| Access-time updates on the Origin | The Google Cloud NetApp Volumes documentation requires them to be disabled on the Origin. The UNIX volume was already disabled. For the new NTFS volume, access-time updates were disabled by running `volume modify -atime-update false` |
| Export policy of a Google Cloud NetApp Volumes SVM | 0 rules by default. To read over NFS, add a rule that allows the client range |
| SMB setup | On Google Cloud NetApp Volumes ONTAP mode, a workgroup-mode CIFS server, local users, and a share could be created through the REST proxy. One SVM can have one CIFS server; a second one returned an ONTAP error. SMB could be mounted on the Origin and on the Cache with NTLM for a workgroup local user, without Active Directory |
| FSx for ONTAP S3 Access Points | An access point could be created with a `WINDOWS` identity (a workgroup local user) and accepted PutObject to the NTFS volume. The FSx for ONTAP REST path for local users is `/api/protocols/cifs/local-users` |
| Write to the Cache | Worked as write-around (forwarded to the Origin and committed there) by default. The requirements for write-back are in "Requirements and creation of write-back" |
| Security style of the Cache of an NTFS Origin | It became `ntfs` (observed once, with Google Cloud NetApp Volumes as the Cache and FSx for ONTAP as the Origin). The observation between two FSx for ONTAP file systems is in the [inheritance record](../../ja/verification/flexcache-security-style-inheritance.md) (Japanese) |

### Comparison of peer creation paths

The AWS-side cluster peer and SVM peer were each created once through three paths: the AWS API, the console, and CloudFormation (2026-12-18, `AllowedSvmMode` set to `ALL`, with `PassphraseSecretArn`). The required input items come from the AWS documentation (read in full on 2026-12-18); everything else is observation. The durations are in "Peer durations" under "Measurement results".

| Item | AWS API | Console | CloudFormation |
|---|---|---|---|
| Input items for the cluster peer | `FileSystemId`, `PeerAddresses`, `AllowedSvmMode`, `PassphraseSecretArn`. The API reference includes `AllowedSvmMode` and `PassphraseSecretArn` | Three: the local file system, the intercluster IP, and the ARN of the passphrase secret. There is no `AllowedSvmMode` field, and the value after creation was `ALL` | The reference reads `AllowedSvmMode` as required and `PassphraseSecretArn` as optional for `AWS::FSx::ClusterPeer` |
| Input items for the SVM peer | `StorageVirtualMachineId`, `PeerSvmName`, `Applications` | The local file system and SVM, the peer SVM name, and one or more applications. There is also a field for the peer cluster name | `StorageVirtualMachineId`, `PeerSvmName`, `Applications` |
| Failure when the order is wrong | Without a cluster peer, creating an SVM peer returns BadRequest synchronously | Missing input gets a message per field. A failure after creation shows only a red flash, and the reason is read from describe | The first deployment, without the Google Cloud NetApp Volumes-side cluster peer, ended with SvmPeer in CREATE_FAILED (`(no access)`) and rolled back. The second, with the Google Cloud NetApp Volumes side created first, succeeded in 52 seconds |
| Deletion | Deleting the SVM peer on the AWS side also deletes the Google Cloud NetApp Volumes-side SVM peer. The Google Cloud NetApp Volumes-side cluster peer remains and has to be deleted through REST | Not deleted from the console | Deleting the stack deletes both the SVM peer and the cluster peer on the FSx for ONTAP side. The Google Cloud NetApp Volumes-side cluster peer remains and has to be deleted through REST (the same as when deleted through the API) |
| Template check | Not applicable | Not applicable | cfn-lint 1.56.2 does not include `AWS::FSx::ClusterPeer` and returns E3006. `aws cloudformation validate-template` passes |

The AWS user guide states that an SVM peer becomes active without approval when all SVMs are allowed. When the SVM peer was created from the FSx for ONTAP side, approval on the Google Cloud NetApp Volumes side was needed on every path.

### Behavior of `AllowedSvmMode`

The possible values are `ALL`, `NONE`, and `SPECIFIED`. `SPECIFIED` requires `AllowedSvmIds` (confirmed in the API reference). Describe of the cluster peer returned `AllowedSvmMode` for every value. The table shows the result of creating an SVM peer once for each value (2026-12-18).

| `AllowedSvmMode` | SVM peer created from the FSx for ONTAP side with the AWS API | SVM peer created from the Google Cloud NetApp Volumes side with ONTAP |
|---|---|---|
| `ALL` | Created | Peered in about 10 seconds (no approval) |
| `SPECIFIED` (includes the FSx for ONTAP SVM) | Created | Peered in about 7 seconds (no approval) |
| `NONE` | Created | Stayed initiated on the Google Cloud NetApp Volumes side and pending on the FSx for ONTAP side. No rejection error appeared |
| `SPECIFIED` (does not include the FSx for ONTAP SVM) | Created | Stayed initiated on the Google Cloud NetApp Volumes side and pending on the FSx for ONTAP side. No rejection error appeared |

`AllowedSvmMode` decides whether a request to create an SVM peer from the other side's ONTAP is accepted without an approval step. It did not affect a request created from the FSx for ONTAP side with the AWS API.

### Creating authenticated cluster peers

An authenticated cluster peer was created through each of the AWS API, the console, and CloudFormation (2026-12-19). In every case `is-unauthenticated-access-permitted` stayed false on both the FSx for ONTAP side and the Google Cloud NetApp Volumes side. The durations are in "Durations of authenticated cluster peers and SVM peers" under "Measurement results".

| Item | Content |
|---|---|
| Preparing the passphrase | On the AWS side, the ARN of a Secrets Manager secret (`PassphraseSecretArn`) is passed. The passphrase is not a value AWS issues. A 24-character random value was stored in the secret, and the same value was entered on the Google Cloud NetApp Volumes side. With the same passphrase, an authenticated peer could be created |
| Resource policy of the secret | The secret at measurement time had a policy that allowed `secretsmanager:GetSecretValue` to `fsx.amazonaws.com` with an `aws:SourceAccount` condition. The creation screen of the console also shows a message asking to add a policy to the same effect. Whether creation through the API or CloudFormation fails without the policy, and with which error, was not tried |
| Creating it on the Google Cloud NetApp Volumes side | `cluster peer create` through the `gcloud netapp storage-pools execute` CLI proxy ended in about 2 seconds with `ERROR: (gcloud.netapp.storage-pools.execute) Interrupted`. Piping the passphrase twice to standard input gave the same result. A `POST` to cluster/peers through ONTAP REST (Google's proxy) with a body that included `authentication.passphrase` succeeded, and the response included `authentication.expiry_time`. After creation, `cluster peer show -instance` showed Authentication Status as Administrative `use-authentication` and Operational `ok`, and Encryption Protocol as `tls-psk` |
| A second peer to the same remote cluster | One file system can have only one cluster peer to each remote cluster. Creating an `AWS::FSx::ClusterPeer` with the same `PeerAddresses` while one peer existed ended in CREATE_FAILED in 4 seconds. The error text was `Cluster peer '…' on file system '…' already peers with one or more of the requested PeerAddresses. A file system can have only one cluster peer to each remote cluster.` (IDs and the trailing status display omitted). The existing peer was not affected. When you re-create a peer with CloudFormation, delete the existing peer first |
| What is recorded | `CreateClusterPeer` in CloudTrail records only `clientRequestToken`, `fileSystemId`, `peerClusterName`, and `allowedSvmMode`; `peerAddresses` and `passphraseSecretArn` are not recorded. The describe response does not include `PassphraseSecretArn` either (`AllowedSvmMode` was `ALL`, `PeerAddresses` had two entries, and Lifecycle was CREATED) |
| Approving the SVM peer | An SVM peer created from the FSx for ONTAP side with `create_storage_virtual_machine_peer` (Applications SNAPMIRROR and FLEXCACHE) had to be accepted on the Google Cloud NetApp Volumes side by running `vserver peer accept -vserver <GCNV SVM> -peer-vserver <FSx for ONTAP SVM>` |

### Unauthenticated cluster peers and returning to required authentication

An unauthenticated cluster peer can be created only when `is-unauthenticated-access-permitted` of `cluster peer policy` (the peer authentication setting from here on) is true. Before the measurement it was false on both FSx for ONTAP and Google Cloud NetApp Volumes (`is-unencrypted-access-permitted` was true), and FSx for ONTAP had four cluster peers, all using authentication. This measurement was in the 0:00 hour of 2026-12-19 Japan time (12-18 in UTC). The result of each path (once each) was as follows.

| Path | Could it create an unauthenticated cluster peer? |
|---|---|
| ONTAP CLI (ONTAP REST for FSx for ONTAP, the CLI proxy for Google Cloud NetApp Volumes) with `-no-authentication true` | Yes. It is rejected while the peer authentication setting is false, so it has to be set to true on both sides |
| AWS API | Omitting `PassphraseSecretArn` was rejected by the SDK (boto3) before sending, with `ParamValidationError`. With the SDK validation turned off, the service returned `BadRequest: ... Member must not be null` |
| CloudFormation | Omitting `PassphraseSecretArn` ended in CREATE_FAILED in 4 seconds (the reference reads it as optional) |
| Google Cloud NetApp Volumes REST | When the authentication fields are omitted, ONTAP generates a passphrase. Specifying `authentication.in_use=none` returns 400 |

For an unauthenticated peer, `AuthenticationStatus` in the AWS API has neither State nor InUse, and `AllowedSvmMode` is null. It took 1 to 2 minutes to appear in the AWS API (observed once).

Setting the peer authentication setting back to false is rejected while any unauthenticated cluster peer remains. The only condition for the rejection was whether an unauthenticated cluster peer remained. The order for returning is the following four steps (once each).

1. Delete the Cache (unmount, offline, delete).
2. Delete the SVM peer with the AWS API (about 30 seconds).
3. Delete the unauthenticated cluster peer with the AWS API (10 seconds).
4. Set the peer authentication setting of FSx for ONTAP back to false. This succeeded.

After steps 1 and 2 it was still rejected. The peer authentication setting on the Google Cloud NetApp Volumes side was rejected with the same message while an unauthenticated peer remained, and it could be set back to false after the Google Cloud NetApp Volumes-side peer was deleted through REST. The other path the rejection message points to (changing the peer to use authentication with `cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication`) was not run. The peer authentication setting was set back to its original value (false) after the measurement.

### Requirements and creation of write-back

A Cache with write-back accepts writes on the Cache before they are committed on the Origin. The following comes from the ONTAP documentation and from creating it on Google Cloud NetApp Volumes. The sources are the docs.netapp.com FlexCache write-back [overview](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-overview.html) and [enablement procedure](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-writeback-enable-task.html), [guidelines](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-guidelines.html), [architecture](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-architecture.html), and [prerequisites](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-prerequisites.html) pages. I read all five in full on 2026-12-18 and 2026-12-19 (the day of each page was not recorded).

| Item | Content |
|---|---|
| Requirements | ONTAP 9.15.1 or later (overview). The advanced privilege is required. Enable it with `-is-writeback-enabled true` at creation, or with `volume flexcache config modify`. Disable it before deleting (enablement procedure) |
| Version recommendation | ONTAP 9.15.1 is not recommended for production workloads. ONTAP 9.17.1P1 or later is recommended on both the Origin and the Cache (prerequisites, guidelines) |
| When it falls back to write-around automatically | When the free space of the Origin volume drops to 20% or less, it switches to write-around automatically (guidelines) |
| Propagation over NFSv3 | The data is propagated to the Origin when another Cache accesses it, or when the file has been idle for 2 minutes or more (up to 5 minutes) (architecture) |
| When the Cache is disconnected | For a file whose exclusive lock delegation (the write authority a Cache holds per file) is held by the write-back Cache, reads hang at every site while the Cache is disconnected from the Origin. If the disconnection lasts and an administrator manually revokes that delegation at the Origin, the dirty data of the disconnected Cache for that file is lost (architecture). |
| Creating it with gcloud on Google Cloud NetApp Volumes | `gcloud netapp volumes create ... --cache-parameters ... write-back-enabled=true` was rejected for a pool in ONTAP mode. The error was `INVALID_ARGUMENT: cannot create volume in ONTAP Mode storage pool via the GCNV Create Volume API. Use the ONTAP Mode API ...` |
| Creating it with the Google Cloud NetApp Volumes CLI proxy | With `gcloud netapp storage-pools execute`, putting `set -privilege advanced;` and one space at the start of the command let `volume flexcache create ... -is-writeback-enabled true` through. Creation took about 17 seconds. No setting was needed on the Origin side |

The measured values for write-back are in "Write times with write-back" under "Measurement results".

### Setup of SMB joined to Active Directory

The SVMs of FSx for ONTAP and Google Cloud NetApp Volumes joined the same AWS Managed Microsoft AD (2026-12-19). The measured values are in "Detection times over SMB joined to Active Directory" under "Measurement results". The VM sees only its own traffic, so the traffic between Google Cloud NetApp Volumes and AD was not visible. AWS VPC flow logs were not enabled.

| Item | Content |
|---|---|
| AD | AWS Managed Microsoft AD (Standard), ap-northeast-1, domain `corp.gcnv-test.local` (NetBIOS `GCNVTEST`), with two subnets in different AZs. The creation request was at 14:51:24, the directory was still Creating at the 15:20:07 check, and it was Active at the checks from 15:26 on (the moment it became Active was not recorded) |
| Security group of the AD | By default only the AD ports from the VPC CIDR are allowed, which does not include the Google Cloud NetApp Volumes private services access range or the VM subnet. From these two ranges, TCP/UDP 53, 88, 389, 464, UDP 123, TCP 135, 445, 636, 3268-3269, 49152-65535, and ICMP were allowed (15 kinds × 2 ranges = 30 rules). It was confirmed only with all 15 kinds allowed together; the minimum required set was not confirmed |
| Test AD user | Created with the Directory Service Data API (`aws ds-data create-user`) and `aws ds reset-user-password`. `aws ds enable-directory-data-access` is a prerequisite (Disabled, Enabling, Enabled, about 10 to 20 seconds). No EC2 instance was used |
| FSx for ONTAP side | One SVM can have only one CIFS server. A workgroup CIFS server existed first, so the share and then the CIFS server were deleted, and then the FSx for ONTAP API `update-storage-virtual-machine` was run once. ActiveDirectoryConfiguration specified NetBiosName, DomainName, OrganizationalUnitDistinguishedName, UserName, DnsIps, and FileSystemAdministratorsGroup (`Domain Admins`). It succeeded in one attempt: Lifecycle was CREATED, the CIFS service was enabled in ONTAP REST, and `ad_domain` was set. The NetBIOS name was different from the NetBIOS name of the AD. The share was re-created with ONTAP REST |
| Google Cloud NetApp Volumes side | This SVM had no DNS configuration (it was not needed for the workgroup). Before joining AD, a `POST` to name-services/dns through ONTAP REST set the domain and the two DNS servers of the AD. Then a `POST` to protocols/cifs/services with the name and `ad_domain` (fqdn, user, password, organizational_unit) succeeded in one attempt. `vserver cifs show` showed Status up and Domain `GCNVTEST`, and `vserver cifs domain discovered-servers show` listed the two AD servers as MS-DC and MS-LDAP |
| Why REST was used | `cluster peer create` ended with `Interrupted` in the CLI proxy, so REST (protocols/cifs/services), which takes the password as an argument, was chosen. `vserver cifs create` was not run through the CLI proxy. The password was passed from the clipboard with `read -rs` in Cloud Shell and was not left in the history or on screen |
| Differences from the workgroup | (1) The Google Cloud NetApp Volumes side needs a DNS configuration first. (2) The security group of the AD must allow the Google Cloud NetApp Volumes private services access range. (3) On the FSx for ONTAP side, the CIFS server is created with the FSx for ONTAP API instead of REST. (4) Local users are not needed, and an AD user can connect. (5) The workgroup CIFS server has to be deleted first |
| Preparing Kerberos | `krb5-user` and `keyutils` were installed on the VM, and `/etc/krb5.conf` was written by hand (realm, and KDCs that are the same two servers as the AD DNS). Kerberos cannot be used with an IP address and needs the service name (`cifs/<FQDN>`). No A records for the CIFS server names of FSx for ONTAP and Google Cloud NetApp Volumes were added to the AD DNS, so two FQDN lines were added to `/etc/hosts` on the VM. `kinit` succeeded, and both SMB servers could be mounted with `sec=krb5`. `klist` held the service tickets for `cifs/<FQDN>` of both servers. ONTAP is presumed to have registered an FQDN-form SPN at the time of joining AD, but the content of the SPN was not checked |
| Cleanup (FSx for ONTAP side) | Deleting the CIFS server (ONTAP REST DELETE with the `ad_domain` credentials in the body) failed the first time with ONTAP error 655637, because secure dynamic DNS updates to the AD were enabled. After setting `dynamic_dns.use_secure` to false, the deletion succeeded. The DNS configuration of the SVM was deleted separately. `ActiveDirectoryConfiguration` in the AWS `describe-storage-virtual-machines` remained after the CIFS server on the ONTAP side was deleted (the ONTAP side had 0 CIFS servers). `update-storage-virtual-machine` showed no operation to remove this setting (the API reference was not read in full) |
| Cleanup (Google Cloud NetApp Volumes) | The Cloud Shell REST proxy did not pass the DELETE body, and the job failed with 655525. Passing the password in the URL was rejected with 262202. The CLI `vserver cifs delete -skip-ad-account-delete true` deleted it. The computer account stays in the AD in this case, so delete it separately on the AD side. After the CIFS server was deleted, local users (the ones created for the workgroup, and the built-in Administrator) remained on the SVM. The order of deletion is the share and then the CIFS server; the wrong order cannot delete them |

### Creating the direction with Google Cloud NetApp Volumes as the Origin

A FlexCache with Google Cloud NetApp Volumes (ONTAP mode) as the Origin and FSx for ONTAP as the Cache was created (2026-12-19).

| Item | Content |
|---|---|
| Origin volume on the Google Cloud NetApp Volumes side | `volume create -vserver … -volume … -aggregate aggr1 -size 100GB -junction-path … -security-style unix …` through the CLI proxy created it. Without `-aggregate`, it was rejected with `One of the following parameters is required: -aggregate, -aggr-list, -auto-provision-as`. A name that failed cannot be reused for 180 seconds (`a volume named '…' already exists in this pool; … wait at least 180 seconds before reusing the name`) |
| Cache on the FSx for ONTAP side | `POST /api/storage/flexcache/flexcaches` through ONTAP REST created it (online in about 12 seconds, flexgroup, tiering policy none). Without `aggregates`, it failed with `No suitable storage can be found for the specified requirements.Aggregates not matching FabricPool requirements: aggr1` (code 460770). Adding `"aggregates":[{"name":"aggr1"}]` succeeded. With `flexcache` in the applications of the SVM peer, no further setting was needed |
| Export policy on the Google Cloud NetApp Volumes side | Even with the direction reversed, the export policy on the Google Cloud NetApp Volumes side needs a rule that allows the client range |

### Order of deletion

Delete the Cache, the SVM peer, and the cluster peer in this order (2026-12-18). If the SVM peer is deleted while the Cache remains, the AWS API accepts the request and ONTAP rejects it asynchronously with error 9896084. If the cluster peer is deleted while the SVM peer remains, BadRequest is returned synchronously.

## Pitfalls and workarounds

| Symptom | Cause | Workaround, and what was confirmed |
|---|---|---|
| `cluster peer create` cannot be used through the CLI proxy on the Google Cloud NetApp Volumes side | `cluster peer create` needs interactive input | Created it with ONTAP REST (Google's proxy API) |
| The REST proxy returns 400 | An ONTAP path was passed in `fields=` | Do not pass an ONTAP path in `fields=`. Wrap the REST body in `{"body": {...}}`; the response also comes back wrapped in `body` |
| The State of the SVM peer in the AWS API stays INITIATED for a while after creation | Not confirmed | During that time ONTAP (the FSx for ONTAP REST, and `vserver peer show` on Google Cloud NetApp Volumes) showed peered. For an SVM peer created from the FSx for ONTAP side, ONTAP showed peered about 6 seconds after the accept on the Google Cloud NetApp Volumes side, and the AWS API returned PEERED about 13 minutes 40 seconds and about 10 minutes 54 seconds after the accept (once each, checked at 10-second intervals, 2026-12-19). The FSx for ONTAP console showed PEERED |
| An SVM peer created from ONTAP does not appear in the AWS describe | Not confirmed | An SVM peer created from the Google Cloud NetApp Volumes side with ONTAP did not appear in the AWS describe under the two conditions whose watching time is on record (about 5 minutes and 2 minutes 45 seconds). To check the state from the AWS side, create it with the AWS API |
| The job to create the Cache failed (20 GB) | Below the 100 GB minimum | Create it at 100 GB or more |
| A Cache with the same name cannot be created again right after a deletion or a failure | A name that just failed or was just deleted cannot be reused for 180 seconds | Use another name, or wait 180 seconds |
| Creating a write-back Cache returns `unable to parse command` | The command was not run with advanced privilege | Put `set -privilege advanced;` and one space at the start of the CLI proxy command |
| Creating a write-back Cache with gcloud returns `INVALID_ARGUMENT` | A pool in ONTAP mode cannot create it with the Google Cloud NetApp Volumes Create Volume API | Create it with the CLI proxy ("Requirements and creation of write-back") |
| Creating an unauthenticated cluster peer is rejected | `cluster peer policy` does not permit unauthenticated access. The error is `Creation of an unauthenticated peering relationship is currently forbidden.` | Set the peer authentication setting (`is-unauthenticated-access-permitted`) to true on both sides |
| The peer authentication setting cannot be set back to false | An unauthenticated cluster peer remains. The full text of ONTAP error 4653209 (the two line breaks in the message are written here as spaces) is `Cannot change the policy to require authenticated peering while any unauthenticated relationships exist. Command to list incompatible cluster peer relationships: cluster peer show -auth-status-admin no-authentication Command to authenticate a cluster peer relationship: cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` | Delete the unauthenticated cluster peer, then set the peer authentication setting back to false. The order is in "Unauthenticated cluster peers and returning to required authentication" |
| Waiting over SMB gives a p50 of about 500 ms and a range that spreads to about one second | Explained by cifs.ko re-checking a name that does not exist only once per second. In the packets, this interval appeared as client-side latency ("Where the delay occurs") | Confirm the name with `os.listdir()`, then open. Mount options do not change it ("Cause of the spread to about one second over SMB") |
| Mounting over NFS against the LIF named `san` stops without a response | Not confirmed | The LIF for NAS is the one named `ilbnas` |
| `gcloud netapp storage-pools execute` returns 0 items | A Region was passed in `--location` | Pass a zone in `--location` |
| ping reached neither the NFS LIF of FSx for ONTAP nor the NAS LIF of Google Cloud NetApp Volumes (5 attempts from the client VM, 100% loss; 2026-12-17) | On the FSx for ONTAP side, the security group allowed ICMP only from the Google Cloud NetApp Volumes private services access range, not from the VM range | After the security group also allowed ICMP from the client VM range, the FSx for ONTAP LIF responded (2026-12-18, 100 attempts, 0% loss). The NAS LIF of Google Cloud NetApp Volumes responded 0 times in 5 attempts, and the reason was not confirmed. Measure the time to a Google Cloud NetApp Volumes LIF with the TCP connect time to port 2049 |
| A second cluster peer to the same remote cluster ends in CREATE_FAILED | One file system can have only one cluster peer to each remote cluster (failed in 4 seconds) | Delete the existing peer first |
| ONTAP shows Available / ok, but the cluster peer in the AWS API does not become available | After ONTAP showed Available / ok, the state in the AWS API became available 2 minutes 28 seconds, 8 minutes 30 seconds, and 11 minutes 20 seconds after the Google Cloud NetApp Volumes side was created (4 minutes 22 seconds, 9 minutes 37 seconds, and 12 minutes 19 seconds after the AWS side was created; one run each). The cause was not confirmed | Estimate the wait from the state in the AWS API, and do not judge from the ONTAP side alone |
| The CloudFormation stack is CREATE_COMPLETE, but the peer is not connected | CREATE_COMPLETE of `AWS::FSx::ClusterPeer` came in about 10 seconds and does not wait for the other side's peer creation or for available | Do not treat the completion of the stack as the completion of the connection |
| Creating the Google Cloud NetApp Volumes side about 2 seconds after the AWS-side creation in CloudFormation left both sides unavailable / authentication pending for more than 10 minutes | Not confirmed (observed once, not reproduced) | Deleting the Google Cloud NetApp Volumes side and re-creating it gave Available / ok in about 12 seconds |
| Creating an Origin volume on the Google Cloud NetApp Volumes side is rejected | `-aggregate` is required | Add `-aggregate aggr1`. A name that failed cannot be reused for 180 seconds |
| Creating a FlexCache on the FSx for ONTAP side fails with code 460770 | `aggregates` was omitted, so no capacity that meets the FabricPool requirements was found | Specify `"aggregates":[{"name":"aggr1"}]` |
| The domain name cannot be resolved before creating a CIFS server joined to AD on the Google Cloud NetApp Volumes side | This SVM has no DNS configuration | Set the domain and the DNS servers of the AD with ONTAP REST before creating it |
| Deleting the CIFS server on the FSx for ONTAP side fails with ONTAP error 655637 | Secure dynamic DNS updates to the AD are enabled | Set `dynamic_dns.use_secure` to false, then delete |
| The CIFS server on the Google Cloud NetApp Volumes side cannot be deleted with a REST DELETE (655525, 262202) | The Cloud Shell REST proxy does not pass the DELETE body, and passing the password in the URL was rejected | Delete it with the CLI `vserver cifs delete -skip-ad-account-delete true`. The computer account stays in the AD, so delete it separately on the AD side |
| Mounting with Kerberos fails | Kerberos cannot be used with an IP address and needs the service name `cifs/<FQDN>` | Mount by FQDN, and write the FQDN in a DNS A record or in `/etc/hosts` on the client |
| Raising the IOPS and the throughput of the storage pool together by a large amount fails | `unavailable: "The zone's resource pool is currently exhausted with specific constraints. Please try a different zone or resource configuration."`. Specifying 8,192 IOPS with 512 MiB/s and 4,096 IOPS with 256 MiB/s failed after about 80 seconds and about 110 seconds. The pool stayed READY, and its values did not change | Raising IOPS stepwise to 2,048, 4,096, and 8,192 while keeping the throughput at 128 MiB/s succeeded |
| files/s on the Cache does not increase even with higher concurrency | The IOPS limit of the pool (1,024) may have been reached. RPCs ÷ total time was capped at 1,030 to 1,043 RPC/s | Before measuring load, check `totalIops` and `totalThroughputMibps` of the pool |
| cfn-lint returns E3006 for `AWS::FSx::ClusterPeer` | cfn-lint 1.56.2 does not include this resource type | `aws cloudformation validate-template` passes |

## Measurement results

### Measurement conditions

| Item | 2026-12-17 | 2026-12-18 | 2026-12-19 |
|---|---|---|---|
| Measurements covered | Rows 1 to 6 of "Measured values" and "How the SMB read method changes the value" | "Round-trip time", "Write times with write-back", "Cause of the spread to about one second over SMB", and "Peer durations". The unauthenticated cluster peer measurement was in the 0:00 hour of 2026-12-19 Japan time (12-18 in UTC) | "Durations of authenticated cluster peers and SVM peers", "RPC breakdown of an NFS read", "Write times with Google Cloud NetApp Volumes as the Origin", "Detection times over SMB joined to Active Directory", "Where the delay occurs", "Reading many small files", "The same reads with a raised pool performance setting" |
| Origin Region | AWS ap-northeast-1 (Tokyo) | Same | Same |
| Cache Region | Google Cloud asia-northeast1 (Tokyo) | Same | Same |
| Origin ONTAP | FSx for ONTAP, SINGLE_AZ_1, **ONTAP 9.18.1P6**. One UNIX volume and one NTFS volume in the SVM | FSx for ONTAP, SINGLE_AZ_1, **ONTAP 9.19.1P4D3** | FSx for ONTAP, SINGLE_AZ_1, 1,024 GiB, **ONTAP 9.19.1P4D3** (the same as 2026-12-18). One UNIX volume (NFS), and one NTFS volume (SMB; only during the Active Directory SMB and the delay-location measurements) |
| Cache ONTAP | A FlexCache volume in a Google Cloud NetApp Volumes storage pool (Flex service level, Unified, zonal, **ONTAP mode**, 1,024 GiB). The version was not recorded | A pool of the same configuration with **ONTAP 9.19.1P5**. The Cache is 100 GB | A Google Cloud NetApp Volumes storage pool (Flex service level, Unified, zonal, ONTAP mode, 1,024 GiB) with **ONTAP 9.19.1P5** (the same as 2026-12-18). The pool performance was the default 1,024 IOPS / 64 MiB/s at creation. For part of the small-file reads it was raised to 8,192 IOPS / 128 MiB/s |
| Pool IOPS and throughput setting | Not recorded | Not recorded | The default 1,024 IOPS / 64 MiB/s. For part of the small-file reads only, 8,192 IOPS / 128 MiB/s |
| Connection | HA VPN on the Google Cloud side and a virtual private gateway on AWS. Four tunnels (two AWS VPN connections × 2), BGP. The Cloud Router ASN is 65010 and the AWS side is 64526 | Same | Same. All four HA VPN tunnels were UP (two BGP routes each) |
| Client | Google Compute Engine e2-small (Debian 12), default VPC | Same. The kernel is Debian 6.1.0-58 | Same. The kernel is Debian 6.1.0-58 |
| Mount | NFSv3 (`actimeo=0`); SMB through cifs.ko with `vers=3.0,cache=none`. The full mount options were not recorded | NFSv3 (`actimeo=0`); SMB with `vers=3.0,cache=none`. `/proc/mounts` showed the defaults `actimeo=1,closetimeo=1,serverino,soft`. The full options of 2026-12-17 were not recorded, so they cannot be called the same | NFSv3 (`actimeo=0`; the small-file reads used both `actimeo=0` and the default attribute cache); SMB through cifs.ko with `vers=3.0,cache=none` (the mount display showed the defaults `actimeo=1,closetimeo=1`) |
| SMB authentication | NTLM with a workgroup local user (no Active Directory) | Same | NTLM with a workgroup local user (where the delay occurs); NTLMv2 and Kerberos joined to AD (Active Directory SMB) |
| Object size | 64 B | Same | 64 B. The small-file reads used 10,000 random files of 4 KiB (100 directories × 100) |
| Concurrency | 1 | Same | 1. The small-file reads used 1, 8, and 32 |
| Trials and timeouts | n=30, 0 timeouts | n=30 (the round-trip and peer measurements use the count stated on each row). The write-back measurement had 0 timeouts | n=30, 0 timeouts. The small-file reads used one pass per condition, with 0 bad files (size other than 4096, or unreadable) |
| What was measured | The time for a write to the Origin to become readable on the Cache. The reverse direction (a write to the Cache, read on the Origin) was also measured | As listed under "Measurements covered" | The time for a write to the Origin to become readable on the Cache, plus the RPC breakdown, where the delay occurs, and the times of small-file reads. The direction with Google Cloud NetApp Volumes as the Origin was also measured |

The measurements of 2026-12-17 and 2026-12-18 (64 B, concurrency 1) stay at about 50 RPC per second or less, so they appear not to have reached the pool limit (1,024 IOPS). The pool IOPS setting of those two days was not recorded, so this is not confirmed.

Dates and times are all in Japan time. For 2026-12-19, the Google Cloud NetApp Volumes-side commands print UTC, so the times were converted as Japan time = UTC + 9 hours. Each value was observed in one run on one of the three days (the TCP connect time and the write-back fsync were run twice, and the write-back table shows the first run). When you compare values from different days, check that the ONTAP version of the Origin (9.18.1P6 on 2026-12-17, 9.19.1P4D3 on 2026-12-18 and 12-19) and the pool performance setting may differ.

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
| TCP 2049 connect and close (first) | NAS LIF of Google Cloud NetApp Volumes | 100 | 1.09 | 1.44 | 1.61 | 11.48 |
| TCP 2049 connect and close (first) | NFS LIF of FSx for ONTAP | 100 | 3.87 | 4.70 | 4.74 | 11.99 |
| TCP 2049 connect and close (second) | NAS LIF of Google Cloud NetApp Volumes | 100 | 1.20 | 1.65 | 1.86 | 7.50 |
| TCP 2049 connect and close (second) | NFS LIF of FSx for ONTAP | 100 | 3.78 | 4.56 | 4.61 | 11.76 |

The ICMP ping to the NAS LIF of Google Cloud NetApp Volumes got no response in 5 attempts.

- Row 1 of "Measured values" (NFS write to the Origin → NFS on the Cache, p50 21.7 ms; ONTAP 9.18.1P6) is about 5.5 times the mean ping to FSx for ONTAP of 3.95 ms (ONTAP 9.19.1P4D3). How many NFS round trips make it up cannot be separated, because packets were not captured.
- The TCP connect time to the NAS LIF of Google Cloud NetApp Volumes was about one third of that to the NFS LIF of FSx for ONTAP. The LIF is named `ilbnas`, which suggests an internal load balancer. If the connection is accepted at a point closer to the VM than the ONTAP node, this value is not the round trip to the ONTAP node. That was not confirmed.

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

The finding is as follows. The spread is explained by cifs.ko, the Linux SMB client, asking the server about a name that does not exist only once per second. The Origin and the Cache are both ONTAP CIFS servers, so this control, which changes only the waiting method, cannot separate server-side latency from client-side latency (defined in "Where the delay occurs"). In the packets captured on 2026-12-19, server-side latency for a request for a name that does not exist was p50 0.39 ms, and client-side latency until the next request was p50 1,003 ms.

- Mechanism: `cifs_d_revalidate` in `fs/cifs/dir.c` of upstream Linux v6.1 re-validates a name that does not exist (a negative dentry) at a fixed 1 second and does not consult `actimeo` (read on 2026-12-18). The kernel of the measured VM is Debian 6.1.0-58, and the difference from this source was not checked. Whether the source I read and the VM kernel behave the same is not confirmed.
- Shape of the values: a p50 of about 500 ms is half of a 1-second period. The pattern where the value grows by about 43 ms and wraps can be explained by the phase shift between the writer's period (about 3.04 seconds) and the waiter's period (1 second). A check with a different writer period was not done.
- Workaround: when waiting with `listdir` or `smbclient`, the Cache shows the change in tens of ms.

### Peer durations

Conditions: 2026-12-18, ONTAP 9.19.1P4D3 (FSx for ONTAP) and 9.19.1P5 (Google Cloud NetApp Volumes), `AllowedSvmMode` set to `ALL`, with `PassphraseSecretArn`, once per path.

| Path | Until the create call returned | Until the cluster peer was available with authentication ok | SVM peer: from approval on the Google Cloud NetApp Volumes side until PEERED was confirmed |
|---|---|---|---|
| AWS API | 0.3 seconds | About 10 minutes (after the Google Cloud NetApp Volumes side became Available) | INITIATED 1 minute 24 seconds after the approval (16:41:36, check at 16:43) and PEERED 4 minutes 24 seconds after it (check at 16:46); the change happened between the two checks, which are per minute |
| Console | Not recorded | About 3 minutes 49 seconds | 47 seconds |
| CloudFormation | Not recorded | Within 70 seconds (an upper bound, because checking started late) | About 5 minutes |

- The cause of the variation in time (3 to 10 minutes for the cluster peer, 47 seconds to 5 minutes for the SVM peer) was not confirmed. In the four `AllowedSvmMode` measurements, the cluster peer became available in 10 to 50 seconds. How many seconds after the AWS side the Google Cloud NetApp Volumes side was created, and whether a peer had just been deleted, may have an effect, but they were not separated.
- The SVM peer created with the AWS API (Japan time, 2026-12-18) was created at 16:40:17 and approved on the Google Cloud NetApp Volumes side at 16:41:36. The State in the AWS API was checked only twice, at 16:43 (INITIATED) and 16:46 (PEERED), so the moment it became PEERED is known only to lie between 16:43 and 16:46. That is between 1 minute 24 seconds and 4 minutes 24 seconds after the approval, and between 2 minutes 43 seconds and 5 minutes 43 seconds after creation.
- An SVM peer created from the Google Cloud NetApp Volumes side with ONTAP became peered in about 7 to 10 seconds (for `ALL`, and for `SPECIFIED` that includes the SVM). It did not appear in the AWS describe under the two conditions whose watching time is on record (about 5 minutes with `NONE`, and 2 minutes 45 seconds with `SPECIFIED` that includes the SVM).
- The unauthenticated cluster peer took 1 to 2 minutes from creation to appear in the AWS API. Of the four steps in "Returning to required authentication", deleting the SVM peer took about 30 seconds and deleting the cluster peer took 10 seconds.

### Durations of authenticated cluster peers and SVM peers

Conditions: 2026-12-19, FSx for ONTAP 9.19.1P4D3 and Google Cloud NetApp Volumes 9.19.1P5, `AllowedSvmMode` set to `ALL`, with `PassphraseSecretArn`, once per path (the AWS API twice with the same procedure). Times are Japan time.

| Path | From the AWS-side creation until the AWS API returned available | From the Google Cloud NetApp Volumes-side creation until ONTAP showed Available / ok | Note |
|---|---|---|---|
| AWS API (first run) | 11:17:42 to 11:22:04, 4 minutes 22 seconds (checked at 10-second intervals; 11:21:54 was unavailable / State pending) | Created at 11:19:36 to 38. Available / ok at the check about 8 seconds later | The create call returned in 0.3 seconds. The describe right after had no Status |
| Console | 12:12:24 to 12:22:01, 9 minutes 37 seconds | Created at 12:13:31 (about 67 seconds after the console creation). Available / ok at the 12:13:43 check | Four inputs (peer location, intercluster IP addresses of the peer cluster, alias (optional), ARN of the passphrase secret). The value of the alias field becomes PeerClusterName |
| AWS API (second run, same procedure) | 12:24:42 to 12:37:01, 12 minutes 19 seconds | Created at 12:25:41 to 43. Available / ok at the 12:25:53 check | The create call returned in 0.4 seconds |
| CloudFormation | From the stack creation start at 11:39:26 until ClusterPeer was CREATE_COMPLETE at 11:39:36, 10 seconds (11 seconds for the whole stack). The AWS API became available between 11:50:12 and 11:55:31, and it was not checked in between | See the item below | CREATE_COMPLETE does not wait for the other side's peer creation or for available |

- With CloudFormation, the Google Cloud NetApp Volumes-side peer was created through REST about 2 seconds after the AWS-side creation started, and both sides stayed unavailable / authentication pending for more than 10 minutes. The reason was not confirmed (observed once, not reproduced). After the Google Cloud NetApp Volumes side was deleted and re-created, ONTAP showed Available / ok in about 12 seconds, and the AWS API showed available at the 11:55:31 check.
- For the SVM peer, ONTAP showed peered about 6 seconds after the accept on the Google Cloud NetApp Volumes side (12:41:07), at the 12:41:13 check. The AWS API returned PEERED about 13 minutes 40 seconds (first run) and about 10 minutes 54 seconds (second run) after the accept (checked at 10-second intervals).
- The cause of the 4-to-12-minute spread before the AWS API state became available, and the update interval of the AWS API state, were not confirmed in public documentation. ONTAP showed Available / ok at the check 8 to 12 seconds after the Google Cloud NetApp Volumes-side creation in all three runs.

This measurement shows that an authenticated cluster peer could be created through the AWS API, the console, and CloudFormation, that the Google Cloud NetApp Volumes side could be created through REST, and that the state in AWS became available 2 minutes 28 seconds to 11 minutes 20 seconds after the Google Cloud NetApp Volumes side was created (4 minutes 22 seconds to 12 minutes 19 seconds after the AWS side was created), while ONTAP showed Available / ok at the check 8 to 12 seconds after the Google Cloud NetApp Volumes side was created. The cause of the delay, the times in other Regions or on other file systems, and the behavior without the secret policy are not answered by this measurement.

### RPC breakdown of an NFS read

Conditions: 2026-12-19, FSx for ONTAP 9.19.1P4D3 (Origin) and Google Cloud NetApp Volumes 9.19.1P5 (Cache), NFSv3 `actimeo=0`, 64 B new files, concurrency 1, n=30, 0 timeouts. Writes went to the NFS LIF of the Origin and reads to the NAS LIF of the Cache. Packets were captured with `tcpdump` and the time from request to response was measured with `tshark`.

The values for the whole round trip are as follows.

| Item | Value (ms) |
|---|---|
| Read the Cache after the write finishes (no capture; the same method as row 1 of 2026-12-17) | min 19.3 / p50 19.88 / p95 20.69 / max 22.06 (p50 of row 1 was 21.7) |
| The same method while running `tcpdump` | p50 19.90 / p95 20.57. In all 30 runs the content matched on the first read (no retry) |
| Write to the Origin (open/CREATE, write, fsync, close) | p50 25.43. Five RPCs (GETATTR 2, LOOKUP 1, CREATE 1, WRITE 1). The response times total p50 24.14 |
| Cold read on the Cache (open, read, close) after waiting 2 seconds after the write | p50 20.31 (n=30). A separate run with an 8-second wait (no capture) gave p50 15.87 / p95 16.78 |
| Re-reading the same file right away (warm) | p50 2.09 (with capture), 2.47 (separate run). Only GETATTR as an RPC (every time, because of `actimeo=0`). Response time p50 about 0.16 |

The RPCs of one cold read (with the NAS LIF of the Cache) were 9 RPCs (GETATTR 5, ACCESS 2, LOOKUP 1, READ 1), and their response times totaled p50 18.30 ms. The difference of about 1.6 ms from the observed p50 of 19.90 ms is client-side processing and the gaps between RPCs.

| RPC | Count per read | Response time p50 (ms) | p95 (ms) |
|---|---|---|---|
| LOOKUP (a name not on the Cache; 30/30 returned NFS3_OK) | 1 | 8.44 | 8.77 |
| READ (64 B) | 1 | 4.17 | 4.29 |
| GETATTR | 5 | 0.19 | 4.63 (one per read took about 4.7 ms, and the other four about 0.19) |
| ACCESS | 2 | 0.21 | 0.28 |

- The `mountstats` difference (the mount of the Cache, 30 reads) was GETATTR 150 (response times total 169 ms), LOOKUP 30 (257 ms), ACCESS 60 (18 ms), and READ 30 (128 ms). It matched the difference in `/proc/net/rpc/nfs`.
- For the statistics of the FSx for ONTAP Origin, the REST `cluster/counter/tables/volume/rows/<volume>` worked (cumulative `nfs.*` values). During the 30 cold reads on the Cache, the counters of the Origin showed total_ops +110 (of which other ops +100, about 0.16 ms per operation) and ops of `nfs.*` 0. During warm reads the increase was 0. The background in a quiet state is about 2 operations per second.
- Some statistics could not be obtained. `flexcache_per_volume` of FSx for ONTAP returned 404 as a REST counter table (`Object "flexcache_per_volume" was not found.`, code 8585320). `private/cli/statistics` returned 403 (`The "statistics" command is not supported from REST.`, code 12451842). The Google Cloud NetApp Volumes REST proxy returned 400 (`Cluster counter tables not allowed`), and `statistics show` through the Google Cloud NetApp Volumes CLI proxy returned `unable to parse command`. Statistics on the Cache side were not obtained.

This measurement shows that one cold read is 9 RPCs with response times totaling about 18 ms, that three of them dominate (LOOKUP about 8.4 ms, READ about 4.2 ms, and one slow GETATTR about 4.7 ms), and that the remaining 6 RPCs take about 0.2 ms each. A response of about 4.7 ms is close to one to two round-trip times of ping from the VM to FSx for ONTAP (3.2 to 5.6 ms at the start of the 2026-12-19 measurement; the count was not recorded). The traffic from the Cache to the Origin is not visible from the VM, so this is an inference from matching numbers and is not confirmed. The ONTAP processing on the Origin was about 0.2 ms per operation, which looks small against the about 18 ms of a cold read. The content of the traffic between the Cache and the Origin, the statistics on the Google Cloud NetApp Volumes side, and other concurrency levels are not answered by this measurement.

### Write times with Google Cloud NetApp Volumes as the Origin

Conditions: 2026-12-19, NFSv3 `actimeo=0`, 64 B, concurrency 1, n=30, 0 timeouts. The Origin is a UNIX volume on Google Cloud NetApp Volumes (100 GB), and the Cache is a FlexCache on FSx for ONTAP (100 GB). The method is the same as row 1 of 2026-12-17 (write and fsync, then check the content on the read), and the VM is in the same Google Cloud Region as Google Cloud NetApp Volumes.

| Measurement | min (ms) | p50 (ms) | max (ms) |
|---|---|---|---|
| Write to the Origin (Google Cloud NetApp Volumes), read on the Cache (FSx for ONTAP) | 45.3 | 49.5 | 55.1 (the values split into two groups, 45 to 46 and 49 to 51) |
| Control: write to the Origin (Google Cloud NetApp Volumes), read on the same Origin | 1.7 | 2.1 | 2.6 |
| Write to the Cache (FSx for ONTAP), read on the Origin (Google Cloud NetApp Volumes) | 2.2 | 2.8 | 3.3 |

This measurement shows that, with Google Cloud NetApp Volumes as the Origin too, an NFS write to the Origin became readable on the Cache (FSx for ONTAP) in tens of ms (p50 49.5 ms), and that what was written to the Cache could be read on the Origin. What it does not show is the following.

- The 2.8 ms of "write to the Cache (FSx for ONTAP), read on the Origin (Google Cloud NetApp Volumes)" is timed from after the write (fsync) returned, so the time of the write itself, including the transfer from the Cache to the Origin, was not measured.
- The 2.1 ms of "write to the Origin, read on the same Origin" is a round trip to the ONTAP on the same side as the VM. It is no basis for ranking the two directions against the control of 2026-12-17 (row 1c, p50 30.8 ms, where the Origin is beyond the VPN).
- The reason the values split into two groups was not confirmed. SMB, concurrency, other file sizes, and SnapMirror were not measured.

### Detection times over SMB joined to Active Directory

Conditions: 16:22 to 16:32 (NTLMv2) and 16:34 to 16:37 (Kerberos) on 2026-12-19, n=30, 64 B, once per condition, 0 timeouts. The Origin is an NTFS volume on FSx for ONTAP, the Cache is a FlexCache on Google Cloud NetApp Volumes, and both joined the same AWS Managed Microsoft AD. The VM mounted them with cifs.ko as a domain user with `vers=3.0,cache=none`. The setup is the same as in "Where the delay occurs", and only the authentication differs. The writer was cifs.ko (64 B to the mount of the Origin at 3-second intervals), and the waiting methods are the same three as in "Where the delay occurs".

For NTLMv2, the time from the completion of the write until the waiter saw a match is as follows. Security type in `/proc/fs/cifs/DebugData` was RawNTLMSSP (NTLMv2 within NTLMSSP, not Kerberos), and Dialect was 0x300.

| Waiting method | Where | min (ms) | p50 (ms) | p90 (ms) | max (ms) | p50 for the workgroup (ms; "Where the delay occurs") |
|---|---|---|---|---|---|---|
| (a) Retry open | Cache | 83.4 | 550.8 | 834.7 | 1020.1 | 501.0 |
| (b) listdir | Cache | 25.1 | 39.9 | 46.3 | 54.6 | 42.2 |
| (c) smbclient | Cache | 10.7 | 46.0 | 231.2 | 236.4 | 41.0 |
| (a) Retry open | Origin | 3.5 | 3.6 | 7.5 | 7.5 | 3.5 |
| (b) listdir | Origin | 13.3 | 13.8 | 21.0 | 23.9 | 15.7 |
| (c) smbclient | Origin | 21.2 | 68.0 | 111.5 | 128.8 | 69.0 |

- The p50 differences between the workgroup (NTLM with a local user) and AD (NTLMv2, domain user) were 550.8 against 501.0 for (a), 39.9 against 42.2 for (b), and 46.0 against 41.0 for (c). The direction of the difference was not consistent across conditions, so this measurement showed no consistent difference by authentication method. The same condition was not repeated, so the spread is unknown.
- In the `tshark` breakdown (only the connection to the NAS LIF of the Cache), server-side latency of NOT_FOUND in (a) was p50 0.40 ms, and the following client-side latency was p50 1,003.57 ms (all 88 over 100 ms). Server-side latency of a successful CREATE in (a) was p50 15.37 / p95 26.35 ms (60 requests). The 30,744 successful requests in (b) had server-side latency p50 0.37 / p95 13.1 ms and client-side latency p50 0.16 ms.
- `smbclient` in (c) creates a new TCP connection and SMB2 session on every call (797 connections on the Cache side, two round trips of NTLMSSP SESSION_SETUP). From the first to the last frame of one connection took p50 14.39 ms (6.08 ms for the workgroup), and server-side latency within it totaled p50 10.46 ms (2.72 ms for the workgroup). The reason it increased with AD was not confirmed. ONTAP may be querying the domain controller, but this is not confirmed. On the Origin side it was p50 45.71 ms, with server-side latency totaling 41.02 ms (45.19 ms and 40.72 ms for the workgroup).

Kerberos was measured on the Cache only (Security type in `/proc/fs/cifs/DebugData` was Kerberos, and Dialect was 0x300). (c) `smbclient` does not use Kerberos here, so it was not run.

| Waiting method | Where | min (ms) | p50 (ms) | p90 (ms) | max (ms) |
|---|---|---|---|---|---|
| (a) Retry open | Cache | 54.9 | 490.8 | 818.1 | 1024.7 |
| (b) listdir | Cache | 29.0 | 38.0 | 49.0 | 57.5 |

In the Kerberos `tshark` breakdown (the connection to the NAS LIF of the Cache), server-side latency of NOT_FOUND in (a) was p50 0.40 / p95 4.09 ms (88 requests), and the following client-side latency was p50 1,003.54 / p95 1,145.44 ms (all 88 over 100 ms). The 30,739 successful requests in (b) had server-side latency p50 0.36 / p95 13.02 ms. These are at the same level as the NTLMv2 values ((a) 550.8 ms, (b) 39.9 ms): with Kerberos, the interval of about one second and the time the Cache takes to fetch from the Origin did not change.

This measurement shows that the SVMs of FSx for ONTAP and Google Cloud NetApp Volumes joined the same AWS Managed Microsoft AD, and that a domain user could mount the Cache and the Origin over SMB with both NTLMv2 and Kerberos. The interval of about one second stayed the same when the authentication method changed. It does not show the minimum set of ports needed to join AD, Kerberos on the Origin side (FSx for ONTAP), Kerberos for `smbclient`, why the total server-side latency of `smbclient` increased after joining AD, multiple domains and trusts, or large loads.

### Where the delay occurs

Conditions: 13:22:52 to 13:32 on 2026-12-19, n=30 per condition, one run. The Origin is an NTFS volume on FSx for ONTAP (workgroup CIFS server, local user, no AD), and the Cache is a FlexCache on Google Cloud NetApp Volumes (security style ntfs, workgroup CIFS). From the VM, cifs.ko (`vers=3.0,cache=none`; the mount display showed the defaults `actimeo=1,closetimeo=1`) was used, and the writer was cifs.ko writing 64 B at 3-second intervals. The waiting methods are the same three as on 2026-12-17 and 2026-12-18: (a) keep opening a name that does not exist, (b) open after the name appears in `os.listdir()`, and (c) repeat `ls` of `smbclient`. `tcpdump` (`tcp port 445`) was captured per condition, and SMB2 was analyzed with `tshark`.

The delay was split in two. Server-side latency is the time, at the packet capture point on the VM, from sending an SMB2 request to receiving its response, excluding waiting inside the client. It includes the network round trip and the processing of the ONTAP CIFS server. Client-side latency is the waiting inside the client between receiving a response and sending the next request, incurred in cifs.ko, smbclient, and Python on the VM. This capture separates those two. It does not separate the network round trip from the ONTAP processing inside server-side latency.

The time from the completion of the write until the waiter saw a match is as follows.

| Waiting method | Where | min (ms) | p50 (ms) | p90 (ms) | max (ms) |
|---|---|---|---|---|---|
| (a) Retry open | Cache | 36.7 | 501.0 | 818.0 | 1011.3 |
| (b) listdir | Cache | 24.0 | 42.2 | 49.8 | 54.6 |
| (c) smbclient | Cache | 8.2 | 41.0 | 240.4 | 243.8 |
| (a) Retry open | Origin | 3.5 | 3.5 | 7.2 | 7.4 |
| (b) listdir | Origin | 14.3 | 15.7 | 24.1 | 28.5 |
| (c) smbclient | Origin | 23.3 | 69.0 | 127.5 | 130.5 |

The time per request (on the connection of the reader) is as follows. For the Cache conditions, only the connection to the NAS LIF of the Cache was extracted. For the Origin conditions, the writer and the reader share a connection, so about 60 requests of the writer are mixed in.

| Condition | Request | server-side latency p50 / p95 / p99 (ms) | Count | client-side latency p50 / p95 / p99 (ms) |
|---|---|---|---|---|
| Cache (a) | CREATE returned NOT_FOUND | 0.39 / 4.08 / 4.13 | 88 | 1003.4 / 1154.8 / 1189.5 (all 88 over 100 ms) |
| Cache (a) | CREATE succeeded | 13.12 / 27.13 / 31.77 | 60 | 0.26 / 0.41 / 0.42 |
| Cache (b) | CREATE succeeded (directory open) | 0.35 / 13.32 / 16.57 | 30,732 | 0.15 / 0.25 / 0.29 |
| Cache (c) | CREATE succeeded (`ls` of smbclient) | 0.24 / 0.31 / 0.35 | 894 | 0.10 / 0.17 / 0.21 |
| Origin (a) | CREATE returned NOT_FOUND | 3.56 / 3.75 / 4.17 | 81 | 986.6 / 1181.8 / 1185.5 (69 over 100 ms) |
| Origin (a) | CREATE succeeded | 3.71 / 4.27 / 4.40 | 120 | 0.22 / 0.32 / 0.40 |
| Origin (b) | CREATE succeeded | 3.65 / 4.00 / 4.15 | 7,881 | 0.24 / 0.34 / 0.41 |
| Origin (c) | CREATE succeeded | 3.73 / 4.05 / 4.41 | 1,088 | 0.19 / 0.27 / 0.32 |

`smbclient` in (c) creates a new TCP connection and SMB2 session on every call (864 connections on the Cache side, SMB2 frames per connection p50 22). From the first to the last frame of one call took p50 6.08 / p95 23.28 ms on the Cache (of which server-side latency totaled 2.72 / 6.91 ms and the rest was 3.35 / 4.33 ms) and p50 45.19 / p95 48.22 ms on the Origin (server-side latency totaled 40.72 / 43.33 ms and the rest was 4.52 / 5.19 ms).

This measurement shows three things.

- In (a) on the Cache, the response to a CREATE for a name that was not found was short at p50 0.39 ms, and then about 1 second (p50 1,003 ms) passed before cifs.ko issued the next request. During that time no request was sent to the ONTAP CIFS server. The spread of 0 to 1 second in the detection time (min 36.7, p50 501, max 1011 ms) corresponds to this interval. The about one second appeared in client-side latency, not in server-side latency.
- Server-side latency of NOT_FOUND was shorter on the Cache (p50 0.39 ms) than on the Origin (p50 3.56 ms). The VM is in the same Google Cloud Region as the Cache (Google Cloud NetApp Volumes), and the Origin (FSx for ONTAP) is beyond the VPN, which matches the difference in round-trip time (the gap is about 3.2 ms; ping at the start of the 2026-12-19 measurement was 3.2 to 5.6 ms, and the count was not recorded). No measurement split server-side latency into the network round trip and ONTAP processing, so the whole gap cannot be attributed to the round trip. The 0.39 ms is the interval from an SMB2 request to its response, a different interval from the TCP connect and close times in "Round-trip time".
- Server-side latency of a successful CREATE on the Cache (the first one after a write) was p50 13.12 ms, and the p95 of (b), 13.32 ms, is at the same level. It is presumed to include the time the Cache took to query the Origin, but the traffic between the Cache and the Origin is not visible from the VM, so this is not confirmed.

What is not shown is whether the interval of about one second comes from `actimeo=1` (`actimeo` was not changed in this capture; on 2026-12-18 it did not change with `actimeo=0` and others), a check with a different writer period, and other options such as `closetimeo`.

### Reading many small files

The Cache values in this section are capped by the performance setting of the Google Cloud NetApp Volumes pool in the conditions above about 1,030 RPC per second. Do not read them as the performance or limit of FlexCache itself.

> **Performance setting note**: The Cache in this section is on a storage pool with an IOPS limit of 1,024. `gcloud netapp storage-pools describe` returned service level FLEX, `customPerformanceEnabled true`, `totalIops 1024`, and `totalThroughputMibps 64`, and `qos policy-group show` in ONTAP showed the shared policy `0-1024IOPS,64MB/s` on the SVM. The Cache conditions where RPCs ÷ total time was capped at 1,030 to 1,043 RPC/s are find and cat at concurrency 8 and 32 with `actimeo=0`, and the warm cat at concurrency 1, 8, and 32 with the default attribute cache. For example, cat at concurrency 8 and 32 with `actimeo=0` took 97.14 to 97.15 seconds in total, both cold and warm. The same operation on the Origin (FSx for ONTAP) grew from 196.6 to 775.4 files/s from concurrency 8 to 32, so the cap appears to come from the pool setting on the Cache side, not from the client or the VPN. The same procedure with a raised pool is in "The same reads with a raised pool performance setting" below.

Conditions: 2026-12-19, one run per condition. The Origin is a UNIX volume (NFS) on FSx for ONTAP 9.19.1P4D3, the Cache is a FlexCache on Google Cloud NetApp Volumes 9.19.1P5, and the client is an e2-small with NFSv3. The pool is at 1,024 IOPS / 64 MiB/s.

| Item | Content |
|---|---|
| Data | 10,000 random files of 4 KiB (100 directories × 100), created on the Origin with 8 threads in 76.1 seconds. Bad files (size other than 4096, or unreadable): 0 |
| Cold | A new FlexCache volume (100 GB) per condition, mounted without any read after creation, and the first pass is measured. `sync; echo 3 > /proc/sys/vm/drop_caches` was run before every pass |
| Warm | The second pass against the same Cache. The client cache was dropped, and the data pulled in by the first pass remains in the Cache volume |
| Mount | `vers=3,actimeo=0,nosharecache` for `actimeo=0`. `vers=3,nosharecache` for the default attribute cache (kernel defaults acregmin=3, acregmax=60, acdirmin=30, acdirmax=60). The same options for direct reads on the Origin |
| cat-equivalent read | Without listing the directory, Python does open, read to EOF, and close on fixed names and times each file. At concurrency 8 and 32, threads take the next file from a shared counter. The time per file at higher concurrency includes the waits between threads and the wait caused by the IOPS limit of the pool (p50 ≈ concurrency ÷ files per second) |
| find | `find` is `os.scandir(path)` plus `DirEntry.stat()` (an lstat of the full path; with `actimeo=0` every element of the path is revalidated with a GETATTR each time, so about 7 GETATTRs per file; run only with `actimeo=0`). `findfd` opens the directory fd and uses `os.scandir(fd)` plus `fstatat` (the same calls as find(1)). `findbin` is `find <dir> -type f -printf .` (total time only) |
| Counting RPCs | The per-operation difference of `/proc/self/mountstats` (the same numbers as `nfsstat -c`; it matched the difference of `/proc/net/rpc/nfs`). The READ column of the find family is READDIRPLUS |

The results with `actimeo=0` are as follows (pool at 1,024 IOPS / 64 MiB/s).

| Operation | Where | Total (s) | files/s | Per file p50 / p95 / p99 (ms) | RPC total |
|---|---|---|---|---|---|
| find (path lstat) | Cold Cache | 68.85 | 145.2 | 8.73 / 14.23 / 19.89 | 71,000 (GETATTR 70,597) |
| find (path lstat) | Warm Cache | 68.82 | 145.3 | 8.74 / 15.93 / 19.83 | 71,000 |
| find (path lstat) | Origin | 294.8 | 33.9 | 29.02 / 29.65 / 30.04 | 70,900 (GETATTR mean 4.07 ms) |
| findfd | Cold Cache | 29.78 | 335.8 | 0.83 / 8.55 / 17.9 | 31,000 |
| findfd | Warm Cache | 29.77 | 335.9 | 0.83 / 8.71 / 18.22 | 31,000 |
| findfd | Origin | 133.49 | 74.9 | 12.92 / 13.23 / 13.45 | 30,900 |
| findbin | Cold Cache | 3.13 | 3,196 | - | 1,516 |
| findbin | Warm Cache | 0.98 | 10,157 | - | 1,516 |
| findbin | Origin | 6.17 | 1,622 | - | 1,415 |
| cat, concurrency 1 | Cold Cache | 181.81 | 55.0 | 17.99 / 18.69 / 25.4 | 100,000 (GETATTR 69,797, ACCESS 10,102, LOOKUP 10,101, READ 10,000) |
| cat, concurrency 1 | Warm Cache | 97.11 | 103.0 | 9.9 / 19.22 / 21.45 | 100,000 |
| cat, concurrency 1 | Origin | 374.7 | 26.7 | 37.15 / 39.38 / 42.09 | 100,000 |
| cat, concurrency 8 | Cold Cache | 97.14 | 102.9 | 79.23 / 138.41 / 161.17 | 100,000 |
| cat, concurrency 8 | Warm Cache | 97.14 | 102.9 | 79.84 / 99.32 / 100.11 | 100,000 |
| cat, concurrency 8 | Origin | 50.86 | 196.6 | 40.53 / 42.29 / 44.24 | 100,000 |
| cat, concurrency 32 | Cold Cache | 97.15 | 102.9 | 310.09 / 340.08 / 359.56 | 100,000 |
| cat, concurrency 32 | Warm Cache | 97.14 | 102.9 | 309.9 / 349.75 / 360.19 | 100,000 |
| cat, concurrency 32 | Origin | 12.9 | 775.4 | 40.84 / 44.26 / 47.49 | 100,000 |

The results with the default attribute cache are as follows (pool at 1,024 IOPS / 64 MiB/s).

| Operation | Where | Total (s) | files/s | Per file p50 / p95 / p99 (ms) | RPC total |
|---|---|---|---|---|---|
| findfd | Cold Cache | 3.71 | 2,694 | 0.0 / 0.01 / 0.03 | 403 (READDIRPLUS 200, ACCESS 102, LOOKUP 101) |
| findfd | Warm Cache | 0.29 | 33,913 | 0.0 / 0.01 / 0.02 | 403 |
| findfd | Origin | 1.43 | 6,974 | 0.0 / 0.0 / 0.02 | 303 |
| findbin | Cold Cache | 2.87 | 3,486 | - | 407 |
| findbin | Warm Cache | 0.28 | 36,044 | - | 407 |
| findbin | Origin | 1.43 | 7,016 | - | 306 |
| cat, concurrency 1 | Cold Cache | 186.25 | 53.7 | 18.4 / 19.12 / 27.23 | 30,206 (ACCESS 10,102, LOOKUP 10,101, READ 10,000, GETATTR 3) |
| cat, concurrency 1 | Warm Cache | 28.96 | 345.3 | 1.07 / 8.49 / 17.5 | 30,203 |
| cat, concurrency 1 | Origin | 131.63 | 76.0 | 13.0 / 13.49 / 20.8 | 30,205 |
| cat, concurrency 8 | Cold Cache | 30.91 | 323.6 | 25.03 / 30.5 / 35.51 | 30,510 |
| cat, concurrency 8 | Warm Cache | 29.38 | 340.4 | 20.22 / 30.55 / 40.17 | 30,614 |
| cat, concurrency 8 | Origin | 17.15 | 583.1 | 13.34 / 14.62 / 22.36 | 30,534 |
| cat, concurrency 32 | Cold Cache | 30.43 | 328.6 | 94.4 / 140.12 / 168.93 | 31,654 |
| cat, concurrency 32 | Warm Cache | 30.99 | 322.6 | 90.36 / 139.89 / 150.16 | 32,258 |
| cat, concurrency 32 | Origin | 4.93 | 2,027 | 13.61 / 22.81 / 24.4 | 32,943 |

This measurement shows three things within the range observed.

- A cold cat at concurrency 1 took about 18 ms per file regardless of the attribute cache setting (181.8 seconds with `actimeo=0`, 186.3 seconds with the default). The RPCs were 10,000 each of LOOKUP and READ, which matches LOOKUP (about 8.4 ms) and READ (about 4.2 ms) in "RPC breakdown of an NFS read".
- For one read of one file, `actimeo=0` used about 3.3 times the RPCs of the default (100,000 against 30,206). The difference is almost all GETATTR (about 69,800 against 3).
- With the default attribute cache, the difference between cold and warm for the find family was 3.71 seconds against 0.29 seconds (findfd). With `actimeo=0` it hit the limit, and the same values of 68.85 and 68.82 seconds show no difference.

What is not shown is the absolute value of files/s on the Cache. As the note above says, many conditions were capped by the 1,024 IOPS of the pool, and the Cache values at concurrency 8 and 32 with `actimeo=0` are neither an effect of concurrency nor a limit of FlexCache. Whether `findfd` and others in the 1,024 IOPS condition reached the pool limit was not confirmed individually (the judgment comes from RPCs ÷ time).

### The same reads with a raised pool performance setting

Conditions: 15:03 to 15:08 on 2026-12-19, with the pool at 8,192 IOPS / 128 MiB/s. The same data set as in "Reading many small files" was re-created on the Origin (93.7 seconds with 8 threads, 10,000 files confirmed). The Cache was newly created per condition and measured without any read after creation. The mount and `drop_caches` are the same. The cat-equivalent read was measured once per condition with 0 bad files.

The pool was updated between 14:52 and 15:26 Japan time on 2026-12-19 with `gcloud beta netapp storage-pools update … --total-iops=… --total-throughput=…`.

- Specifying 8,192 IOPS with 512 MiB/s failed after about 80 seconds, and 4,096 IOPS with 256 MiB/s failed after about 110 seconds. Both gave the same error: `unavailable: "The zone's resource pool is currently exhausted with specific constraints. Please try a different zone or resource configuration."` After the failures the pool was READY and its values stayed at 1,024 / 64.
- 2,048 IOPS with 128 MiB/s succeeded (about 40 seconds). Raising only IOPS to 4,096 and then 8,192 each succeeded (about 20 seconds each, with the throughput kept at 128). The final setting was 8,192 IOPS / 128 MiB/s, which did not reach the planned 512 MiB/s. The throughput was set to 128 MiB/s because, for reads of 4 KiB files, 8,192 IOPS × 4 KiB = 32 MiB/s is below 128 MiB/s, and IOPS was assumed to be the limit.
- The QoS policy of the SVM changed automatically to `0-8192IOPS,128MB/s` (shared) after the pool update. No manual change was needed.
- Between 15:25:51 and 15:26:12 the pool was set back with `--total-iops=1024 --total-throughput=64`. Describe showed READY with 1,024 / 64, and the QoS policy of the SVM also returned automatically to `0-1024IOPS,64MB/s`.
- The cost, at the list price on Google's public pricing page (the Flex zonal custom performance table, retrieved on 2026-12-19; the table switches by region and the Tokyo values were not confirmed), is $0.000023288 per IOPS-hour for IOPS and $0.002191781 per (MiB/s)-hour for throughput. The first 1,024 IOPS and 64 MiB/s are included in the pool price. The difference was (8,192 − 1,024) × 0.000023288 + (128 − 64) × 0.002191781, about $0.307 per hour. For the about 28 minutes the pool stayed raised, that is about $0.14. The price shown in the console was not checked.

The results are as follows.

| Attribute cache | Concurrency | Where | Total (s) | files/s | Per file p50 / p95 / p99 (ms) | RPC total |
|---|---|---|---|---|---|---|
| `actimeo=0` | 8 | Cold Cache | 34.18 | 292.5 | 27.81 / 33.49 / 37.36 | 100,000 |
| `actimeo=0` | 8 | Warm Cache | 11.68 | 855.9 | 9.73 / 19.17 / 23.94 | 100,000 |
| `actimeo=0` | 8 | Origin | 59.56 | 167.9 | 47.19 / 49.3 / 51.59 | 100,000 |
| `actimeo=0` | 32 | Cold Cache | 17.20 | 581.5 | 55.28 / 78.29 / 87.24 | 100,000 |
| `actimeo=0` | 32 | Warm Cache | 11.70 | 855.0 | 38.83 / 57.39 / 61.03 | 100,000 |
| `actimeo=0` | 32 | Origin | 14.99 | 667.2 | 47.48 / 50.98 / 57.72 | 100,000 |
| Default | 8 | Cold Cache | 34.34 | 291.2 | 27.97 / 33.78 / 38.86 | 30,518 |
| Default | 8 | Warm Cache | 3.21 | 3,111.6 | 1.04 / 8.83 / 17.22 | 30,572 |
| Default | 8 | Origin | 18.14 | 551.2 | 14.26 / 15.55 / 23.9 | 30,536 |
| Default | 32 | Cold Cache | 17.25 | 579.9 | 55.6 / 79.06 / 89.29 | 30,815 |
| Default | 32 | Warm Cache | 3.31 | 3,021.6 | 9.53 / 24.4 / 29.24 | 31,239 |
| Default | 32 | Origin | 4.74 | 2,108.2 | 13.16 / 21.83 / 23.2 | 32,941 |

- The RPC breakdown for the Cache with `actimeo=0` was GETATTR about 69,700, LOOKUP 10,101, ACCESS about 10,200, and READ 10,000. For the default Cache, it was GETATTR 0 to 1, LOOKUP 10,101, ACCESS 10,400 to 11,100, and READ 10,000.
- The values in this table are also values under the pool setting of 8,192 IOPS / 128 MiB/s and are not a limit of FlexCache. The pool setting differs from that of the table in "Reading many small files".
- The direct Origin values from the same time window differed from the values in "Reading many small files" (59.56 against 50.86 seconds at concurrency 8 and 14.99 against 12.9 seconds at concurrency 32 with `actimeo=0`). Each was one run, and the spread was not measured.

This measurement shows three things.

- The Cache with `actimeo=0` (cold and warm, concurrency 8 and 32) that was capped at 97 seconds at 1,024 IOPS shrank to 11.7 to 34.2 seconds at 8,192 IOPS. Only the value changed in the same procedure, so the cap in the 1,024 IOPS condition comes from the pool setting.
- From the cold concurrency 8 (292 files/s) to the cold concurrency 32 (581 files/s), files/s roughly doubled and did not quadruple. The values were almost the same for `actimeo=0` and the default. The limit for cold reads looks like the round trip to the Origin, not the attribute cache (inference, not confirmed).
- The warm default attribute cache reached around 3,000 files/s (about 31,000 RPCs in about 3.2 seconds), about 9 times the about 340 files/s in the 1,024 IOPS condition.

One point is not confirmed. The warm `actimeo=0` Cache gave about 855 files/s (about 8,560 RPC per second) at both concurrency 8 and 32, and did not increase with concurrency. 8,560 exceeds the setting of 8,192. QoS may count only some kinds of RPC (for example, READ, LOOKUP, and ACCESS without GETATTR are about 30,000 RPCs in 11.7 seconds, about 2,570 IOPS), but this was not confirmed. What is not shown is throughput (512 MiB/s could not be obtained, and 128 MiB/s is not the limit for 4 KiB files), sizes other than 4 KiB, more than 10,000 files, concurrency above 32, and other service levels.

### Clocks of the two VMs

Rows 3 and 6 compare the writer's and the reader's timestamps, which come from two VMs. Both synchronized to NTP with chrony and showed a
difference under 1 ms from their own NTP source. The NTP error itself was not measured, so allow a few
ms of error. When you compare rows whose clock columns differ (a same-VM row and a two-VM row), check
this error and the difference in the read method column.

## Points to check by use case

For each use case, the table gives the points to check and how this measurement handles them. The sources are public documents and a blog post from NetApp and Google Cloud, read in full on 2026-12-19. The content is a summary.

| Use case | Points to check | How this measurement handles it |
|---|---|---|
| Many small files | Time per file, files per second, the number of metadata operations (lookup, getattr, readdir), and the difference between Cache hits and misses | Measured in "Reading many small files" and "The same reads with a raised pool performance setting". A cold cat took about 18 ms per file, with 10,000 each of LOOKUP and READ. `actimeo=0` used about 3.3 times the RPCs of the default |
| Large files | Throughput, the size of the Cache, the throughput limit per service level, and the VPN bandwidth on a miss | Not measured. Only the conditions are written |
| Reading right after a write | The time until it is readable after the write is committed on the Origin, and whether write-back is used | 64 B measured over NFS and SMB ("Measured values", "RPC breakdown of an NFS read", "Write times with Google Cloud NetApp Volumes as the Origin", "Where the delay occurs") |
| Reading from a remote site | The distance between the Cache and the client, and the delay of the first access (a miss) | Only one pair within one Region. A remote site was not measured |

### Many small files

- The NetApp FlexCache [overview](https://docs.netapp.com/us-en/ontap/flexcache/index.html) describes the main target as data that is read repeatedly, and says it reduces the cost of WAN latency and bandwidth. From ONTAP 9.9.1 on, the Cache keeps a list of files that do not exist and reduces queries to the Origin. It describes this as useful for searches among small files. For ONTAP 9.19.1 it describes an improvement in the performance of many clients listing a small directory of about 25,000 files (2 MB or smaller) at the same time.
- A NetApp [blog post](https://www.netapp.com/blog/transform-eda-workflows-flexcache/) states that, in workloads with many small files (EDA), metadata operations account for 60 to 80% of I/O. This is a general statement from the vendor and not a measurement of this configuration.
- Correspondence with the measurement: with the default attribute cache, `findfd` over 10,000 files took 3.71 seconds cold and 0.29 seconds warm (a condition that did not reach the pool limit). Whether the improvement in ONTAP 9.19.1 shows up in the numbers of this configuration was not confirmed.
- Estimating the Google Cloud NetApp Volumes Cache: the Google Cloud NetApp Volumes [planning page](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/plan-flexcache-volumes) says the size of the Cache should be 10 to 15% of the Origin, that more than 15% is not needed for performance, and that more than 30% can lower it. It says performance is decided by Cache hits (low latency), misses (which depend on the throughput and latency between the Cache and the Origin), and writes (all go to the Origin and depend on the network between the Cache and the Origin), and that misses can be eased with prefetch.

### Large files

Not measured. Only the points to check are written.

- The Google Cloud NetApp Volumes [planning page](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/plan-flexcache-volumes) describes the throughput limit as 64 KiB/s per GiB of capacity for Premium and 128 KiB/s per GiB for Extreme. The pool in this measurement is Flex, a custom performance scheme in which IOPS and throughput are specified separately. The formula for the Flex limit was not confirmed on this page.
- The points to check are the size of the Cache (10 to 15% of the Origin), the throughput of the pool (64 or 128 MiB/s in this measurement), the VPN bandwidth on a miss (four tunnels; the bandwidth per tunnel was not measured), and the latency between the Cache and the Origin.
- For reads of 4 KiB files, 8,192 IOPS × 4 KiB = 32 MiB/s is below the throughput setting of the pool (128 MiB/s). For large files, throughput rather than IOPS may be the limit, but this was not confirmed.

### Reading right after a write

- The NetApp write-back [use cases](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-use-cases.html) say that the number of WRITEs between OPEN and CLOSE matters more than the file size. Small files have few WRITEs and are not suited to write-back. CREATE, OPEN, CLOSE, and similar operations are processed on the Origin and cross the WAN. It says that a use case that reads right after a write is at a disadvantage with write-around and is suited to write-back (ONTAP 9.15.1 or later).
- Correspondence with the measurement: on 2026-12-18, when writing 64 B new files one at a time, the fsync with write-back (p50 9.18 ms) was longer than with write-around (4.56 ms). "Until readable on the Origin after a write on the Cache" was 59.21 ms with write-back and 50.67 ms with write-around. The statement that write-back suits reading right after a write was not confirmed under this condition.
- On 2026-12-19, the time from a write to the Origin until the read on the Cache was p50 19.88 ms over NFS with FSx for ONTAP as the Origin, and p50 49.5 ms with Google Cloud NetApp Volumes as the Origin.

### Reading from a remote site

- The points to check are the distance between the Cache and the client, and the delay of the first access (a miss). NetApp describes the main purpose of FlexCache as reducing the cost of WAN latency and bandwidth (the overview above).
- Correspondence with the measurement: AWS and Google Cloud were both in Tokyo, and ping from the VM to FSx for ONTAP was 3.2 to 5.6 ms (at the start of the 2026-12-19 measurement; the count was not recorded). Values at a remote site or with higher latency were not measured. Among the RPCs of a cold read, LOOKUP and READ include a round trip to the Origin ("RPC breakdown of an NFS read"). Their times are expected to grow as the round trip gets longer, but this was not confirmed.

## What was not measured

<!-- spoke-checked: gcnv -->
<!-- spoke-checked: protocol -->

| Question | Reason category | Note |
|---|---|---|
| The content of the traffic between the Cache and the Origin | Technically difficult | It is not visible from the VM, so it was not measured. The packets on the VM show only the traffic between the VM and each LIF |
| Statistics of the ONTAP on the Google Cloud NetApp Volumes Cache side (RPC times, `flexcache_per_volume`) | Technically difficult | REST returned 400 and the CLI proxy returned `unable to parse command`, so they could not be obtained. On the FSx for ONTAP side, `flexcache_per_volume` returned 404 in REST and `statistics` returned 403 |
| The round-trip time to the ONTAP node of Google Cloud NetApp Volumes | Technically difficult | The NAS LIF of Google Cloud NetApp Volumes does not respond to ICMP. The TCP connect time may not be the round trip to the ONTAP node |
| Values at a remote site or with higher latency | Out of scope | One measurement with AWS and Google Cloud both in Tokyo |
| Reads of large files, and throughput | Time | Only reads of small files (4 KiB) were measured. Throughput is tracked in [Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) |
| More than 10,000 files, sizes other than 4 KiB, and concurrency above 32 | Time | The small-file reads covered only 10,000 files of 4 KiB at concurrency 1, 8, and 32 |
| Pool throughput above 128 MiB/s | Technically difficult | Specifying 512 MiB/s failed with `resource pool is currently exhausted` |
| Which kinds of operations QoS counts (why about 8,560 RPC/s exceeded the setting of 8,192 IOPS) | Time | Not confirmed |
| Whether `findfd` and others in the 1,024 IOPS condition reached the pool limit, checked individually | Time | The judgment comes from RPCs ÷ time (about 1,030 RPC/s) |
| Higher concurrency for the visibility of 64 B writes | Time | The 64 B measurements use concurrency 1 |
| With write-back: large files, repeated writes to the same file, concurrency, SMB, reads of many small files | Time | The write-back measurement covers only writing 64 B new files over NFS one at a time |
| For the visibility of writes (64 B), NFS with the default `actimeo`, and NFS with mount options other than `actimeo=0` | Out of scope | NFS with 64 B used `actimeo=0` only. Tracked in [Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254). The spread of about one second over SMB did not change with `actimeo=0`, `noserverino`, or `nosharesock`. The reads of many small files were measured with both `actimeo=0` and the default |
| Whether the interval of about one second comes from `actimeo`, a check that changes the SMB writer's period, and other SMB mount options such as `closetimeo` | Time | `actimeo` was not changed in the 2026-12-19 capture. The explanation of the shape of the spread was not checked with a different period |
| Changing an unauthenticated cluster peer to use authentication with `cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` | Time | It needs the same passphrase to be placed on both sides, so it was not run |
| The behavior of the API and CloudFormation without the resource policy of the secret | Time | The secret at measurement time had the policy |
| The cause of the spread (4 to 12 minutes) until the AWS API shows available | Time | The update interval of the AWS API state was not confirmed in public documentation |
| The condition under which an SVM peer created from ONTAP appears in the AWS describe | Time | It did not appear under the two conditions whose watching time is on record (about 5 minutes and 2 minutes 45 seconds) |
| Kerberos on the Origin side (FSx for ONTAP), and Kerberos for `smbclient` | Time | Kerberos was measured on the Cache only |
| The minimum set of ports needed to join AD | Time | It was confirmed only with 15 kinds allowed together |
| Why the total server-side latency of `smbclient` increased after joining AD | Time | Not confirmed |
| Multiple domains and trusts, and large loads over SMB joined to AD | Out of scope | One domain, 64 B measurements only |
| With Google Cloud NetApp Volumes as the Origin: SMB, concurrency, sizes other than 64 B, and the time of the write to the Cache itself (including the transfer to the Origin) | Time | Only NFS with 64 B, timed from after the write completed |
| FPolicy and auditing on the Cache | Out of scope | Tracked in [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) |
| Other Regions, other service levels, and SnapMirror | Out of scope | |

## Related documents

| Document | Contents |
|---|---|
| [When an S3 Access Point write becomes visible on the cache](flexcache-s3ap-visibility.md) | Two FSx for ONTAP file systems, VPC peering, client in the same subnet |
| [Inheritance record](../../ja/verification/flexcache-security-style-inheritance.md) (Japanese) | Security style inheritance at Cache creation (two FSx for ONTAP file systems) |
| [Setup procedure with screenshots](../../ja/verification/crosscloud-flexcache-setup-procedure.md) (Japanese) | Building this configuration from creating the Google Cloud project to teardown, with screens |
| [All directions](cross-protocol-directions.md) | Every write and read direction across S3, NFS, and SMB |
| [Verification status](../verification-status.md) | The stage of each claim |
| [Connectivity to other clouds](../multi-cloud-connectivity.md) | The path between AWS and other clouds |

---

<!-- lang-switcher:start -->
🌐 [日本語](../../ja/verification/flexcache-gcnv-data-path.md) | [English](flexcache-gcnv-data-path.md) | [🏠 Repository home](../README.md)
<!-- lang-switcher:end -->
