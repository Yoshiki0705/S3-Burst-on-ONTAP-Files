# AWS primary sources to read first

Before writing a spec, limit or performance statement about Amazon FSx for NetApp ONTAP, or before
reporting one as unconfirmed, read the two pages below in full. Do not rely on a Playbook note or a
past record in their place, and do not write unconfirmed without having opened the primary source.
In this repository unconfirmed means that no public statement was found. It is not a label to apply
when the primary source was not read.

| Page | Why read it |
|---|---|
| [Quotas](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/limits.html) | Upper limits on the number of file systems, volumes, snapshots, SVMs and S3 Access Points. The limits that change only when S3 Access Points are used sit in sub-items under the "Maximum number of volumes" row of the table. |
| [Performance](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/performance.html) | Baseline network and disk figures and burst, per throughput capacity, and how they differ by generation and Region. Use it as the guide to the ceiling when reading a measurement result. |

## Steps

1. Read both pages in full. Do not take a search excerpt as the source.
2. If the `.html` fetch returns an almost empty body, fetch the same URL with the extension changed
   to `.md`. On 2026-12-25 `performance.html` returned 108 bytes and the `.md` returned about 28 KB.
3. Record the date you read the pages, in the conditions table or the body of the document you write.
4. When asked about a condition, check the wording of the matching row on the page before answering.
   A table row can carry sub-items in the form "When using ...", so do not stop reading partway
   through a row.
5. A condition the page does not state is written as "not stated on the page", with the date you read it.
6. Check every spec claim and measurement result against the AWS User Guide, API Reference, AWS Blog
   and What's New. The limits this repository holds, with source and stage, are in
   [docs/ja/reference/limits/s3-access-point.md](../ja/reference/limits/s3-access-point.md).

## What was missed

On 2026-12-25 the condition under which using S3 Access Points lowers the volume-count limit was
reported as unconfirmed, on the basis of a Playbook constraint note alone. The "Maximum number of
volumes" row of the [Quotas page](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/limits.html)
states the values for use with S3 Access Points: 491 for one HA pair, 975 for two HA pairs and 903
for twelve HA pairs. The cause was that the Quotas page had not been opened.
