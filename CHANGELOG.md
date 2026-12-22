# Changelog

Notable additions and corrections. Follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

**Record every stage change here, in both directions.** This repository restates facts it does not
own — support status, limits, Region coverage — and a reader who designed against an earlier version
needs to know which claim moved and why. A claim that was lowered matters as much as one that was
raised: the first tells a reader to stop relying on something.

Entries begin at the point this file was added. Anything earlier is in `git log`, which is where it
was recorded at the time; back-filling it now would be writing history from the diffs rather than
from what was known.

## [Unreleased]

### Added

- **The performance specification the file-system article cites was read again on 2026-12-22, and the stale readings are dated rather than deleted.** `throughput-capacity-burst-and-baseline.md` gains a section with the maximum write throughput of second-generation Single-AZ (2,048 MBps per HA pair), the NVMe cache of the first-generation 2048 MBps row for the other Regions (3,600 GB), the second-generation 1,536 row, the Price List re-read of $2.013 per MBps-month, and the mismatch between the page's NVMe column and the `external-cache` result of 1,536. Dated notes on the 2.60x and 2.05x readings are added to `performance-expectations.md` (JA and EN), `perf-matrix-results.md` and `block-protocol-aws-feedback-status.md` (JA and EN); the performance testing guide (JA and EN) gains a three-step procedure for telling the S3 API path, Amazon S3 and Amazon S3 Files ceilings apart. Stage: documented for the page values; no measured value changed.

- **The verification record of the four directions (JA and EN) and the architecture page (JA and EN) now carry details that the rewritten FlexCache article no longer holds.** Added to `cross-protocol-directions.md`: the `actimeo=60` row (0.05 ms, kernel cache hit) marked as a statement in the 2026-08-10 article with no measurement record here; the third reason for measuring NFS first, with its missing source stated; and what the two NetApp pages say, re-read on 2026-12-22 (set `-is-s3-enabled` before creating the bucket and disable write-back; NAS buckets on a cache need ONTAP 9.18.1 for FlexGroup origins and 9.20.1 for FlexVol origins). Added to `architecture.md`: the EDA tool names, the media and VFX NetApp reference, and the one-line life-sciences, manufacturing and IoT examples, noted as statements from the article. No stage changed, no heading was renamed, and no probe string of another repository is touched.
- **The multi-cloud connectivity page (JA and EN) links the Adoption Playbook note that sets the Azure NetApp Files entrances beside S3 Access Points and FlexCache.** One row in the related-documents table. No claim, probe string or heading on the page changed.
- **The image leak gate reads only the changed images on a pull request.** CI used to OCR every tracked image on each run, about 7.5 minutes for 86 files. A pull request now passes `--base origin/<base>` and reads the images it adds, modifies or renames (deleted images and non-image files are skipped); a pull request that changes no image prints "no changed images" and passes. A push to main still runs `--all`, and the new `image-leak-full-scan.yml` runs it every Monday and on demand, so an image no pull request touches is still read. Tesseract stays installed on every run: the same job's tests need it, and the gate fails rather than skips when it is missing.
- **An OCR gate over the images under `docs/`** (`make images`, `scripts/check_image_leaks.py`). Console
  text is pixels, so no text gate here could see a resource ID or an address in a screenshot. The gate
  reads each image at native size and at 2x with `eng+jpn` and fails on 12-digit numbers, AWS-style
  IDs, UUIDs, IPv4 addresses outside the documentation ranges, e-mail addresses, Cloud Shell prompts,
  ARNs with an account and the terms in an optional local deny list; documented placeholders pass. It
  fails, rather than skips, when tesseract or a way to make the 2x copy is missing. CI runs it with
  `--all`; `--selftest` proves it fails on a planted image and passes on a placeholder-only one.
- **Screenshot-based setup procedure for the FlexCache between FSx for ONTAP and Google Cloud NetApp Volumes (Japanese only).** `docs/ja/verification/crosscloud-flexcache-setup-procedure.md` walks through the Google Cloud project, Private Service Access, the ONTAP-mode storage pool, HA VPN and the AWS Site-to-Site VPN, the passphrase, cluster and SVM peers, FlexCache creation, an NFS check, and the teardown order, with 30 masked console screenshots, including the AWS console route for creating the cluster peer. It records one run in one environment and carries no measured values; it links to the verification record for those. Where later runs corrected the procedure (the Private Service Access peering service name, creation times, the SVM peer state delay), each correction is marked in place. Linked from the verification index and from the Related documents of the verification record, in Japanese and English.

- **Google Cloud NetApp Volumes FlexCache verification record extended with the measurements of 2026-12-19 (one run per
  condition), in Japanese and English.** Authenticated cluster peers through the AWS API, the console
  and CloudFormation; the RPC breakdown of a cold NFS read on the Cache (9 RPCs, response times
  totaling p50 18.30 ms); Google Cloud NetApp Volumes as the Origin with FSx for ONTAP as the Cache over NFS (p50 49.5 ms);
  SMB joined to Active Directory with NTLMv2 and Kerberos; the split of the SMB delay into server-side
  and client-side latency (the interval of about one second appears in client-side latency); reads of
  10,000 files of 4 KiB at concurrency 1, 8, and 32, with the pool IOPS cap stated beside every Cache
  value; and a use-case section. **Stage changes:** the rows for the RPC breakdown, concurrency for
  small-file reads, `actimeo` for reads, the server-side share of the SMB spread, Active Directory
  SMB, and the direction with Google Cloud NetApp Volumes as the Origin leave the not-measured table. The row on data lost
  when a write-back Cache fails is removed because no source states it. Dates of 2026-12-17 are Japan
  time.

- **AWS Interconnect – multicloud Region pairs refreshed to AWS's list of 2026-12-06, in the Japanese
  and English cross-cloud connectivity pages.** Azure moves from Preview to GA (three pairs: us-east-1,
  eu-central-1, ap-southeast-2; the us-west-1 pair is gone from the list). Google Cloud gains
  ap-northeast-1 (Tokyo), making nine pairs, so **Tokyo is now paired and Osaka is still in no CSP's
  pairs**. OCI is unchanged at one pair. The Azure-side service still has only blog sources, now dated
  as "AWS announcement checked, Microsoft primary source unconfirmed".
- **OCI NetApp Storage Service recorded as announced, not yet available** (announced 2026-09-29; GA
  planned within 12 months, Regions unpublished, forward-looking-statements disclaimer). OCI File
  Storage is unchanged.

- **Multipart size boundaries and write throughput through an S3 Access Point with
  `NetworkOrigin=Internet`, recorded as a sample run on one configuration** (2026-10-07, ap-northeast-1,
  first generation, 128 MBps). Two new claims at verified, each qualified by its run count: a part of
  exactly 5 GiB passes and 5 GiB + 1 byte fails, the +1 MiB failure surfacing on the client as a
  connection error rather than an S3 error response; and NFS direct write reached 124.4 to 125.5 MiB/s
  while `aws s3 cp` through the access point gave 16.4 to 49.1 MiB/s, one run per concurrency. A whole
  object of exactly 50 GiB succeeded with a 2,513-second `CompleteMultipartUpload`. **The over-50 GiB
  judgement at `CompleteMultipartUpload` was not observed** — the test was rejected by the part limit
  first — so the existing 50 GiB row keeps its stage. Record:
  `docs/ja/verification/s3ap-multipart-internet-origin.md`.

- **What drops the block sequential-read figure is a write, not elapsed time — and the 4 KiB random
  read scales exactly with the provisioned SSD IOPS while the sequential read ignores it.** Three
  claims move to verified and one open item is closed as "not the policy". On one fill: three
  full-device reads held 2,263.8 / 2,267.5 / 2,268.4 MB/s (0.2%), **thirty minutes idle changed
  nothing** (2,258.5), and **a 300-second 4 KiB random write dropped it to 1,272.8**; refilling
  restored 2,235.4. So F-8's "time or other activity" is settled: reads and elapsed time do not cool
  it. Changing only the provisioned IOPS gave 131,413.5 at 200,000 and **66,016.9 at 100,000** — ratio
  1.990, and 0.657 / 0.660 of the setting at both points — while the sequential read stayed at
  2,265.7. **The reversal control is missing**: raising it back is refused for six hours, because a
  provisioned-IOPS change counts as a storage-capacity update. **This does not explain the
  cross-deployment 131k / 203k / 242k spread** — every deployment used 200,000, and F-6's 203,730 is
  102% of it, so that figure was not disk-limited and the two are bound by different things.
  Switching the policy mid-run leaves the 4 KiB random read flat (132,044.8 across three policies
  against 131,413.5 for `queue-depth` alone), which closes the last piece of the F-7 withdrawal.
  **The warm ceiling is per client**: two clients reading the same namespace simultaneously gave
  2,040.69 + 2,163.86 = 4,204.55 MB/s, 1.86× one client's 2,265.7, which is why nothing on the
  storage side was saturated. What binds a single client is not measured.

- **The GitHub links in blog drafts are now resolved by a gate (`make blog-links`), anchors
  included.** An article is the only path most readers have into the verification record, and
  **nothing checked those 48 links.** `check_links.py` skips `.private/` deliberately — the drafts are
  gitignored, so a clone without them is normal — which left a document rename able to break every
  inbound link while every commit gate stayed green. The anchor case is the one worth most: the file
  still resolves, GitHub serves the page from the top, and the reader is never told that the sentence
  they were sent to verify has been renamed away. All 48 currently resolve. **Two failure modes are
  encoded because both were committed while writing the checker**: comparing a sibling's path against
  *this* checkout reported four correct links as broken and produced a plan to "fix" them, so the
  repository name now decides which root a link resolves against; and re-deriving the anchor slug
  reported two live anchors as misses, so `check_links.slugify` is imported rather than rewritten —
  GitHub turns each whitespace character into its own hyphen without collapsing runs, which is why
  `（1 / 4 / 8 台）` becomes `1--4--8-台`. A pinned ref and an absent sibling checkout are reported as
  not checked rather than counted as passes, and **drafts present with zero links found fails**: that
  is the reader breaking, not an absence of links.

- **ONTAP's per-LIF counters can now be read from the runbook (`lif-counters`), and the ANA client
  template deploys RHEL as well as the rebuild.** Both exist for one reason: every ANA figure recorded
  so far is a client-side total, and **a total that fails to grow when a second path is added is
  consistent with two opposite findings** — the policy never used that path, or it used it and the
  ceiling is somewhere else. The counters separate them; `queue-depth` aggregating reads by 1.73× while
  leaving writes inside 1.5% is the case that needs them. They are cumulative, so they are sampled
  before and after a workload, and **a table with no rows exits non-zero rather than printing nothing**:
  "the table exists and is empty" and "this version has no such table" look identical once summed and
  mean opposite things. RHEL comes from the same template as Rocky at the same minor version, because
  "Rocky 9.7 stands in for RHEL 9.7" has been an assumption throughout, and a different minor version
  would measure the version gap instead of the distribution. `teardown.sh` names both variants — it is
  the only thing that removes an instance carrying a public IP and, for RHEL, a per-hour licence fee.

- **Seven words this repository invented were replaced with ordinary Japanese, and `make audit` now
  rejects them** under a `coinage` category. A reader found them; no check did. `段`, used for a
  throughput-capacity tier, had reached **84 occurrences and was recorded in the glossary as the
  translation of "tier"** — once a coinage is in the glossary it stops looking like one, so the
  glossary row was the actual fix. It is now `指定値` for the value and `構成` for the file system at
  that value. Also replaced: `折れない` (a curve does not 折れる) → `比例が崩れない`, `崩落` → <!-- allow:coinage -->
  `急落`, `ラダー` → `台数試験`, `同じ帯` → `同じ範囲`, `器具` → `測定ツール`, and the calques <!-- allow:coinage -->
  `天井に座る` / `ポートに乗る`. <!-- allow:coinage -->
  **The ordinary senses of the same characters are untouched** — `前段`, `段階`, `手段`, `1,000 段`
  for directory depth, `4 段の引用符`. That distinction is why the rule is a list of literal strings
  rather than a test for coinage in general, which does not exist. Two headings were renamed, so
  their anchors moved and the inbound links moved with them.
- **Burst-credit balance is now a required item in the measurement record, and latency percentiles
  are attributed to the side that can produce them.** Both are cited from
  `FSx-for-ONTAP-Adoption-Playbook`, which owns the judgement here: a run whose credit balance was not
  recorded does not reproduce, because a short run on a full balance measures burst and the same run on
  an exhausted one measures baseline. The balance is readable as `FileServerDiskThroughputBalance` and
  `FileServerDiskIopsBalance`, sent at a 5-minute interval unlike the other metrics.
  **This was missing from the list here**, which enumerated the conditions of a measurement and not the
  state of the file system underneath it. The 128 MBps balance is still unmeasured on this side; the
  reads landing at 297–317 MB/s warm and cold are consistent with a burst ceiling, and consistency is
  not a record of the balance.
  Volume latency is provided as total time and total operations with Sum as the only valid statistic,
  so dividing yields the period average by construction and p99 has to be measured client-side.
- **`make ja-headings` now scans files that are not committed yet.** It listed only tracked files, so
  the document that introduced the SMB preflight passed locally and failed in CI on the commit that
  added it. **A gate whose scan excludes the file being written reports on the past** — the third
  scope-truncation failure in one session, after `| head` hid an existing parameter file and after a
  narrow grep hid a documented mount command. `--others --exclude-standard` adds untracked files and
  still honours .gitignore, so `.private/` stays out; both are asserted.
- **`./runbook.sh smb-preflight` reads what an SMB mount needs, because three inferred names cost a
  run.** On 2026-09-06 the SMB measurement stalled three times and every one was the same mistake: a
  name taken from adjacent data instead of from the API that owns it. The volume's junction path was
  used as a share name (SMB addresses a **share**, a separate ONTAP object; only the hidden `c$` and
  `ipc$` exist by default, and `c$` is the SVM root with an ACL of `BUILTIN\administrator`). The SVM
  name was spelled with underscores because the volume names are — it is hyphenated. The bench account
  was assumed to exist because its secret did.
  **Two of the three report something else entirely at the client**, which is why this is a script and
  not a checklist: a missing account surfaces as `The specified network password is not correct.` and a
  missing share as `The network name cannot be found.`. Confirmed by feeding the check each of the
  three real mistakes: it fails on all three and names the cause, and passes on the working state.
  Mechanism, sources and the error-to-cause table are in
  `docs/ja/reference/limits/smb-share-and-identifier-reading.md`, and the deeper rule is stated there
  too — **an identifier is read, never derived from a sibling name.**
- **A guard against unilaterally enabling immutability (WORM) features**, copied verbatim from
  `FSx-for-ONTAP-Adoption-Playbook` on that repository's advice: stdlib-only, project-independent, and
  the single file is the whole of the supported use. **No divergence** — behaviour changes belong
  upstream, where the incident that produced it is recorded. It blocks mutating calls on SnapLock,
  S3 Object Lock, Glacier and Backup vault lock, EBS snapshot lock and `PERMANENTLY_DISABLED`, and
  lets read-only inspection through, because refusing to let an agent *look* pushes it toward guessing.
  **The wiring is what needed writing down.** `.kiro/` is gitignored, so whether a contributor wired
  it is invisible; `CONTRIBUTING.md` now carries the hook JSON and the instruction to run
  `--selftest` and check the **allow** side, not only the block side. A guard that stops ordinary work
  gets removed.
  Measured while wiring it: the copy already wired under `$HOME` here was 237 lines shorter than the
  tracked one and **let per-object COMPLIANCE retention through**. That is the same class of failure
  the upstream repository reported, found on this machine by comparing the two rather than by reading
  either.
- **`make ja-headings` enforces the noun-phrase rule for Japanese section headings**, and **22
  headings across six documents were renamed to comply.** The rule had existed in prose only, and
  every one of those headings passed every other gate. The check skips what it should: `#` and
  front-matter titles, headings with no kana, fenced blocks, a heading ending in a counter (`1 つ`)
  and one ending in an inline-code identifier — the last two were reported by an earlier version of
  the detector and were already correct. It also catches the plain past (`〜ました`), which the
  written form of the rule did not.
  **Twenty-two anchors changed with those headings.** All fourteen inbound internal links were
  updated in the same change and `make links` passes; the anchors were also checked against the
  published and unpublished article drafts, which reference none of them. A renamed anchor is worth
  naming here because GitHub serves an unknown fragment as the top of the page, so a citing document
  never learns that it broke.
- **A figure for the two ceilings a read can meet**, `s3burst-two-ceilings`, in the performance
  testing guide. The same file system, workload shape and connection count returned figures 5.5×
  apart, and the difference was whether the threads read overlapping regions. Drawn as one ceiling
  that pair is an unexplained variance; drawn as two it is the decision a measurement plan turns on.
  **It is the first figure here to meet the readability floor** rather than being carried in
  `diagram-font-debt.txt`: 880px wide at `fontSize` 16, so a reader's column receives it at 16px, and
  no in-image notes box, whose longest line would have set the canvas width. `Diagram` gained one
  `font_size` field to allow that, defaulting to the size the earlier figures were authored at so
  their generated bytes are unchanged.
- **The Region pairs are now checked against AWS's page instead of being maintained by hand.**
  `tools/check_interconnect_regions.py` retrieves
  [Regional Availability](https://docs.aws.amazon.com/interconnect/latest/userguide/region-availability.html)
  and compares it against the table in both languages, reporting an added pair, a withdrawn pair and
  a moved lifecycle as three separate findings. Run by `make interconnect-regions` and weekly by
  `.github/workflows/interconnect-regions.yml`, which files one issue and does not block a pull
  request — the change that trips it is someone else's, and a gate that can turn red on an unrelated
  pull request teaches contributors to ignore red. It is deliberately outside `make all`, recorded in
  `NOT_IN_ALL` with that reason.
  **Every way of coming back empty exits non-zero**: the request failing, the page parsing to zero
  pairs, and a document whose table cannot be found. Each was confirmed to fail before the check was
  trusted. A retrieval failure reported as "no divergence" is how this class of check goes quiet and
  stays quiet, which is the failure the Azure correction below was caused by.
- **`AWS Interconnect – last mile` is named, and separated from the three ways of building a
  cloud-to-cloud connection.** It brings a carrier circuit to AWS rather than joining two CSPs, so it
  is not in the classification tables. Documented, not measured here.
- **`docs/agent/policy-in-code.md` now states that an empty result and an unreadable source are
  different answers**, with the rule for any check added later: decide what the absence of findings
  means before writing the success message.
- **This file.**

### Changed

- **The abbreviation "GCNV" is replaced with the full name "Google Cloud NetApp Volumes" in prose, headings,
  table cells and captions (Japanese and English).** Google Cloud does not use the abbreviation. File names,
  URLs, code spans, quoted text and the sentences other repositories cite are unchanged, so no stage or claim moved.
- **Google Cloud NetApp Volumes FlexCache verification record (Japanese and English): server-side and client-side latency defined
  precisely, and the lag of the AWS API stated from its start point.** Server-side latency is the time from
  sending a request to receiving its response, excluding waiting inside the client, so it includes the
  network round trip; the earlier wording "latency on the ONTAP CIFS server side" wrongly excluded it. The
  record now says that the capture separates server-side from client-side latency but does not split
  server-side latency into the round trip and ONTAP processing. The AWS API became available 2 min 28 s to
  11 min 20 s after the Google Cloud NetApp Volumes side was created (4 min 22 s to 12 min 19 s after the AWS side was created),
  not "3 to 12 minutes after ONTAP"; the SVM peer became PEERED 1 min 24 s to 4 min 24 s after the accept.

- **The common cost baseline in `finops-s3-vs-s3ap.md` is defined by three values instead of two
  volumes, and patterns A, B and C are replaced by eight patterns, P1 to P8.** A, B and C fixed a
  monthly read volume and a monthly write volume (20 / 0, 20 / 1 and 40 / 20 TiB). Each new pattern
  is a working-set ratio, a number of reads per working-set object, and a replacement rate (churn),
  and the volumes follow from them, so a reader can tell 20 TiB read once from a tenth of it read ten
  times. P2, P3 and P4 read and write the volumes of A, P5 those of B, and P6 and P7 those of C; P1
  and P8 have no counterpart among the old three. Prices do not follow the working-set ratio; the section states the
  three premises held fixed and what would change if each were replaced. For the first-read stream
  in premise (c) it lists the items that rise (GET requests, import write) and the one that falls
  (high-performance-storage reads), and states that the net direction is not determined by the
  model. The 64 KiB first-listing figure is stated as metadata only, without the data import.
  **Twelve Japanese anchors (`#パターン-a--オブジェクト-64-kib` and the B and C forms at four sizes)
  and the twelve English ones (`#pattern-a--64-kib-objects` and the rest) no longer exist**, replaced
  by 32 headings of the form `#パターン-p4--オブジェクト-4-mib`; a link from outside this repository to
  an old anchor now opens the top of the page, because GitHub serves an unknown fragment that way,
  and none was found in this repository or three sibling repositories while links elsewhere were not
  searched.
- **`Presign` is listed as Supported in AWS's access point compatibility table, and this
  repository's presigned URL measurement agrees with it.** Opened on 2026-10-08, the table's
  `Presign` row reads Supported with no condition; the repository had recorded it as
  `Not supported`, and when it changed was not determined. The documented status moves to Supported
  (documented). The 2026-08-19 measurement — presigned `PutObject` / `HeadObject` / `GetObject`
  succeeding under SigV4 and SigV2, 64 B, concurrency 1, n=30 × 4, client outside AWS, ONTAP release
  unknown — is unchanged and stays verified, so the two no longer disagree. The advice not to depend
  on presigned URLs was conditional on the table saying `Not supported`; it is withdrawn from the
  design guide and the limits page, where `Presign` also leaves the out-of-scope table. The
  measurement record keeps its text and gains a dated section, registered in
  `docs/agent/superseded-claims.txt`. The `UploadPartCopy` row is unchanged on the table and still
  disagrees with the measurement.
- **The measurement records had no route to the adoption guidance, and four findings from the block
  runs now reach it.** The sibling playbook registers **25 probes into `perf-matrix-results.md`** and
  cites this repository from twenty places; **not one measurement record cited anything back.** The
  guidance side read the numbers and a reader inside the numbers had no way out to the guidance. The
  bridge already existed — `performance-testing-guide.md` is the "read before measuring" page and
  already links the playbook's triage tree and its CloudWatch note — but **none of the new findings
  had reached it**, so they never got to the bridge. Added there: **`iorate=max` and a target rate are
  not the same column** (4,406 MB/s at 8.86 ms against 4,204 at 121.79, and the same 2,364 MB/s at
  216.6 ms and at 860.3 ms); **auto_vdbench cannot drive a raw device or an NVMe namespace**, which is
  why no block run has a curve; **what a small random write does to the on-disk layout** (unchanged by
  reads, by thirty minutes idle and by 300 seconds of sequential writing; −77% after 300 seconds of
  4 KiB random writing; fully restored by a sequential refill), with the four metrics that reach the
  mechanism where `DiskIopsUtilization` alone does not; and **three hypotheses that were disproved**,
  the last of which had five observations following it without exception. Two new rows in the
  withdrawal table: comparing configurations across time, and reading 82% as "near the limit" without
  knowing that saturation shows as 89–98%. Two return citations into the playbook required a
  registration on its side first (its contract is declared, not inferred), so
  **FSx-for-ONTAP-Adoption-Playbook#263 landed before this** — 40 anchored citations became 42.
- **Every block figure in this repository is an `iorate=max` saturation point, no block run has a
  latency curve, and one proportionality claimed a day earlier is withdrawn as uncontrolled.** The
  measurement conditions already said `iorate=max`; what they did not say is what that costs a reader.
  The file-protocol side measured it: a 4,400 IOPS target gives **4,406 MB/s at 8.86 ms** while
  unthrottled gives **4,204 MB/s at 121.79 ms** — 5% less throughput at fourteen times the response
  time. **A single `iorate=max` point recorded as "the ceiling" is lower than what is reachable and an
  order of magnitude worse in latency.** The thread sweep makes it plainer still: the same
  2,364 MB/s appears at 216.6 ms and at 860.3 ms. Response time was **only ever recorded for F-10's
  two thread sweeps**; elsewhere VDBENCH printed it and it was not kept. At a fixed 512 threads it is
  the identity `512 ÷ IOPS` (216.6 derived against 216.588 measured), so the figures can be read as
  latency — **as derived values, never as measurements**. The reason no block run has a curve is
  now recorded rather than left implicit: **auto_vdbench, which produces the curves and cutoffs on the
  file-protocol side, builds test files under a mounted path and cannot drive a raw device or an NVMe
  namespace.** Doing the same for block needs a different driver and is not started. The withdrawal:
  yesterday's entry said the fragmented sequential read is proportional to the provisioned IOPS. It is
  not established — 546.02 at 100,000 against 1,272.8 at 200,000 is a ratio of **2.33, not 2.00, and
  the two came from different deployments.** No run varied the provisioned IOPS while fragmented.
  Saturation at 89–95% of the setting makes proportionality a reasonable expectation; it was not
  measured, and it is now labelled that way.
- **The surviving candidate for the random-read amplification is disproved, and "a write breaks the
  layout" is narrowed to "a small random write does" — both by the controlled sequence the previous
  entry asked for.** One device, one run, four states: the 4 KiB random read was **0.659 of the
  provisioned IOPS on a fresh fill, before any random write had ever run on it**, then 0.654 after a
  300-second 4 KiB random write and 0.651 after a sequential refill — a 1.3% spread. The candidate
  followed five observations and did not survive being varied deliberately. **Amplification moves with
  neither layout nor write history.** What F-6 / F-7's 0.83–0.97 comes from is again open; the
  differences that remain are the ONTAP patch level and the client, **neither varied inside a single
  run**, so both are named as candidates and nothing more. The narrowing is the other half: a 4 KiB
  random write for **thirty seconds costs 0.9%** and for **300 seconds costs 77%**, so the threshold
  sits between them, and **300 seconds of sequential writing costs 0.03%** — writing does not break
  the layout, writing small and randomly does. The earlier wording happened to be right and must not
  be widened. Two ceilings also stop being unexplained in one direction: quadrupling the outstanding
  requests moves the block sequential read by **0.07%** (512 / 1,024 / 2,048 threads, with response
  time proportional at 216.6 / 433.3 / 860.3 ms) and the NFS 4 KiB random read by **2.2%**, which
  **retires the concurrency half of the two-way split** that the throughput-capacity measurement could
  not separate. The NFS figure reproduced at **94,949.6 against the original 95,630 (0.7%) on half the
  SSD capacity**, so that ceiling is not capacity either. And raising the provisioned IOPS 100,000 →
  200,000 gave a ratio of **2.02**, confirming the proportionality **in both directions** — the earlier
  downward result was not an artefact of the update. What binds one client, and what binds the NFS
  read, are still not measured.
- **The layout mechanism is confirmed inside a single run, and the hypothesis that it also explains
  the random-read amplification is disproved.** Every five-minute interval of five runs was read from
  retained CloudWatch at **no cost**. For the 1 MiB sequential read the disk-side read size goes
  **87.9 KiB after thirty minutes idle → 11.8 KiB after a 4 KiB random write → 88.2 KiB after a
  sequential refill**, all within one run, with the write size visible in the same table. F-7 shows the
  same shape: 99.6 KiB before writes of 6.3 and 4.0 KiB, 12.5 KiB after. **The disproof matters more**:
  if layout also set the random-read amplification, a sequential refill would restore it. It does not —
  the sequential read returned to 88 KiB while the random read stayed at **190–208%**, so the two are
  different variables. The surviving candidate is **whether a 4 KiB random write has ever run on that
  device**, which five observations follow (96.5% and 83.3% before any such write, 170–208% after, and
  a sequential refill does not undo it) — recorded as a hypothesis with the controlled sequence that
  would settle it, not as a finding. Also noted: comparing `d_io` across intervals requires holding the
  client's own read size fixed, or workload differences read as layout differences. And the two-client
  sum is now confirmed from the storage side at 4,168.0 MB/s against 4,204.55 measured on the clients.
- **What moves the block sequential read is the on-disk layout, not cache residency — the mechanism
  was named wrongly twice and is corrected here.** Settled from retained CloudWatch at **no cost**, by
  reading the disk-side average read size per five-minute interval. Just after a sequential fill the
  disk serves **87.3–89.6 KiB per read** (five intervals, 2.6% spread) at 13% of the provisioned IOPS;
  after a 300-second 4 KiB random write the same client read is served in **11.7–11.8 KiB per read**
  (six intervals, 0.9%) at 89–95% of it. **`DiskReadBytes ÷ DataReadBytes` is about 100% in the fast
  case, so that data still came off disk** — it was never memory-served, and the earlier "residency"
  framing had it backwards. The disk read count rises 7.3× and saturates the setting; the throughput
  falling 1.79× is the consequence. This also explains the one thing F-8 could not: **a 4 KiB random
  read is one disk read whatever the layout**, which is why it alone does not move. Renamed the
  affected headings and every reference to them, corrected `verification-status.md`, and registered
  the two statements that stay but narrow. **Also corrected: "no measurement exists for a shape where
  IOPS bind"** — F-9 is that measurement, and at 6,144 MBps the disk reached 195,905 IOPS, 98% of the
  200,000 setting, so on that throughput capacity the setting is reachable. The "150,000 IOPS you
  cannot reach" figure is specific to 1,536 MBps and is unaffected. **And the 82% `DiskIopsUtilization`
  that could not be separated from a concurrency limit is now half-separated**: saturation reads
  89–98%, so 82% is not it — though the thread count was never varied, so the concurrency side is
  still not demonstrated.
- **The cross-deployment 4 KiB random-read spread was not unexplained; this repository already
  prescribed the check and F-8 / F-9 skipped it.** Settled from retained CloudWatch at **no cost**.
  Taking only the five-minute intervals whose mean read size is 4 KiB, **client-visible IOPS is the
  provisioned SSD IOPS divided by that run's disk-read amplification.** Where amplification is about
  1.5 the disk saturates at 98% of the setting and the client stops at 131,617; where it is about 0.8
  the disk sits at 81% and the client reaches 203,961. The "0.657 / 0.660 of the setting" recorded
  above is the reciprocal of that 1.5 — the same relationship seen from the other side. Intervals were
  selected by `DataReadBytes ÷ DataReadOperations` rather than from run notes, which F-6 does not
  carry. **The diagnostic is `DiskReadBytes ÷ DataReadBytes`, and it is in this repository's own
  defaults table**: a read that only slightly exceeds the cache is not measuring the disk path, and
  the way to notice is that ratio being a few per cent. F-8 and F-9 read `DiskIopsUtilization`
  instead and wrote the result up as unconfirmed. Applying it gives 104–181% across all five runs, so
  **no run was cache-served** — which also rules out the plausible-sounding "it exceeded the setting
  because it came from memory", which is what this entry was one edit away from asserting. What stays
  open is narrower and real: **why the amplification splits into 0.8 and 1.5** on the same template,
  the same setting and the same workload.
- **"`queue-depth` is the one iopolicy that uses the second ANA path" is withdrawn, and the block
  sequential-read figure is now known to depend on how recently the data was written.** The stage on
  the iopolicy claim drops from **verified to undetermined**; two new claims are recorded as verified.
  The earlier reading came from client-side totals only, and F-8 counted the bytes per path from two
  independent places — ONTAP's `nvmf_tcp_port` and the client's own sockets, one per controller
  address. **Under `queue-depth` the non-optimized path stayed at `total_ops` 4 through all four
  workloads, reads included**, on both Rocky 9.7 and RHEL 9.7. Switching the policy inside a single
  run produced **no step and no transient**. What does move the figure is recency: on one deployment,
  one device, one path and one policy, refilling the namespace took it from **1,239.15 to 2,298.54
  MB/s** and a second read straight after held 2,296.12. The cold side is **SSD-IOPS-bound**
  (`DiskIopsUtilization` peaking 95.0–99.7% while throughput capacity sits under 41% and network
  under 11%); the warm side saturates **nothing FSx for ONTAP publishes**, so what binds it is
  unconfirmed.
  Ruled out within the one deployment: path (1,278.11 optimized against 1,279.07 non-optimized),
  policy, connection order (three orders inside 0.06%), queue count, and distribution. F-7's
  sequential-read 1.73× is therefore the decay across that session, matching the order the four
  configurations were measured in — **and F-6's 23% is the same shape**, so both now carry a note and
  a row in `superseded-claims.txt`. **The 4 KiB random read's 1.53× is not explained**: it does not
  move with recency (0.2% across warm and cold), and the within-run switch was only tried on the
  sequential read. **Rocky 9.7 does stand in for RHEL 9.7** — same namespace, same cold state, reads
  within 0.1% and 4 KiB random write within 0.3%; sequential write was not measured in matching
  states, so those two figures are not comparable.
- **The EFS mount-helper speedup is a quota tier, not more TCP flows.** The claim was recorded as
  "the mechanism by which the helper exceeds the single-flow limit", with the ratio left unexplained.
  Both halves were wrong in the same way: the plain mount stops at a **documented per-client quota**
  ([Amazon EFS quotas](https://docs.aws.amazon.com/efs/latest/ug/limits.html)), not at a flow limit,
  and the measured **2.97×** matches **1,500 ÷ 500 = 3.0**, not the five flows counted on the wire.
  The helper raises which quota applies; the flow count does not set the bandwidth. A reader who
  designed against the earlier wording would expect more flows to buy more throughput, so this is a
  correction rather than an addition. The measurement it rests on did not change.
- **Azure moved from "planned" to Preview across every statement that asserted otherwise.** AWS added
  Azure to AWS Interconnect – multicloud in 2026-08 with four pairs (us-east-1, us-west-1,
  eu-central-1, ap-southeast-2), and the product page now reads "Microsoft Azure (Preview)".
  Four places said it was neither GA nor Preview: the overview table, the "planned" table, the
  selection steps, and the state of the Japanese Regions. The pairs table gained a lifecycle column
  so the distinction sits per row, the "planned" section now says none at present rather than being
  deleted, and the cross-cloud diagram draws Azure reaching the managed frame with the edge labelled
  Preview — while keeping its partner-route edge, because dropping that would say a Preview is a
  substitute for a GA path.
  **A pair being listed is not the same as that pair being GA**, and the selection steps now say so.
  No Japanese pair was added.
- **Azure's connectivity options are two managed services, not one.** Microsoft's facing service,
  Azure Multicloud Interconnect, is recorded with **how weak its sources are**: two Microsoft blogs,
  and no mention on Microsoft Learn's cross-cloud design guide. Its published figures — up to
  100 Gbps, a path extending to Azure Private Link — describe GA, not the Preview, and are marked as
  blog-only.

- **The overview figure now draws the connectivity layer the FlexCache link runs over.** The edge
  crossed from the AWS boundary to the cache site with nothing on it, and a reader asked where AWS
  Interconnect was. It is drawn as a frame naming the three cases — same Region: VPC peering;
  cross-Region: VPC peering / Transit Gateway / Cloud WAN; on-premises: Direct Connect /
  Site-to-Site VPN — rather than as one product icon, which would read as a requirement, and a
  Direct Connect icon in particular would imply a circuit the same-Region case does not need.
  A note states that **AWS Interconnect – multicloud is not this link**: it joins AWS to another CSP,
  and no other cloud appears in that figure. `AWS Interconnect – last mile` is named there as one way
  to obtain the on-premises circuit. Both published posts embed the figure from `main`, so the picture
  changed with the merge.

### Fixed

- **The S3 Files throughput record disagreed with its own sections, and two of its comparisons named
  the wrong path.** `s3files-throughput-measured.md` called S-3 and S-4 "not run" above a section
  holding the S-4 result (1 to 8 hosts, 8.01x); the header, the limits table and the related-documents
  row now say S-4 ran and S-3 ran in part. Its client-count comparison was labelled "S3 AP +
  FlexCache", but the measurement that went flat is the FSx for ONTAP S3 Access Points path (writes
  1.01x at four hosts, reads flat at about 600 MB/s, 128 MBps configuration), and the linked NFS
  scale-out section measured a different path; both are now named and stated as not a like-for-like
  comparison. The figure "4 TB/s+" carried no source note; it is replaced with the Performance
  specifications wording, "up to terabytes per second" of aggregate read throughput
  (checked 2026-10-16). Nothing was newly measured and no evidence stage changed.
- **The SMB 300 s versus 900 s gap (12.4%) was open in some documents and closed in others.** The
  re-measurement of 2026-09-20 on four channels showed the longer window 4.0% higher, so it does not
  reproduce; the long run stopped at about 480 s, so there is no 900 s point, and the size of the
  original pair is still unexplained. `performance-expectations.md` (JA and EN), `perf-matrix-results.md`
  and `throughput-iops-concurrency.md` now agree. In the latter, two "not read" items that were
  measured later (the 16% gap against a different configuration, and FlexCache with the origin at
  2048 MBps) point to their sections, and the SMB item no longer says every measurement is NFS.

- **The physical-link encryption of AWS Interconnect – multicloud was stated more definitely than the
  sources support.** The product page names no standard. MACsec is named only by an AWS executive
  quoted on a Microsoft blog, which is a public statement but not service documentation, so the two
  now appear as separate rows with that difference stated. Added to
  `docs/ja/verification-status.md` as unconfirmed.
- **`llms.txt` kept telling crawlers that Azure support was "coming later in 2026" and neither GA nor
  Preview**, after the documents had been corrected. It was missed because the search that found the
  other occurrences was restricted to `*.md`, which excludes `llms.txt` — the scan range is part of
  the result.
- **Two blog drafts were sitting in the published-copy naming scheme without ever having been
  published.** `make blog-sync` asks for a `published-body-sha256:` marker on every
  `.private/blog-draft-*.md`, and the drafts of the ONTAP interoperability measurements had none. The
  marker is the digest of the body *as published*, so adding one would have asserted a publication
  that has not happened and silenced the check while the two bodies stayed apart. Renamed to the
  `blog-unpublished-` prefix the repository already uses for exactly this, which is outside the glob.
