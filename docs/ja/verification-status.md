# 検証状況 — 検証済みと未検証を分ける

<!-- lang-switcher:start -->
🌐 [日本語](verification-status.md) | [English](../en/verification-status.md) | [🏠 リポジトリトップ](../../README.md)
<!-- lang-switcher:end -->

このリポジトリは公開されている。未検証の項目が動作保証として読まれないように、
段階を明示し、未検証の事項に断定形を使わない。

| 段階 | 意味 |
|---|---|
| 検証済み | 実環境で再現した。環境（ONTAP バージョン、リージョン、構成）を併記する |
| ドキュメント記載 | AWS またはベンダーのドキュメントに記載がある。実機では確かめていない |
| 未検証 | 確かめていない。ドキュメントに記載はあるが実機で追っていない、または記載自体がない |
| 未確認 | 公開ドキュメントに記載を見つけられていない。「できない」ではない |

「ドキュメントに記載がある」と「実機で動く」は別である。前者を後者として引用しない。

## 「未確認」と判定する前に開くページ

**この判定を 2 回外している。どちらも 1 ページで打ち切ったためである。**

| 判定 | 実際の記載場所 | 打ち切った理由 |
|---|---|---|
| FlexCache の Cache ボリュームを階層化できるか（2026-09-06） | [Supported and unsupported features for ONTAP FlexCache volumes](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html) | 検索語を工夫して、返ってきたサイジングと概要のページを読んで終えた。**機能一覧のページを開いていない** |
| S3 Access Point のオブジェクトサイズ上限がまだ GB 表記かどうか（2026-09-11） | [Access point compatibility](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html) の Limitations 節 | 「制限」を探すなら `restrictions-limitations` という名前のページだろうと推定し、そこに無いことで打ち切った。**ページ名を目次として扱った** |

**同型である。1 ページに無いことを「記載が無い」の根拠にしている。**

能力・上限・可否を「未確認」にする前に、次を全部開く。**1 つで見つかっても残りを開く**
（今回、サイズ上限は API 対応ページにあり、制限ページにも別の制限が 3 項目あった）。

| 種類 | 例 |
|---|---|
| 機能一覧 | `supported-unsupported-features`、`... compatibility` |
| API / オペレーション対応表 | `... object-api-support`。**表の下の Limitations 節まで読む** |
| 制限・クォータ | `restrictions-limitations`、`limits`、`quotas` |
| 操作手順 | `using-...`、`managing-...`。手順の注記に制約が書かれていることがある |
| 撤去手順 | 作成手順とは別ページにある。可逆性はそこにしか書かれていない |

**そして「見つけられなかった」と書くときは、開いたページを併記する。** 併記できないなら、
それは調査ではなく記憶である。

> **ベンダーが「ドキュメント修正を提出した」と答えた事項は、公開されるまで未反映として扱う。**
> ただし**反映されたかを後で確認する**。2026-09-11 に確認したところ、記事に「修正中」と書いた
> オブジェクトサイズの GiB 表記は反映済みだった。**未反映として扱うことと、確認をやめることは別。**

## 中核の検証範囲

この構成の中核は「S3 Access Point で Origin に書いたオブジェクトが、FlexCache の Cache ボリューム上の
NFS / SMB からいつ読めるか」である。**検証済みの範囲と未検証の範囲を分けて述べる。**

| 範囲 | 段階 |
|---|---|
| Cache が **FSx for ONTAP**（同一リージョン、VPC ピアリング）、NFSv3、UNIX、64 B、`actimeo=0` | **検証済み**（2026-08-09、ap-northeast-1、ONTAP 9.18.1P3D1 両クラスタ、n=30）。p50 は 3 回の測定で 7〜14 ms に散り、代表値は 8 ms |
| 同条件で SMB（AWS Managed AD 参加、`cache=none`） | **検証済み**（2026-08-10、同環境、n=30） |
| Cache が **オンプレミス ONTAP**（この構成の主経路） | **未検証**。AWS の対応構成に記載はあるが実機で追っていない（実環境での再検証は [Issue #244](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/244) で追跡） |
| 遠隔拠点・高レイテンシ経路 | FSx for ONTAP どうしのリージョン間経路は、**読み取りスループットのみ検証済み**（[実測記録](verification/throughput-iops-concurrency.md#リージョンを跨いだ-flexcache読み手が遠い場合)。2026-09-01、origin は ap-northeast-1、cache は ap-northeast-3、測定した往復 9.7 ms）。**同経路で S3 Access Points から書いたオブジェクトが Cache から読めるまでの時間は未検証**で、上の 8 ms はサブミリ秒のネットワーク遅延下の値。オンプレミス Cache を遠隔に置く形も未検証 |
| NTFS セキュリティスタイル、`actimeo=0` 以外のマウント、Cache 複数 | 未検証 |

**「中核は検証済み」と 1 語で述べない。** 検証したのは Cache 側も FSx for ONTAP という条件で、
主経路として掲げているオンプレミス ONTAP Cache は未検証である。この節が段階の唯一の出所であり、
他の文書はここへリンクする。

## 現在の状態

| 項目 | 段階 | 根拠 |
|---|---|---|
| **50 GiB を超えるオブジェクトを S3 Access Point から取得できること** | 検証済み | [上限値](reference/limits/s3-access-point.md#上限がアップロード側にしかないこと)。2026-09-11、ap-northeast-1、第一世代 SINGLE_AZ_1 128 MBps、SSD 1,024 GiB、NFSv3 で作った **50 GiB + 1 バイト（53,687,091,201 バイト）を全体 GET できた（537 秒）。** `HeadObject` は `ContentLength: 53687091201` を返し、Range GET も先頭・末尾とも成功。**同一セッションに 1 GiB のコントロールを置き、経路が生きていることを示した。** アップロード側は 50 GiB が上限で、**この非対称性はドキュメント記載**（[API 対応](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)）。ファイルは疎ファイルなので、**537 秒をディスク読み取りの性能として引用しない**。**ONTAP バージョンは記録し忘れた。したがってこの行は版付きの主張として引用できない** — 「この ONTAP 版で 50 GiB 超が取得できる」とは書けず、書けるのは「2026-09-11 に ap-northeast-1 のこの構成で取得できた」までである。閉じるには `aws-origin` スタックで 測り直す（同スタックは版を読む資格情報を同梱している） |
| FSx for ONTAP の S3 Access Point の対応オペレーションと実測サイズ上限 | 検証済み | 姉妹リポジトリ [FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns) での実測。単一 `PutObject` 5 GiB、オブジェクト全体 50 GiB、上限は `CompleteMultipartUpload` の時点で判定される |
| Active Directory 参加 SVM では S3 Access Point の全データ操作に AD ドメインコントローラー到達性が必要 | 検証済み | 同リポジトリ。`HeadBucket` は AD 到達不能でも成功するため偽陽性になる |
| S3 Access Point 経由の presigned URL（`PutObject` / `HeadObject` / `GetObject`） | 検証済み | [検証記録](verification/s3ap-operations.md)。2026-08-19、ap-northeast-1、SINGLE_AZ_1 / 128 MBps、UNIX、AWS 外のクライアントから、64 B、並列度 1、n=30 × 4 回。3 つとも成功し、SigV4 と SigV2 の両方で動作。**公式対応表は `Presign` を Supported と記載しており（2026-10-08 に確認。ドキュメント記載）、測定と一致する。** 測定時点でこのリポジトリが記録していた対応表の記載は `Not supported` で、いつ変わったかは確認していない。ONTAP バージョンは特定できず |
| `UploadPartCopy`（バケットと Access Point の間、Access Point どうしを含む） | ドキュメント記載。FSx-for-ONTAP-Adoption-Playbook が 1 環境で実測。このリポジトリでは未再測 | [What's New](https://aws.amazon.com/about-aws/whats-new/2026/11/s3-access-points-server-side-copy-fsx/)（2026-11-22 告知、2026-11-24 確認）。同一リージョンのみ、コピー先が FSx for ONTAP のボリュームのときは `SSE-FSX` と `FSX_ONTAP` に限る。FSx-for-ONTAP-Adoption-Playbook は 2026-11-24、ap-northeast-1、第 1 世代 `SINGLE_AZ_1`、ONTAP 9.19.1P4、8 MiB、2 パート、`/` を含むキーをコピー元にして成功し、SHA-256 の一致を確認した（[記録](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/s3-access-point-constraints.md)）。**8 MiB を超えるオブジェクト、アカウントをまたぐコピー、FlexCache ボリューム上の Access Point は確かめていない。** このリポジトリが 2026-08-19 に同一 Access Point 内をソースにして測ったときは `NoSuchKey` を返した（[検証記録](verification/s3ap-operations.md)。同一の `CopySource` を与えた `CopyObject` は同一実行内で成功）。この結果は 2026-11-24 の再確認では再現しなかったので、その日の結果として読み、現在の制約としては扱わない |
| `NetworkOrigin=Internet` の S3 Access Point でのマルチパートのサイズ境界（パート 5 GiB、全体 50 GiB ちょうど） | 検証済み（1 構成・各 1 回） | [検証記録](verification/s3ap-multipart-internet-origin.md#マルチパートアップロードのサイズ境界)。2026-10-07、ap-northeast-1、第一世代 SINGLE_AZ_1 / 128 MBps、UNIX、AD 参加 SVM、c5n.2xlarge、aws-cli 2.33.15。パート 5 GiB ちょうどは成功、5 GiB + 1 バイトと 5 GiB + 1 MiB は失敗。**+1 MiB の失敗は S3 のエラー応答ではなく、クライアント側で接続エラー（`SSL validation failed`）として現れた**（サーバー側の挙動は未観測）。全体 50 GiB ちょうどは成功し、`CompleteMultipartUpload` に 2,513 秒。**全体 50 GiB 超を `CompleteMultipartUpload` で判定することは未観測**（パート上限で先に拒否された。「対応オペレーションと実測サイズ上限」の行の段階は変えない）。接続が保たれた仕組みは未検証の仮説。ONTAP バージョンは記録していない |
| 同じ構成での NFS 直書き込みと S3 Access Point 経由の書き込みの差 | 検証済み（1 構成。S3 Access Point 側は並列度ごとに 1 回、ばらつき未収束） | [検証記録](verification/s3ap-multipart-internet-origin.md#nfs-直書き込みと-s3-access-point-経由の書き込みの差)。同日・同環境、10 GiB の非圧縮データ。NFS 直書き込み（`dd bs=1M conv=fsync`）は 2 回で 124.4〜125.5 MiB/s、S3 Access Point 経由（`aws s3 cp`、並列度 1 / 8 / 32）は 37.9 / 16.4 / 49.1 MiB/s で NFS の 13〜39%。**律速が経路の側にあるという読みは推定で、内訳は測っていない。** 同じセッションの 50 GiB アップロードは平均 95.0 MiB/s で、この 3 点は経路の上限ではない。[プロトコル別測定](verification/perf-matrix-results.md)の規律を満たさないので、同じ表に並べない |
| FSx for ONTAP を Origin、オンプレミス ONTAP を Cache とする FlexCache | ドキュメント記載 / 実機未検証 | AWS の[対応構成](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html)に記載 |
| S3 Access Point 経由で書いたオブジェクトが **同一ボリューム**の NFS でどう見えるか | 検証済み | [検証記録](verification/s3ap-nfs-visibility.md)。2026-08-09、ap-northeast-1、SINGLE_AZ_1 / 128 MBps、UNIX、NFSv3、`actimeo=0`、n=30。S3 → NFS は p50 9 ms、NFS → S3 は p50 873 ms（64 B）。**ONTAP バージョンは特定できず**（同記録に理由） |
| マルチパートアップロード中の部分オブジェクトがファイル側に見えるか | 検証済み | 同記録。`CompleteMultipartUpload` まで NFS 側に現れない |
| NFS クライアントのマウントオプションが可視性に与える影響 | 検証済み | 同記録。削除の反映が `actimeo=0` で 7 ms、既定マウントで 2,171 ms。既定は `acdirmin=30` / `acdirmax=60` |
| NFS 書き込み（Origin）→ S3 AP 経由で読めるまで | 検証済み | [全方向比較](verification/cross-protocol-directions.md)。p50 44 ms（boto3 persistent session）。**初回の 873 ms は CLI 起動コストの誤計測であり撤回** |
| NFS 書き込み（Origin）→ FlexCache Cache NFS で読めるまで | 検証済み | 同記録。p50 6 ms。NFS は Origin に直接コミットされるため S3 経由より速い |
| S3 Access Point 経由の操作が **FPolicy** 通知を発火するか | 検証済み（発火しないことを確認） | [検証記録](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns/blob/main/docs/errata-fpolicy-s3ap-coverage.md)。2026-08-26、ap-northeast-1、ONTAP 9.18.1P3D1。UNIX / WINDOWS identity の両方で、無操作 90 秒 0 件 / S3 AP データプレーン 9 回 0 件 / 同一ボリュームのファイルプロトコル対照は発火。FPolicy の event が受け付けるプロトコルは `cifs` / `nfsv3` / `nfsv4` のみで `s3` は HTTP 400 |
| S3 Access Point 経由の操作を **FPolicy `mandatory`** で遮断できるか | 検証済み（遮断できないことを確認） | 同記録。同期エンジン + `mandatory=true` の下で NFSv3 書き込みは `Permission denied` になる一方、同一ボリュームの S3 AP で PUT / GET / LIST / DELETE がすべて成功。policy を無効化すると同一の NFS 書き込みが通るため対照が取れている |
| S3 Access Point 経由の操作が **ONTAP ネイティブ監査ログ**に記録されるか | 検証済み（記録されることを確認） | 同記録。`Source=HTTP`（オブジェクト操作）と `Source=S3`（LIST）で記録される。ただし `SubjectUserName` / `SubjectDomainName` は `Not Present`、`SubjectIP` は AWS のサービス側アドレスで、**要求者は記録されない**。`HeadObject` は 6 回発行して 0 件。監査 ACE（SACL）が必要。**記録を確かめたのは NTFS ボリュームに SACL（`Everyone` / `audit_success`）を付けた条件**で、監査を有効にしただけでは何も記録されない |
| S3 Access Point 経由の書き込みを **ARP** が検知するか | 検証済み（検知することを確認） | 同記録。ARP 5.0（学習期間不要の世代）。AP 経由で書いた高エントロピーファイル 150 件が suspect として `High Entropy` で記録され `attack_probability` は `moderate`。**`attack_probability` は書き込みから 10 分以上遅れて変わる**ため、短時間の観測で `none` を見て未検知と判断すると偽陰性になる。ARP による**遮断は未測定** |
| **Cache 側**で FPolicy / 監査 / ARP が発火するか | 未検証 | 上記はすべて Origin 側での観測。この構成の書き込みは Origin に届くため、Cache 側の挙動は別の問いとして残っている。NetApp の FlexCache 対応表では、Cache 側は FPolicy が NFS 9.7・SMB 9.14.1 以降、監査が 9.7 以降で対応、**ARP は非対応**（[対応状況](support-matrix.md#origin-では使えて-cache-では使えない機能)）。実機では確かめていない。Cache 側の FPolicy・監査の確認は [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) で追跡している |
| アクセスポイントを取り付けたボリュームで Qtree / Quota / FlexClone / FlexGroup / FlexGroup のクローンが使えるか | 検証済み（すべて使えることを確認） | [相互運用性](reference/limits/s3ap-interoperability.md)。2026-08-26、ap-northeast-1、ONTAP 9.18.1P3D1、SINGLE_AZ_1 / 128 MBps。FlexClone はボリューム単位・ファイル単位の両方。**NetApp が ONTAP S3 について非対応と記載している 4 項目は、この経路では制約として現れない。** 実際の落とし穴は NTFS ボリューム + UNIX identity + CIFS サーバ無し SVM で、取り付けが `AVAILABLE` になったうえで全データ操作が `AccessDenied` になる |
| ファイル単位 FlexClone（`POST /api/storage/file/clone`）の成否を API 応答から判定できるか | 検証済み（判定できないことを確認） | 同記録。202 とジョブ UUID を返すが UUID は `404 entry doesn't exist` で解決できず、ジョブ一覧 166 件にも現れない。**対照:** 同じ `fsxadmin` でボリューム作成とボリュームクローンのジョブは `state=success` として取得できる。存在しないディレクトリを宛先にした呼び出しも 202 を返し何も作られない。宛先ファイルを見て判定する |
| ONTAP API で作ったボリュームが AWS 側の API に現れるまでの時間 | 検証済み（範囲のみ。上限は未確定） | 同記録。20 秒間隔・ギャップ無しで FlexGroup 599 秒、FlexClone ボリューム 1,177 秒。別の回は 1,258 秒でまだ未出現（系列に穴あり）。**3 回一致しないため上限値ではない。** AWS の記載は「数分」 |
| ONTAP S3 NAS バケット（FlexCache duality — S3 Access Point とは**別の機構**）の FSx for ONTAP での利用可否 | **通常ボリューム: 動作 / FlexCache: `-is-s3-enabled true` で動作** | [全方向比較](verification/cross-protocol-directions.md)。通常ボリュームでは NFS 書き込み → ONTAP S3 GetObject が成功（CLI 経由で S3 ユーザー作成可能）。FlexCache ボリュームは既定では `GetObject` / `ListObjectsV2` が AccessDenied だが、`flexcache config modify -is-s3-enabled true`（advanced 権限）で成功した（2026-08-10）。ONTAP 9.18.1P3D1、FSx for ONTAP。出典: [Enable S3 access to NAS FlexCache volumes](https://docs.netapp.com/us-en/ontap/flexcache/enable-flexcache-duality.html) |
| S3 Access Point 経由で書いたオブジェクトが **FlexCache の Cache ボリューム**でどう見えるか | **検証済み** | [FlexCache 検証記録](verification/flexcache-s3ap-visibility.md)。2026-08-09、ap-northeast-1、ONTAP 9.18.1P3D1 両クラスタ、VPC ピアリング経由、UNIX、NFSv3、`actimeo=0`、n=30。**S3 → FlexCache NFS は p50 8 ms**（boto3 の持続セッション。3 回の測定で 7〜14 ms に散り、差は S3 クライアント側の測定方法）。同一セッション内で FlexCache が加えるのは +5 ms。部分マルチパートは `CompleteMultipartUpload` まで見えない。削除の反映は 9 ms |
| **Cache 作成時のセキュリティスタイルの継承** | **検証済み** | [継承の検証記録](verification/flexcache-security-style-inheritance.md)。2026-09-13、ONTAP 9.18.1P6、両側 FSx for ONTAP。**NTFS の Origin の Cache が `ntfs` になった** — Cache SVM の既定は `unix` なので、既定との区別ができている。**作成時に指定する引数が無く、作成後の変更は ONTAP が拒否する** |
| GCNV（ONTAP モード）を **Cache**、FSx for ONTAP を Origin としたときの、NFS・SMB・S3 Access Points で書いた内容の Cache での見え方 | **検証済み（1 回）** | [GCNV を Cache とする検証記録](verification/flexcache-gcnv-data-path.md)。測定条件: 2026-12-17、AWS ap-northeast-1 から Google Cloud asia-northeast1 へ HA VPN、ONTAP 9.18.1P6（Origin）、64 B、並列度 1、n=30。値と、SMB の値が読み方で変わることは、検証記録にある。FSx for ONTAP どうしの値とは条件が違うため並べない |
| セキュリティスタイルとファンアウト先プロトコルの対応（UNIX なら NFS、NTFS なら SMB） | 未検証 | 根拠は Azure NetApp Files のキャッシュボリューム要件。**継承は実測したが、対応関係そのものは測っていない**（CIFS サーバを作っていないため、NTFS の Cache に SMB で入れるかは未確認）（[最初に決めること](design-first-decisions.md)） |
| FSx for ONTAP を Origin としたときの Cloud Volumes ONTAP / ONTAP Select / Azure NetApp Files / Google Cloud NetApp Volumes の Cache 可否 | **GCNV は実機で 1 回測定（2026-12-17、[記録](verification/flexcache-gcnv-data-path.md)）。CVO / ONTAP Select / ANF は未確認**（各クラウド側の要件は判明。2026-09-20 調査、GCNV は 2026-11-04 更新） | 根拠は、次の 4 行（AWS の対応構成、ANF と GCNV の要件、GCNV を Cache とする向きの他の記録、CVO と ONTAP Select）に分けて書く |
| └ AWS の対応構成 | documented | **AWS の[対応構成](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html)は 3 通りだけを挙げる**（オンプレミス ONTAP を Origin・FSx for ONTAP を Cache、その逆、FSx for ONTAP どうし）。**相手側のドキュメントは「外部の ONTAP Origin」として要件を書き、プラットフォームを名指ししない。** |
| └ ANF と GCNV の要件 | documented | ANF: [Cache 要件](https://learn.microsoft.com/en-us/azure/azure-netapp-files/cache-requirements)が **source cluster に ONTAP 9.15.1 以降**・Origin ボリュームの暗号化・cluster peering・Standard network features・REST のみを要求。GCNV: [FlexCache の作成](https://cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume)が Origin は **ONTAP クラスタ上の FlexVol / FlexGroup**・**Origin 側で atime 更新を無効化**・peering は GCNV 側から始まり **Origin クラスタで `cluster peer create` と `vserver peer create` を実行**と要求。**GCNV を Origin にできるのは ONTAP モードのときだけで、姉妹リポジトリ FSx-for-ONTAP-Adoption-Playbook はこのピアリング / Cache 方向を `documented` 段階で [GCNV ピアリングの未解決項目ノート](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/reference/gcp-to-fsx-ontap-peering-and-replication-open-items.md) に記録している。** 本行の要件は、ここに挙げた一次資料で裏取りしている |
| └ GCNV を Cache とする向きの他の記録 | 第三者の記録。この repo の測定とは別 | GCNV（ONTAP モード）を Cache、FSx for ONTAP を Origin とする向きは、HA VPN 経由のクラスタ / SVM ピアリング確立・GCNV 側 Cache ボリューム作成・GCE からの NFS 読み取りまでを他プロジェクトで一度観測した（第三者の実機記録）。出典は、GCNV の ONTAP モードでの HA VPN、ピアリング、FlexCache の構築を書いた第三者の Qiita の連載。このリポジトリの 2026-12-17 の測定値は[検証記録](verification/flexcache-gcnv-data-path.md)にある。組み合わせをベンダーが名指しした記載は、FSx for ONTAP 側（AWS）と GCNV 側（Google）のどちらにも無い |
| └ CVO と ONTAP Select | CVO は documented ではない。ONTAP Select は記載なし | CVO は AWS の[ブログ](https://aws.amazon.com/blogs/storage/caching-data-using-amazon-fsx-for-netapp-ontap/)が Origin になりうると書いているが**サービスのドキュメントではない**。**ONTAP Select は 3 者のいずれにも記載を見つけられていない** |
| **逆方向** — Google Cloud NetApp Volumes / Azure NetApp Files を Origin として FSx for ONTAP を Cache にできるか | **GCNV は条件つきで documented（2026-09-20）。ANF は未確認** | **GCNV: [「ONTAP-mode のボリュームは Origin にも Cache にもできる。それ以外のボリュームは Cache のみ」](https://cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/create-flexcache-volume)と明記。** つまり GCNV を Origin にできるのは ONTAP-mode のときだけで、通常のサービスレベルでは**できない**。**ANF 側は自身を Cache として記述しており、Origin になれるかの記載を見つけられていない。** いずれも AWS の対応構成表には無い。ONTAP ベースであることを根拠にしない（[移植性](portability.md)、[他クラウドとの接続経路](multi-cloud-connectivity.md)） |
| Google Cloud Filestore / Azure Managed Lustre / Azure Blob NFS / OCI File Storage を FlexCache の Origin または Cache にできるか | 機構として対象外 | ONTAP ではない。FlexCache は ONTAP 間のクラスタ / SVM ピアリングを要求する。**未確認とは区別する** |
| パートナー経由（Direct Connect と相手クラウドの専用線を相互接続プロバイダのファブリックで結ぶ）でのクラスタピアリング成立と、その経路での FlexCache 読み取り | 未確認 | 各サービスのドキュメント記載はあるが、この組み合わせを実機で追っていない（[他クラウドとの接続経路](multi-cloud-connectivity.md)） |
| 管理サービス（AWS Interconnect – multicloud）経由でのクラスタピアリング成立と、その経路での FlexCache 読み取り | 未確認 | サービスはドキュメント記載で、Google Cloud、Azure、OCI の 3 つとも GA（Azure は 2026-11 に GA、AWS 側の告知による）。**日本の対応ペアは東京と Google Cloud の東京だけなので、Azure や OCI、大阪で実機を追うには対応ペアのリージョンに環境を作る必要がある**（[他クラウドとの接続経路](multi-cloud-connectivity.md)） |
| AWS Interconnect – multicloud の物理リンク暗号化が MACsec かどうか | 未確認 | 製品ページの本文は規格名を挙げていない。MACsec を名指しした記述は Microsoft のブログに載った AWS 側の役員の発言だけで、**サービスのドキュメントで裏を取れていない**（[他クラウドとの接続経路](multi-cloud-connectivity.md)） |
| ONTAP が intercluster LIF に MACsec を提供するか | ~~未確認~~ → **この経路の documented な保護は TLS/PSK であり、MACsec は別経路の機能（2026-09-20 に調査）** | **ONTAP の MACsec が出てくるのは MetroCluster IP の文脈だけ** — [Cisco 9336C スイッチの WAN ISL ポート](https://docs.netapp.com/us-en/ontap-metrocluster/install-ip/task_switch_config_cisco_macsec.html)と、[サイト間のバックエンドトラフィック（NVlog・ストレージ複製）の end-to-end 暗号化](https://docs.netapp.com/us-en/ontap-metrocluster/maintain/task-configure-encryption.html)。**intercluster LIF に対する記載は無い。** そして cluster peering の暗号化は [PSK + TLS](https://docs.netapp.com/us-en/ontap/peering/enable-cluster-peering-encryption-existing-task.html) で、[9.6 以降は新規の peering 関係で既定で有効](https://docs.netapp.com/us-en/ontap-system-manager-classic/peering/task_creating_cluster_peer_relationship_starting_with_ontap_9_3.html)、[有効なら平文は流せない](https://docs.netapp.com/us-en/ontap-technical-reports/ontap-security-hardening/data-replication-encryption.html)。**「MACsec が無い」ではなく「この経路の暗号化は MACsec ではなく TLS/PSK として文書化されている」** |
| Origin あたりの Cache 数を増やしたときの挙動 | 未検証 | AWS ドキュメントは Origin ボリュームが 10 を超える場合に write-around を推奨しており、ファンアウト数の設計に影響する可能性がある |
| ONTAP 9.18.1 の FlexCache duality と、S3 Access Point をボリュームに接続することの関係 | 別の機構として扱う | 実装元も有効化方法も異なる。一方の対応状況を他方の根拠にしない。この構成はどちらも使わないため設計上の影響はない |
| Amazon S3 Files を**同一手法**で測った 4 方向の反映速度 | 検証済み | [実測記録](verification/s3files-measured.md)。2026-09-01、ap-northeast-1、NFSv4.2、アクセスポイント経由、`actimeo=0`、64 B、並列度 1、n=30、タイムアウト 0 件。S3 → ファイルは p50 1,533 ms、ファイル → S3 は p50 63,769 ms、マウント内は p50 10.7 ms |
| S3 Files のエクスポートが約 60 秒のバッチング窓を持つこと | 検証済み | 同記録。30 回すべてが 63.8〜66.3 秒。**対照:** CloudWatch `ExportAge` の peak 66.06 秒がクライアント側 max 66.33 秒と 0.27 秒差で一致 |
| S3 Files のインポート側の上限値 | 検証済み（範囲のみ。上限は未確定） | 同記録。クライアント側 p50 1,533 ms / max 14,357 ms に対し、CloudWatch `ImportAge` peak は 62,800 ms。**2 系統が一致しないため上限値ではない** |
| S3 Files でしきい値の両側の読み取り遅延が変わること | 検証済み（**経路差として分離済み**） | 同記録。**オブジェクトサイズを 64 KiB に固定し取り込みしきい値だけを動かした**測定で、高性能ストレージ上 p50 10.8 ms 対 バケット直読 p50 55.0 ms（n=30 ずつ）。経路だけで約 5.1 倍。混ざった状態で見えていた 3.8 倍（64 KiB 対 4 MiB）より大きい |
| S3 Files の削除の反映（両方向） | 検証済み | 同記録。S3 `DeleteObject` → マウントから消えるまで p50 1,524.9 ms、マウント上の `unlink` → `HeadObject` が 404 になるまで p50 64,941.5 ms（n=10、タイムアウト 0） |
| S3 Files の上書きの反映（両方向） | 検証済み | 同記録。S3 → ファイル p50 1,632.1 ms、ファイル → S3 p50 64,975.9 ms。**内容一致で判定**し、中途半端な内容が見えた試行は 0 件。2 回の書き込みは全 10 キーで 2 バージョンになった |
| S3 Files でマルチパートアップロード中の部分オブジェクトがファイル側に見えるか | 検証済み（見えないことを確認） | 同記録。パート 1 の 20 秒後で 3/3 見えず、`CompleteMultipartUpload` 後は 3/3 見える（対照）。**この構成と同じ挙動** |
| S3 Files で同一キーを両側から変更したときの挙動 | 検証済み | 同記録。**バケット側が正本になる**（3/3 が S3 の内容に収束）。ファイル側のバージョンは `.s3files-lost+found-<file-system-id>` へ移され、エントリが 0 → 3。**対照:** CloudWatch `LostAndFoundFiles` の peak 3.00 が一致 |
| `.s3files-lost+found-*` の可読性 | 検証済み | 同記録。ファイルシステムのルートにあり `0700 root:root`。**アクセスポイントでサブディレクトリを root にしている場合は見えず**、読むには `s3files:ClientRootAccess` が必要 |
| S3 Files のマウントヘルパーが `actimeo=0` を honoured するか | 検証済み | 同記録。効く。ただし実効値は `acregmin=0,acregmax=0,acdirmin=0,acdirmax=0` で、**文字列 `actimeo` は現れないため文字列一致では偽陰性になる** |
| **S3 API で書いたオブジェクトのファイルシステム上の所有者** | 検証済み | 同記録。**`root:root`**（ファイル 0644 / ディレクトリ 0755）。アクセスポイントで非 root にマップした利用側は S3 が作ったディレクトリに書き込めない。読み取りは通る。公開ドキュメントに記載を見つけられていない |
| S3 Files の同期ロールの信頼ポリシーのプリンシパル | 検証済み | 同記録。`elasticfilesystem.amazonaws.com`（公式記載どおり）。**対照:** サービスが EventBridge ルールを `ManagedBy: elasticfilesystem.amazonaws.com` で作成したことを確認。作成 API の成功は根拠にしない |
| S3 Files のリソース作成に要する時間 | 検証済み（1 回のみ） | 同記録。ファイルシステムは初回ポーリングで `available`、マウントターゲットは 77 秒。**公開記事の「数分〜十数分」と一致しない。1 回しか作っていないため代表値ではない** |
| S3 Files の実測コスト | 検証済み | 同記録。CloudWatch の課金バイトから算出し、この計測 1 回で **$0.001023**（S3 Files の 3 次元のみ）。`actimeo=0` のためメタデータ読み取りがデータ読み取りの約 10 倍 |
| S3 Files の整合性モデルをどの語で表現するか | **AWS 自身が公開ページ間で 3 つの語を使い分けている（2026-10-10 に再確認）** | 3 ページが別の語を使う。(1) [features ページ](https://aws.amazon.com/s3/features/files/)は **"with NFS close-to-open consistency"**、(2) [サービス説明](https://docs.aws.amazon.com/help-panel/AmazonS3/latest/console/hp-s3-files-page.html)は **"file-system access semantics such as strong data consistency and file locking"**、(3) 参照した User Guide 側は **"read-after-write"**。**3 つは同じ整合性モデルを指す語ではない。** 引用するときは、どのページの語かを出典とともに明記する。1 つを代表語として選ばない |
| S3 Files を Lambda / ECS / EKS からマウントしたときの挙動 | 未検証 | 対応コンピュートに含まれるが EC2 でのみ確かめた |
| S3 Files のインポート側の上限値 | 未確定 | クライアント側 max 14.36 秒と CloudWatch `ImportAge` peak 62.80 秒が一致しない。2 系統が一致しないため上限として使わない |
| S3 Files 単一マウントのスループットの頭打ち | 検証済み（1 台 1 回のサンプル） | [実測記録](verification/s3files-throughput-measured.md)。2026-10-10、c5n.9xlarge、非圧縮 600 GiB、VDBENCH 512 スレッド。1 MiB 逐次読み **1,104.9 MB/s**、そのとき `efs-proxy` プロセス CPU 97〜98%（1 コア飽和、他はアイドル）。**頭打ちはホストのコア数でなく単一 efs-proxy プロセスの CPU。** c5n.2xlarge の約 450 MB/s（[別記録](verification/s3files-vs-flexcache.md#nconnect-非対応が持つ意味)）からホストを太くして上がったが、構造は同じ。4 KiB ランダム読みは約 15,839 IOPS |
| S3 Files のクライアント台数に対する集約スループット | 検証済み（1 回のサンプル） | [実測記録](verification/s3files-throughput-measured.md#s-4--クライアント台数の集約1--8-台)。2026-10-10、c5n.2xlarge ×8、1 MiB 逐次読み、共有エポック。**8 台で 8.01x の線形、1 台あたり 785〜802 MB/s で一定。** 重ならない範囲（disjoint）でも線形（8 台合計 7,210 MB/s）。**FSx for ONTAP の S3 Access Points 経由（S3 API、128 MBps 構成）の台数試験（書き込み 4 台まで 1.01 倍、読み取り 2 台以降 約 600 MB/s で平ら）とは逆。経路と構成が違うので同条件の比較ではない。** 8 台超の頭打ちは未測定 |
| S3 Files の warm/cold（高性能ストレージ対バケット直読）の clean な差 | 未完了 | [実測記録](verification/s3files-throughput-measured.md#s-3--s3-files-のキャッシュ温度高性能ストレージ-と-バケット直読方法の限界つき)。しきい値を取り込み後に下げても既存データは追い出されず、clean な cold にならない。c5n.9xlarge では warm 5.33 ms・真のバケット直読 4.05 ms でばらつきの範囲。t3.small での 5.1x 差は再現せず。初回アクセス前にしきい値を分けて作り直す必要がある。**別設計の測定**（64 KiB を 1 ファイルずつ別ディレクトリに置き、読む直前に毎回 `drop_caches`、c5n.9xlarge 1 台、並列度 1、2026-10-19）では、初めて読むファイルの p50 が 230.22 ms、2 分後の再読みが 18.71 ms（各 n=360、[測定記録](verification/s3files-warm-cold-latency-measured.md)）。ただし `DataReadBytes` が初回と再読みで同じ値を示し、経路（バケット直読か、取り込み後の高性能ストレージか）は区別できていないので、未完了のまま |
| FSx for ONTAP の S3 Access Point で、ALL へ変更後に capacity pool に配置されたオブジェクトを読んだときの、SSD 側に対する p50 の差 | 検証済み（1 回のサンプル。差を capacity pool から読んだ遅れとは読めない） | [実測記録](verification/s3files-throughput-measured.md#s-5--fsx-for-ontap-s3-access-point-の階層別読み取りssd-と-capacity-pool)。2026-10-10、ap-northeast-1、SINGLE_AZ_1 / 128 MBps、tiering NONE で作成して ALL へ変更、ローカル端末から、並列度 1。p50 は SSD 側が 46.5 / 58.6 / 116.0 ms（64 KiB / 1 MiB / 5 MiB、166〜407 リクエスト）、ALL へ変更後が 56.4 / 74.0 / 121.3 ms（n=10）。cold の窓の読み取り 33 回で `CapacityPoolReadOperations` が 0 回で、読み取りが capacity pool に届いていない。交互でなく、cold 側のスクリプトと生のサンプルは残っていない。ONTAP バージョンは特定できず。VPC 内の EC2 から読んだ結果は次の 2 行 |
| FSx for ONTAP の S3 Access Points で、ALL ボリュームのオブジェクトを読んだときの、1 回の `GetObject` あたりの `CapacityPoolReadOperations` | 検証済み（Single-AZ の 1 ファイルシステム、1 日、ALL だけを読んだ 4 バッチ。CloudWatch の操作数。操作数が請求にそのまま出ることは別の日に 1 回確認したが、`GetObject` 1 回あたりの請求件数は未確認） | [測定記録](verification/fsx-ontap-cpool-read-operations-measured.md)。2026-10-20、ap-northeast-1、SINGLE_AZ_1 / 128 MBps、ONTAP 9.19.1P3、同一 AZ の c5n.xlarge、並列度 1。4 MiB が 1 個あたり 34.67〜36.73 回（各 30 個）、1 MiB が 7.13 回と 7.63 回、64 KiB が 0 回。**ALL と SSD を交互に読んだバッチを含む 35 バッチのうち 18 バッチは、データが capacity pool にあるのに 0 回で、原因は未確認。** 測定窓の外にも書き込み時に 4 KiB の GET が 256 回（Single-AZ）と 205 回（Multi-AZ）立った。モデルの 1 件との対応は未確認 |
| VPC 内の EC2 から、capacity pool に届いた 4 MiB を読んだときの、SSD に対する ALL の `GetObject` 遅延の差 | 検証済み（Multi-AZ 第 1 世代の優先 AZ は 4 バッチ × 30 対、Single-AZ は 1 バッチ） | [測定記録](verification/fsx-ontap-tier-latency-in-vpc-measured.md)。2026-10-20、ap-northeast-1、128 MBps、ONTAP 9.19.1P3、並列度 1。差の中央値は Multi-AZ 優先 AZ で +110.4 ms（バッチごとに +104.5〜+122.4）、Single-AZ の届いた 1 バッチで +122.4 ms。**操作数が 0 回のバッチ（1 MiB と 64 KiB の大半）の差 −10.1〜+7.8 ms は、capacity pool の遅延ではない。** SSD 側の 4 MiB は p50 が 75.0〜152.1 ms と開き、2 峰になるバッチがあった。スタンバイ AZ のクライアントは各サイズ 1 バッチで、AZ による差とは読めない。オンプレミスのクライアントは未測定 |
| S3 Files を KMS カスタマー管理キーで暗号化した場合 | 未検証 | SSE-S3 のみで確かめた |
| S3 Files の破棄順序の制約 | 検証済み | [実測記録](verification/s3files-measured.md)。エクスポート待ちがあると `delete-file-system` が `ConflictException` を返す（`--force-delete` で強制可、未エクスポートデータは失われる）。**`PendingExports` は 0 を報告していても拒否される。** ファイルシステムが付いているバケットは `BucketHasS3FileSystemAttached` で削除不可なので、バケットは最後ではない |
| `environments/s3files-compare/template.yaml` の CloudFormation デプロイ | 検証済み | 2026-09-01、`CREATE_COMPLETE` まで 375 秒、6 リソースすべて作成、`UPDATE_COMPLETE` も確認。**cfn-lint が通ったうえでデプロイ時に 2 件の欠陥が判明**（セキュリティグループ規則の説明文にアポストロフィ、および出力が「未デプロイ」と誤記） |
| S3 API 経路のスループット / IOPS / 並列度（S3 Access Point と Amazon S3） | 検証済み | [実測記録](verification/throughput-iops-concurrency.md)。2026-09-01、ap-northeast-1、c5n.9xlarge（50 Gbps 保証値）、同一ホスト・同一コード、1 MiB と 8 MiB、並列度 1/4/16/64、各点 30 秒、リトライ無効。**FSx for ONTAP 側の書き込みは購入した 128 MBps の構成で止まる（8 MiB 並列 16 で 129.5 MB/s、503 は 0 件）。同じファイルシステムの読み取りは 579.3 MB/s で指定値の 4.5 倍。** Amazon S3 側は書き込み 757.9 MB/s（弾性、購入した指定値ではない） |
| 書き込みスループットに効く上限が 3 つあり、指定値はそのうち 1 つでしかないこと | 検証済み（公式表 + 実測で確認） | [実測記録](verification/throughput-iops-concurrency.md)。指定値を 128 → 2048 MBps に上げると書き込みは 129.5 → 497.1 MB/s。**128 の構成では購入した指定値が上限として効き（101%）、2048 の構成では効かなかった。** ap-northeast-1 の第一世代 Single-AZ では、**既定の SSD IOPS から来る 768 MBps/TiB** と HA ペアあたりの書き込み上限 750 MBps が先に効く（[性能仕様](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/performance.html)）。**throughput capacity だけを上げても、SSD IOPS が既定のままならディスクスループットの上限は動かない。** 当初この 768 を「SSD 容量から来る固定の天井」と書いたのは誤りで、IOPS のプロビジョニング量で動く（下記の SSD IOPS の行） |
| **第二世代の指定値が読み取りの上限ではないこと** | 検証済み | [実測記録](verification/throughput-capacity-burst-and-baseline.md)。2026-09-10、ap-northeast-1、第二世代 SINGLE_AZ_2 **1,536 MBps**、SSD 8,192 GiB、ONTAP 9.18.1P6、1 MiB 逐次読み・`nconnect=16`・512 スレッド・`o_direct`、1,800 GiB の非圧縮ファイル。**2,882 MB/s（指定値の 1.88 倍）が 27 分 10 秒続き、10 秒で 1,439 MB/s（指定値の 0.94 倍）へ落ちた。** 短い窓（150 秒）を互いに素な冷えた領域で 2 回測ると 2,878.5 と 2,883.0（差 0.16%）で、**再現しているのはバースト中の値である。** 公開仕様の同じ行はディスクベースライン 1,536・ディスクバースト 3,125 で、実測はその 92.2% と 93.7% |
| **ディスクスループットのバースト枠の持続と回復** | 検証済み（持続時間は 1 回の観測） | 同記録。`FileServerDiskThroughputBalance` が 99% → 0% へ 27 分で落ち、**残枠 0 になった時刻とクライアント側の段差が一致した**（別系統の 2 観測）。無負荷での回復は **5 分あたり約 17 ポイント、満タンまで約 30 分**（4 点、線形）。消費側も 5 分あたり 16〜17 ポイント。**枠が尽きた状態で 600 秒測り直して 1,439 MB/s（振れ幅 0.35%）。** **持続時間 27 分は 1 回しか測っていない**（傾きは各 4 点以上） |
| **どちらの上限に当たったかは持続測定でしか判定できないこと** | 検証済み | 同記録。バースト中は `NetworkThroughputUtilization` 98% と `DiskReadBytes` 3,125 MB/s が同時に天井に見える。**この構成ではネットワークベースラインとディスクバーストがどちらも 3,125 で、同じ数字だから区別できない。** 枠が尽きたあとの 1,439 がディスクベースライン 1,536 の 93.7%（ネットワークベースラインの 46%）であることが、律速をディスク側と判定した |
| **`FileServerCacheHitRatio` = 100% がキャッシュから返っている証拠にならないこと** | 検証済み | 同記録。`DiskReadBytes` がディスクの天井 3,125 MB/s を出している同じ窓で 100% を返した。インメモリキャッシュ 64 GB に対しファイルは 1,800 GiB、NVMe は不在。**逐次の先読みがディスクからメモリへ載せ、クライアントへはメモリから返すため比率としては命中になる。** 判定に使うのは `DiskReadBytes` と `FileServerDiskThroughputUtilization`（後者は**ベースラインに対する比なので 100% を超える**。実測中央値 203.5%） |
| **到達できる SSD IOPS の上限が指定値で決まること** | documented（+ 部分的な実測） | [performance](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/performance.html) の第二世代 Single-AZ の表で 1,536 MBps の SSD IOPS はベースライン 50,000・バースト 65,000、同ページが「追加でプロビジョニングしても到達上限はスループット容量で決まる」と明記。**この構成に 200,000 IOPS のプロビジョニングは API に受け付けられた**（[実測記録](verification/throughput-capacity-burst-and-baseline.md)）。追加分 175,424 IOPS は月 $3,578 で、**うち月 $3,060 分は到達できない。** **IOPS が律速するシェイプで実測した**（[F-9](verification/perf-matrix-results.md#4-kib-ランダム読みが指定-iops-に比例すること)、2026-09-16）。**6,144 MBps 指定のファイルシステムで、4 KiB ランダム読みのディスク IOPS が 195,905 に達した** — 指定 200,000 の 98% で、この指定値はこの構成では到達できる。指定値を 100,000 へ下げるとクライアント可視の IOPS も正確に半分になった（131,413.5 → 66,016.9）。**上の「到達できない」は 1,536 MBps を選んだ場合の話で、6,144 MBps には当てはまらない** — 到達上限がスループット容量で決まるという公開仕様どおりの挙動である。**反転対照は未取得**（指定 IOPS の変更はストレージ容量更新として 6 時間のクールダウンを持つ） |
| **NVMe リードキャッシュが第二世代 Single-AZ では 6,144 MBps にしか存在しないこと** | 検証済み（公式表 + 実測） | 同表の NVMe 列が 384〜3,072 で「—」、6,144 で 1,900 GB。**1,536 の実機で `system/node/external-cache` がレコードを 1 件も返さず、`is_enabled: false` を返すのでもなかった**（[実測記録](verification/throughput-capacity-burst-and-baseline.md)）。第一世代 ap-northeast-1 の表が列そのものを落としている件とは別（[そちらの実測](verification/throughput-iops-concurrency.md#nvme-読み取りキャッシュの有無と影響)） |
| FSx for ONTAP の S3 API 経路の 1 リクエスト固定費 | 検証済み | 同記録。並列度 1 の p50 は 1 MiB で 363.7 ms、8 MiB で 331.5 ms。**サイズではなくリクエストあたり約 330 ms が支配する**ため、直列に PUT する実装は購入した指定値を使い切れない |
| ファイル経路のスループット（NFS、逐次、O_DIRECT） | 検証済み | 同記録。FSx for ONTAP は書き込み 129.6 MB/s（指定値の上限）、読み取り 1130.8 MB/s。S3 Files は書き込み 248.2 MB/s、読み取り 369.6 MB/s（8 ストリーム、頭打ちではなくそこで止めた値）。**マウントは揃わない**（FSx for ONTAP は NFS 4.1 直接、S3 Files は `efs-proxy --tls` 経由の NFS 4.2）。**読み取りの 1130.8 はゼロ埋めデータでの測定で、2026-09-02 に非圧縮で測り直すと同じ構成で 297〜317 MB/s だった。書き込みの 129.6（指定値の上限）は非圧縮でも 133.4 で変わらない。** 書き込みが指定値に追随するという結論は残るが、**この行の読み取り側の数値は撤回する** |
| FSx for ONTAP NFS の rsize/wsize が要求どおりにならない条件 | 検証済み | 同記録。**`tcp-max-xfer-size` が既定の 65536 のとき**、1048576 を明示しても NFSv4.1 / NFSv3 の両方で 65536 になる。**要求は黙って引き下げられ、マウントは成功する。** これは既定値での上限で、ファイルシステムの上限ではない。`tcp-max-xfer-size` を 1048576 に上げると `rsize=1048576` が通る（[再測定](verification/throughput-iops-concurrency.md#転送サイズ-1-mib-での再測定2026-09-18-倍率の不変)） |
| コールドリード（128 MBps 構成） | 検証済み（ただしペイロードに限定あり） | [実測記録](verification/throughput-iops-concurrency.md)。2026-09-01、128 MBps、16 GB のインメモリキャッシュに対して 24 GiB を介在させて分離。**warm 1164.1 MB/s、cold 751.0 MB/s（比 1.55x）。** **当初 1130 MB/s をファイル経路の読み取り性能として書いたのは誤りで、キャッシュを測っていた**（この結論は動かない）。一方 **cold 751.0 を「768 MBps/TiB の 97.8%」と読んだ解釈は取り下げた。** `/dev/zero` を書いたファイルの読み取りであり、ONTAP はゼロブロックをディスクに行かずに返すため、751.0 と 768 が近いのは偶然。**2026-09-02 に同じ構成・同じ介在量でデータだけを非圧縮に変えて測り直すと warm 297.8 対 cold 297.2、比 1.00。warm と cold の差は存在しない。** 1164.1 が出たのはキャッシュから返っていたからではなく、**ゼロブロックがストレージに行かないから**。この行の 2 つの数値は撤回する（[詳細](verification/throughput-iops-concurrency.md#b--128-mbps-構成の-warm-と-cold-の一致非圧縮)） |
| コールドリード（2048 MBps 構成、非圧縮ペイロード） | 検証済み | [実測記録](verification/throughput-iops-concurrency.md#2048-mbps-構成でのコールドリード4-回測って-3-回捨てた)。2026-09-01。400 GiB のボリュームに 256 GB のキャッシュを超える 280 GiB を置き、`nconnect=16`・AES-CTR の非圧縮データ・インライン効率化オフで測定。**SSD IOPS 3,072（`AUTOMATIC`）で 286.1 MB/s、40,000（`USER_PROVISIONED`）で 2042.1 MB/s（7.14 倍）。** 後者は指定値のディスクスループット 2,048 MBps の **99.7%**。NVMe 読み取りキャッシュを有効に戻すと 2232.0（1.09 倍）。**4 回測って 3 回捨てており、捨てた理由（クライアントの単一フロー上限・ゼロブロック検出・IOPS 律速）が本体より重要** |
| SSD IOPS のプロビジョニングがディスクスループットの上限を動かすこと | 検証済み | 同記録。`AUTOMATIC` 3,072 → `USER_PROVISIONED` 40,000 だけを変え、他は一切変えずに同じ 280 GiB を測定。**286.1 → 2042.1 MB/s。** 公式ドキュメントの「達成できるディスクスループットと IOPS は、throughput capacity から決まる水準と**プロビジョニングした SSD IOPS から決まる水準**の小さい方」という記述と整合。オンライン更新で `UPDATED_OPTIMIZING` が **18 分**。**2026-09-02 に再測すると 286.1 → 2667.2 で、「2,048 MBps の 99.7%」という一致は再現しなかった。** さらに CloudWatch を見ると速い側の読み取りは**バイトの 98.5〜99.9% がディスクに行っていない**。280 GiB はこの構成のキャッシュ 238 GiB を 18% 超えただけだった。**2026-09-17 に作業セットをキャッシュの 2.15 倍（512 GiB）にして測り直した。** 低い側は `DiskIopsUtilization` **112%** で飽和し、**読んだバイトの 82〜103% がディスクから来ている** — **「SSD IOPS が水準を決める」は実測と一致する。** ただし**倍率は 4.86 倍で、7.14 倍は再現しない**（256.47 → 1,246.67）。**高い側を止めているものは未特定**（[再測定](verification/throughput-iops-concurrency.md#キャッシュを超える作業セットでの再測定2026-09-17)） |
| 既定の NFS マウントが単一 TCP 接続で約 590 MB/s に張り付くこと | 検証済み | 同記録。同じマウントでストリーム数 1 / 4 / 8 の読み取りが 588.1 / 589.9 / 589.7 MB/s と**動かない。** 590 MB/s は 4.7 Gbps で VPC 内の単一フロー上限に相当。`nconnect=16` を付けると同じ測定が 2000 MB/s 級になる。**クライアント側の無料のレバー**。**2026-09-02 に別のファイルシステムで再現。613.1 / 618.7 / 618.7 に対し `nconnect=16` で 1140.6 / 2904.6 / 3062.8。** **2026-09-05 に 3 回目の再現。さらに SMB（574.24）と EFS（499.79）でも同じ範囲に入り、EFS は Provisioned でも動かなかった**（[プロトコル別測定](verification/perf-matrix-results.md)）。**この所見はこの検証で最も強く裏づけられたもの** |
| 圧縮可能ペイロードでの測定がストレージ側の上限として使えないこと | 検証済み | 同記録。`/dev/zero` で書いた 280 GiB の読み取りが **3067.3 MB/s**、指定値のディスクスループット 2,048 MBps の 1.5 倍・既定の 768 MBps の 4 倍で返った。ボリュームの `space_savings.dedupe_percent` は **67%**。測定スクリプトの既定ペイロード（1 バイトの繰り返し）も同じ性質を持つため `--body random` を追加した |
| 指定値を上げると読み取りが半分になる現象 | 検証済み（再現しないことを確認） | 同記録。新しいファイルシステムで同じ構成変更（128 → 2048 MBps）をしても warm は 1164.1 → 1154.8 MB/s でほぼ不変。最初に観測した 589.7 MB/s は再現しない。**ただし 1164.1 / 1154.8 はいずれもゼロ埋めデータ。非圧縮では 128 MBps 構成の読み取りは 297〜317 MB/s、2048 MBps 構成では 613〜619（`nconnect=16` で 3062.8）で、指定値を上げると上がる。「半分になる現象は再現しない」という結論は残る** |
| 2048 MBps の構成で NVMe 読み取りキャッシュが存在するか | 検証済み | 同記録。**存在し有効**（`system node external-cache` が両ノードで `is_enabled: true`）。128 MBps の構成では 0 件。**リージョン別の性能仕様表には NVMe の列がなく、デプロイタイプの節の記述が正しい** |
| NVMe 読み取りキャッシュが大きい逐次 IO で不利に働くか | 検証済み（影響しないことを確認） | 同記録。無効化して再測定し、書き込み 763.1 → 768.0、読み取り 1154.8 → 1152.9 MB/s。差は 1% 未満。**AWS の当該注記が第二世代限定であることと整合。** これらはゼロ埋めデータの測定なので**絶対値をディスク側の上限と比べてはいけない**が、同じ潰れ方をした 2 つの相対比なので「差が 1% 未満」という結論は成立する。非圧縮データでの寄与は別に測っており、キャッシュに入らない 280 GiB の読み取りで **1.09 倍**（2042.1 → 2232.0） 非圧縮での寄与 1.09 倍は 2026-09-02 に **1.095 倍**として再現した |
| 小さいオブジェクトの IOPS 上限 | 検証済み | 同記録。4 KiB / 64 KiB、並列度 1/16/64/256。**書き込みは約 420 req/s、読み取りは約 600 req/s で頭打ちになり、SSD IOPS 3,072 に到達しない**（公称値の 14〜20%）。サイズをほぼ問わない（4 KiB と 64 KiB で書き込み 415.3 対 415.9）。並列度 256 は 64 より改善しない。**律速は S3 Access Point のリクエスト経路で、ストレージの IOPS ではない** |
| 同一ファイルシステム・同一の指定値での NFS と S3 Access Point の書き込み差 | 検証済み（数値を差し替え） | [実測記録](verification/throughput-iops-concurrency.md#差の-41-がどこへ行くか同じカウンタで両経路を測る)。**当初の 768.0 対 497.1（35% 差）は取り下げた。** 両者は別種に潰れた圧縮可能ペイロードの測定で、比を取る前提が成立していなかった。両経路とも非圧縮ペイロード・インライン効率化オフ・SSD IOPS 40,000 で、**同じ ONTAP ボリュームカウンタ**で測り直すと **S3 Access Point 414.0 MB/s 対 NFS 702.1 MB/s（59.0%、差 41%）。** 差はボリュームに届く IO の形にあり、S3 経路は **8 MiB の単一 IO をサービス時間約 1.01 秒で毎秒 49.3 回**（同時 50 本程度）、NFS 経路は **64 KiB の IO を 5.2 ms で毎秒 10,700 回** |
| 単一接続の約 500〜590 MB/s が 1 フロー上限であること（FSx for ONTAP 側） | 検証済み（**FSx for ONTAP の 2 プロトコルで再現。EFS は別の上限だった。ただし上限は 1 つではない** — [9.08 Gbps の位置にも出る](verification/perf-matrix-results.md#1-接続の値がデプロイごとに-2-つの位置に出ること)） | [プロトコル別測定](verification/perf-matrix-results.md)。2026-09-05。FSx for ONTAP NFS 591.62（4.7 Gbps）、FSx for ONTAP SMB 574.24（4.6 Gbps）、EFS 素マウント 499.79（4.0 Gbps）。**製品もプロトコルも違うのに同じ範囲に入る。** AWS は性能ページに全二重 5 Gbps/フローの上限と、`nconnect` / SMB Multichannel で超えられる旨を記載。**対照として EFS を Provisioned 1,024 MiBps で測ると 499.79 MB/s / 1,024.410 ms で Elastic と小数第 2 位まで同一。スループットモードの制限ではない** |
| EC2 の 1 クライアントあたりが 5 Gbps（約 625 MBps）であること | **documented。ただし iSCSI の実測は 1 本で 1.82 倍だった** | [Provisioning iSCSI for Linux](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/mount-iscsi-luns-linux.html) と [Provisioning NVMe/TCP for Linux](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/provision-nvme-linux.html) が、セッションを増やす手順の前置きに「Amazon EC2 single client maximum of 5 Gbps (~625 MBps)」と書き、配置グループ外の単一フロー 5 Gbps は [Amazon EC2 instance network bandwidth](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-network-bandwidth.html) にある。**この環境のファイルプロトコルでの実測は 625 MBps ではなく、NFS 591.62（94.7%）・SMB 574.24（91.9%）だった。** **iSCSI では 2026-09-12 に測った。数えた TCP 1 本で 1,135.18 MB/s（9.08 Gbps）= 除数の 1.82 倍、2 本でも同じ値、16 本で 1,970.43 MB/s = 除数からの予想の 0.20 倍。**「必要帯域 ÷ 625 = セッション数」は両方向に外れる（[結果](verification/perf-matrix-results.md#625-mbps-の除数との差)）。**ファイル側は同じ環境で 4.73 / 4.59 Gbps に着地しており、iSCSI の 1 本がその約 2 倍を運んだ理由は確認していない** |
| **iSCSI 逐次読みのデプロイ間の再現性** | **検証済み（2 デプロイ。分布ではない）** | [測り直し](verification/perf-matrix-results.md#公開値との対応)。1 セッションが 1,135.18（2026-09-12）と 1,135.19（2026-09-15、別デプロイ・別ファイルシステム）、両ポータルは 2 デプロイとも 1,135.18。**差は 0.01 MB/s。**「iSCSI は再現性を測っていない」という以前の記述はここで更新した。**ただし 2 点であり、multi（16 セッション）は依然 1 デプロイのみ** |
| iSCSI のスループット（セッション数 1 / 2 / 16） | **検証済み** | [F-1 の結果](verification/perf-matrix-results.md#f-1-iscsi-の実測)。2026-09-12、6,144 MBps・SSD 4,096 GiB・プロビジョンド 200,000 IOPS、NVMe リードキャッシュ無効、600 GiB の LUN を `dd` で全面充填済み、VDBENCH 5.04.07 直接・512 スレッド・300 秒。**raw device の値であり、ファイルシステムを載せた構成の実測ではない。窓が 300 秒なのでベースラインでもない** |
| NVMe/TCP のスループット | **検証済み** | [F-2 の結果](verification/perf-matrix-results.md#f-2-nvmetcp-の実測)。2026-09-13、F-1 と同じテンプレート・同じサイズ・同じ充填手順の**別の**環境。**I/O キュー 1 本で 591.64 MB/s（NFS 単一接続の 591.62 と 0.02 差）、AWS が示す `connect-all` 1 回で 2,366.49 MB/s。** 接続 1 本のときと documented な手順のままのときで **順序が入れ替わる。倍率は書かない** — 分母と分子が別のファイルシステムから来る。 **`--nr-io-queues=36` を要求しても実効は 4 のままだった**（ONTAP 側の割り当てが上限）。**`queue_count` は admin queue を含み `NCQA + 1` に一致** |
| **同一ファイルシステム上での iSCSI と NVMe/TCP の比較** | **検証済み（1 接続では差が無い。2 デプロイで一致）** | [測り直し](verification/perf-matrix-results.md#同一ファイルシステムでの-iscsi-と-nvmetcp)。2026-09-14〜15、ONTAP 9.18.1P6、`ap-northeast-1`。**1 本の 1,800 GiB ボリュームに 600 GiB の LUN と 600 GiB の namespace を同居**させ、`lun=` の 1 行だけが違うパラメータファイルで測った。**iSCSI 1 セッション 1,135.19 対 NVMe/TCP I/O キュー 1 1,135.88 MB/s、差 0.06%。公開済みの組から読める 1.92 倍はプロトコルの性質ではなかった。** `connect-all` は 2,366.32 で公開値 2,366.49 と 0.007% 一致、4 KiB ランダム読みは 3 構成とも 4% 以内。**外れたのは公開の single モードの 591.64 だけで、その原因は未確認**（公開時は 4 ワークロードすべてが 591.5〜591.7 に張り付いており、1 フローの上限の形をしていた） |
| ブロックでキャッシュ常駐と非常駐が 2 つの上限に分かれるか | **検証済み（分かれない）** | [F-3 の結果](verification/perf-matrix-results.md#f-3-と再現性の実測)。2026-09-13。作業セット 60 GiB（インメモリキャッシュ 256 GB の 0.23 倍）と 600 GiB（2.3 倍）で **3,407.55 対 3,407.59 MB/s、0.001% 差。** ファイル側の 0.18 倍は再現しない。**分かれない理由は未確認**（「常駐側もキャッシュから返っていない」と「上限が経路の手前にある」を区別していない） |
| 同じ構成の NVMe/TCP 逐次読みの再現性 | **検証済み（run 内は再現、環境間は再現しない）** | 同記録。**1 つの接続の中で 3 回測って 0.18% 差**（3,401.49 / 3,407.60 / 3,407.59）。しかし**同じ documented な手順・同じテンプレート・同じ交渉結果の 3 環境で 1,288.87 / 2,366.49 / 3,401〜3,408 と 2.64 倍ぶれた。** 測定のばらつきではない。**候補は「ANA が使えないのでどちらのコントローラのデバイスを測ったかがデプロイごとに変わる」ことで、2026-09-15 に検証した — [F-5](verification/perf-matrix-results.md#ana-経路の寄与とデバイス番号が経路を表さないこと) では経路で 1.33 倍あった。**ただし**その帰属そのものがデプロイに依存する** — 別デプロイの対照では optimized 2,366.47 対 non-optimized 2,350.58 で **0.7% しか違わない**（[F-8](verification/perf-matrix-results.md#f-5-の-133-倍が再現しなかったこと)）。**説明できる幅は 0.7% から 1.33 倍の間で、どちらが典型かは分からない。残りは未説明。** 単一の数値を「この構成の値」として引用しない |
| ANA マルチパスでの NVMe/TCP | **検証済み（Rocky Linux 9.7 で実測。Amazon Linux 2023 のカーネル 3 系統では使えない）** | [ANA の対照](verification/perf-matrix-results.md#ana-を有効にした-nvmetcp同一ファイルシステム上での対照)。2026-09-15、**同一ファイルシステム・同一 namespace・同一充填データ**で AL2023 と並べた。**ANA は 2 つのコントローラを 1 デバイスに統合し、逐次読みを 23% 上げた**（2,909.49 対 optimized 単独 2,366.47）。**ただしこの 23% を経路の寄与として引用しないこと** — 比べた 2 つを時間をまたいで測っており、逐次読みの値は配置で 1.85 倍動き、経路別には 2 本目へ 1 バイトも流れていない（[F-8](verification/perf-matrix-results.md#4-kib-ランダム読みは経路をまたいで足し合わさらない)）。**測定そのものは有効で、帰属だけが否定されている**。**`/sys/module/nvme_core/parameters/multipath` が `Y` を返し、`optimized` / `non-optimized` を報告する** — AWS の手順の検証はこの構成では成立する。**`iopolicy` は `queue-depth`** で、設定したのは `nvme-cli` が入れる `71-nvmf-netapp.rules`（既定の `numa` ではない）。**4 KiB ランダム読みは足し合わさらず**、optimized 単独と 0.02% 一致。**`round-robin` / `numa` での値、書き込み、RHEL 本体での値は未測定** \| [AL2023 側の確認](verification/perf-matrix-results.md#ana-マルチパスが-amazon-linux-2023-で使えないこと)。2026-09-15 に `amazonlinux` リポジトリのカーネルパッケージから config を取り出して確認し、**6.1.186-228.374 / 6.12.103-127.188 / 6.18.48-107.148 のすべてが `# CONFIG_NVME_MULTIPATH is not set`** だった。**したがって AWS の手順が示す「`Y` が返れば成功」という検証は AL2023 では成立せず**、2 つのコントローラは 1 デバイスに統合されない。**「RHEL 9.3 前提の手順が AL2023 でそのまま通る」と読まない。** 以前は「2 日間に返された AMI に限る」と書いていたが、**確認はカーネル 3 系統に広がった。** ANA を有効にした値は別ディストロでしか測れないため、**Rocky Linux 9.7 で測った**（左の実測） |
| **単一接続の値がデプロイごとに 2 つの位置に出ること** | **検証済み（原因は未確認）** | [F-5](verification/perf-matrix-results.md#1-接続の値がデプロイごとに-2-つの位置に出ること)。1 接続の 1 MiB 逐次読みが **4.73 Gbps（約 591.65 MB/s）と 9.08 Gbps（約 1,135.5 MB/s）の 2 つの位置**にしか出ない。**同じデプロイでは iSCSI と NVMe/TCP が同じ位置に出る**（F-4 は両方 9.08、F-5 は両方 4.73）。**デプロイ内では接続をやり直しても 0.01 MB/s 以内で安定**（4 回）。documented な単一フローの 5 / 10 Gbps の位置だが、**何がどちらになるかは切り分けていない**（配置、インスタンス、ENA）。**公開済みの 1,135.18 対 591.64 は高い側と低い側のデプロイを並べていた。1.92 倍は階層差である** |
| **ANA の `iopolicy` が読みに与える差** | **未確定（段階を下げた）** | **F-7 の「`queue-depth` だけが 2 本目の経路を使う」は取り下げた。** [F-8](verification/perf-matrix-results.md#f-8-経路別の内訳と2-つの階層の原因) が経路別のバイト数を数え、**`queue-depth` でも non-optimized 側は `total_ops` が 4 のまま動かない**（ONTAP の `nvmf_tcp_port` とクライアントのソケットの 2 出所で一致）。1 つの実行の中で政策を切り替えても**段差が出ない。** F-7 の逐次読み 1.73 倍は**配置の差**（下の行）で、4 政策を時間をまたいで測った順序に一致する。**4 KiB ランダム読みの 1.53 倍も政策由来ではない** — [F-9](verification/perf-matrix-results.md#4-kib-ランダム読みでも政策が効かないこと) が実行中に 3 政策を切り替えて段差が出ないことを測った（3 政策を含む実行 132,044.8 対 `queue-depth` 単独 131,413.5、差 0.5%）。**何がデプロイ間の差を作ったかは未確認** |
| **ブロックの逐次読みが 2 つの階層に分かれること** | **検証済み** | [F-8](verification/perf-matrix-results.md#2-つの階層の原因としてのディスク上の配置) と [F-9](verification/perf-matrix-results.md#配置が崩れるとディスク側の-1-回が-75-分の-1-になること)。同一デプロイ・同一デバイス・同一経路・同一政策で、**充填をやり直すだけで 1,239.15 → 2,298.54 MB/s（1.85 倍）に戻る。** **崩すのは書き込みである** — 600 GiB を 3 回通読しても幅 0.2%、無操作 30 分でも 0.4% 以内、4 KiB ランダム書きを 300 秒挟むと 2,258.5 → 1,272.8。**読みと経過時間では崩れない。** **機構はキャッシュの滞留ではなくディスク上の配置である** — ディスク側の 1 回が 87.3〜89.6 KiB から 11.7〜11.8 KiB へ 7.5 分の 1 になり、ディスク IOPS が 7.3 倍になって指定値の 89〜95% で飽和する。**`DiskRead ÷ DataRead` が約 100% なので、充填直後もディスクから読んでいる。** **1 つの run の中で往復する** — 無操作 30 分で 87.9 KiB のまま、4 KiB 書きで 11.8 KiB へ落ち、逐次で充填し直すと 88.2 KiB へ戻る。**崩すのは小さいランダム書きだけである** — [F-10](verification/perf-matrix-results.md#f-10-増幅率の対照実験配置を崩す条件スレッド数指定-iops-の反転対照) が 4 KiB ランダム書き 30 秒では崩れず（−0.9%）300 秒で崩れ（−77%）、**逐次書き 300 秒では崩れない**（+0.03%）ことを測った。 直後の 2 回目も 2,296.12 を保つ。**冷えた側の上限は SSD の IOPS**（`DiskIopsUtilization` が最大 95.0〜99.7%）で、スループットキャパシティ（41% 以下）でもネットワーク（11% 以下）でもない。**温かい側の 2,298 MB/s では公開されている利用率のどれも上限に無く、その理由は上限がクライアント側にあること**（下の行）。**4 KiB ランダム読みはこの要因で動かない**（幅 0.2%）。ランダムな 4 KiB はディスク側でも 1 回の読みであり、配置に依存しない。潰した候補は経路・政策・接続順・キュー数・ディストリビューション |
| **4 KiB ランダム読みと指定 SSD IOPS の比例** | **検証済み** | [F-9](verification/perf-matrix-results.md#4-kib-ランダム読みが指定-iops-に比例すること)。同一デプロイで指定値だけを変え、200,000 で 131,413.5 IOPS、**100,000 で 66,016.9 IOPS**（比 1.990、指定値に対して 0.657 と 0.660）。**1 MiB 逐次読みは指定 IOPS に依存しない**（100,000 指定で 2,265.7 MB/s、200,000 指定時の温かい値と同じ）。**反転対照を取得した** — [F-10](verification/perf-matrix-results.md#f-10-増幅率の対照実験配置を崩す条件スレッド数指定-iops-の反転対照) が 100,000 で作成して 200,000 へ上げ、131,529.7 IOPS（指定の 0.658、比 2.02）。**両方向で比例する**ので、F-9 の結果は更新操作の副作用ではない。131,529.7 は F-8 / F-9 と 0.1% 以内で 3 デプロイ再現。**デプロイ間の 131k / 203k / 242k はディスク読み取りの増幅率で決まる** — 保持された CloudWatch から $0 で確定した（[実測](verification/perf-matrix-results.md#デプロイ間の-131k--203k--242k-を決めているのがディスク読み取りの増幅率であること)）。4 KiB 区間だけを取ると、増幅 1.5 の run はディスクが指定値の 98% で飽和してクライアントが 131,617 で止まり、増幅 0.8 の run はディスク 81% でクライアントが 203,961 まで届く。**0.657 / 0.660 はこの増幅率の逆数である。** 判定は `DiskReadBytes ÷ DataReadBytes` で、**この方法はリポジトリが先に書いていたのに F-8 / F-9 で使わず、結果を「未確認」と書いた。** 5 run すべてで比は 104〜181% で、キャッシュから返っている run は無い。**増幅率の候補は否定された** — [F-10](verification/perf-matrix-results.md#f-10-増幅率の対照実験配置を崩す条件スレッド数指定-iops-の反転対照) が新品の充填直後に測って 0.659 で、F-8 / F-9 と同じだった。**配置でも書き込みの履歴でも増幅率は動かない**（4 状態で幅 1.3%）。**F-6 / F-7 の 0.83〜0.97 は依然として未解明**で、残る違いは ONTAP のパッチ版とクライアントだが 1 run 内で振っていない。逐次読みの配置とは**別の変数**である — 逐次で充填し直すと逐次読みの `d_io` は 88 KiB に戻るのに、増幅率は 190〜208% のまま残った（[実測](verification/perf-matrix-results.md#4-kib-ランダム読みの増幅率はこの配置とは別の変数であること)）。**候補は「4 KiB ランダム書きがそのデバイスで一度でも走ったか」で、5 つの観測がその並びに従う。対照実験はしていない** |
| **NFS の 4 KiB ランダム読みは指定 SSD IOPS に比例しないこと** | **検証済み（2026-09-20）** | [実測](verification/perf-matrix-results.md#指定-iops-を-14-にしたときの比の不成立2026-09-20)。世代を第二世代に固定したまま 6,144 MBps / 200,000 IOPS から 1,536 MBps / 50,000 IOPS に落とすと、フロント側は指定の **47.2% から 62.3〜62.6% に上がる**。**「指定の 47.5%」はあの構成に固有で、規模に対する不変量ではない。** 増幅率は両構成で 1.53〜1.61 と同じで、変わったのはディスク側の充足度（**76% → 99.1%**）。**小さい構成ではディスク IOPS が律速で、フロント側の上限は `指定 IOPS ÷ 増幅率` にほぼ一致する**（50,000 ÷ 1.58 = 31,646 に対し実測 31,175〜31,311）が、**大きい構成ではこの式は成り立たない**（200,000 ÷ 1.61 = 124,224 に対し実測 94,322）。上の行のブロック経路の比例と混同しないこと |
| **温かい側の上限の所在** | **検証済み** | [F-9](verification/perf-matrix-results.md#温かい側の上限がクライアント側にあること)。同一 namespace の同一デバイスを 2 台から同時に読み、2,040.69 + 2,163.86 = **4,204.55 MB/s**。1 台単独の 2,265.7 の **1.86 倍**なので、**上限はクライアント側**にある。ストレージ側の公開利用率がどれも上限に無かった F-8 の状態の説明が付く。**1 台の上限は同時実行数ではない** — [F-10](verification/perf-matrix-results.md#f-10-増幅率の対照実験配置を崩す条件スレッド数指定-iops-の反転対照) がスレッドを 512 / 1,024 / 2,048 と振って 0.07% しか動かず、応答時間だけが比例した。**何が決めているかは未測定**（1 台あたり約 16〜17 Gbps で、c5n.9xlarge の 50 Gbps には達していない） |
| **Rocky 9.7 の値が RHEL 9.7 の代わりになること** | **検証済み（読みに限る。2026-09-20 に範囲を狭めた）** | [F-8](verification/perf-matrix-results.md#rhel-本体と-rocky-の一致)。同一 namespace・同一の冷えた状態で、**読みは 0.1% 以内で一致**（1,277.48 対 1,276.60〜1,279.22、131,736.5 対 131,550.6 / 131,749.4 IOPS）。**書き込みは 2 つとも Rocky 側が温かい側の値で同状態ではない** — 4 KiB ランダム書きの 0.3% 差（195,439.8 対 194,960.6）を「一致」として数えていたのは誤りで、**F-8 の表の注記と結論文が食い違っていた。** 4 KiB ランダム書きは**同状態で測り直していないので、成立とも不成立とも言えない**（逐次書きは [F-11](verification/perf-matrix-results.md#f-11-rocky-と-rhel-の逐次書き同一状態同一指定-iops) で不成立）。カーネルは z-stream が違い（611.55.1 対 611.5.1）、`nvme-cli` は同一（2.16-1.el9） |
| **逐次書きでも代わりになること** | **反証（2026-09-17）** | [F-11](verification/perf-matrix-results.md#f-11-rocky-と-rhel-の逐次書き同一状態同一指定-iops)。同一状態・各 6 回で **RHEL の中央値が Rocky の +7.0%**、そして **RHEL の最小値 1,105.75 が Rocky の最大値 1,092.50 を上回る**（範囲が重ならない）。**幅は Rocky 29.6% 対 RHEL 2.1% で、中央値の差より非対称のほうが大きい。** 別環境（1,536 MBps / 50,000 IOPS）なので絶対値は F-8 と並べられない。**原因は書けない** — 記録されている差は z-stream だけで、単独で振っていない。**この節の数値は ONTAP の版を伴っていない** |
| **ANA 有効時の書き込み** | **検証済み（足し合わさらない）** | 同記録。**4 構成すべてで 1,320〜1,340 MB/s（幅 1.5%）**、4 KiB ランダム書きは 192,986〜194,104 IOPS（幅 0.6%）。**ANA は書き込みに何も足さない。** 理由は確認していない |
| **ANA の経路が逐次読みに与える差** | **検証済み。ただしデプロイに依存する（0.7%〜1.33 倍）** | [F-5](verification/perf-matrix-results.md#ana-経路の寄与とデバイス番号が経路を表さないこと)。同一デプロイ・同一 `connect-all` で、namespace を持つノードのポータル経由 2,366.59 対もう一方 1,774.77 = **1.33 倍**。**4 KiB ランダム読みは 0.07% 差**で、差は逐次読みに限られる。**デバイス番号は経路を表さない** — `/dev/nvme2n1` が non-optimized、`/dev/nvme3n1` が optimized で、`connect-all` の探索順で決まる。**公開の 1.84 倍のうち 1.33 倍は経路で説明でき、残りは未説明。** キュー 1 では 4 KiB ランダムの向きが逆に出た（non-optimized が 1.59 倍速い、原因未確認） |
| 同一データを共有するかどうかで読み取り合計が 5.5 倍変わること | 検証済み（**サーバー側カウンタで裏取り**） | 同記録。8 台 × `nconnect=16` = 128 接続で、同一ファイル共有 11,916.29 MB/s、重ならない領域 2,173.37 MB/s。**ONTAP の物理ポート累積カウンタの差分がクライアント合計を 1.3% 以内で追随。** 公式に「SSD IOPS が使われるのはメモリ / NVMe キャッシュに無いデータへのアクセス時だけ」と記載。**キャッシュ供給側は公表ネットワーク 12,500 MBps の 102%、ディスク供給側は min(6,144, 768×4 TiB)=3,072 MBps の 78%** |
| SVM の NFS / SMB データ LIF 1 本が約 4,400 MB/s の上限であること | **誤り（否定済み）** | 同記録。同じ 1 本の LIF・同じ物理ポート `e0e` が **12,173 MiB/s = 102 Gbps** を通した。もう一方のノードのポートは 0。**単一クライアントの 3,551 MB/s はクライアント側の限界であって、LIF もファイルシステムも余っていた。1 台の測定を「ストレージの上限」と書くとこの向きに間違える** |
| 読み取りがキャッシュの温まり方だけで 45% 変わること | 検証済み | 同記録。同一設定・同一パラメータファイル・同一の測定ツールで 3,551.18 と 5,148.56。**両行とも多重度の検算（IOPS × 応答時間 = 512）を通る。** 差は直前に何を読んだかだけ。**この測定はキャッシュ状態をそろえていないので、複数接続の行は上下 45% の幅で読む** |
| 第二世代 6,144 MBps 構成の書き込みが公表値を超えて持続すること | 検証済み（**15 分・1.77 TiB**） | 同記録。`avg_7-96` で **2,063.00 MB/s**、10 秒区間は 1,749〜2,128 で下降傾向なし。**効率化は `disabled`、圧縮 / 重複排除 / コンパクション `none`、`space_savings.total = 0`。** 実測 2,164 MBps は公表の「1/3 ルール」2,048 MBps と +5.6%、例外表の 1,024 MBps と +111%。**どちらが正しいかは判定しない** |
| SMB Multichannel が単一 NIC で複数チャネルを張ること | 検証済み | 同記録。RSS 対応 NIC 1 枚で `CurrentChannels: 4`、SVM 宛て確立済み TCP も 4 本。1 MiB 逐次読みが 574.24 → 2,227.61 MB/s（3.88 倍、1 接続あたりは 574 → 557 でほぼ線形）。**`max_connections_per_session` を 32 にしても `MaxChannels` は 4。上限が 4 である理由は未確認** |
| SMB Multichannel が既定で無効であること、および有効化が既存の接続に届かないこと | 検証済み | [Multichannel の有効化](reference/limits/smb-multichannel-enablement.md)。2026-09-06。新規 SVM が `is_multichannel_enabled: false` で、`dialect=3.1.1` と 1 チャネルが同時に成立した。有効化しても確立済みセッションは同じローカルポートのまま 1 本で、`LanmanWorkstation` の再起動で 4 本になった。**NetApp KB が既定無効と「新規接続にのみ効く（Tree Connect）」を明記** |
| SMB の台数を増やしたときに総量が止まること | **読むデータ次第（実測）** | [プロトコル別測定](verification/perf-matrix-results.md)。2026-09-06。**全台が同じファイルを読むと 8 台で 10,721.19 MB/s、ポート実測 11,194.7 MiB/s = 94 Gbps でまだ伸びる。重ならない領域を読ませると 4 台 4,262.85 に対し 8 台 4,225.31 で止まる。** 同一ファイル側の伸びは ONTAP のメモリが重なりを供給した結果で、**片方だけを引用すると別の製品の説明になる**。NFS 側でも同じ形 |
| SMB の書き込みが 15 分持続すること | **検証済み（減衰なし）** | 同記録。900 秒の定常窓で 1,488.03 MB/s（c5n.9xlarge）、前 1/3 と後 1/3 が 0.07% 差。**クライアントを vCPU 8 の型に変えても 1,478.95 で 0.6% しか動かず、クライアント側では決まっていない。** 300 秒の 1,698.42 より 12.4% 低いが、900 秒の窓の中では減衰していない。**差の原因は未確認。公表値のどちらとも一致せず、判定していない** |
| NFS のバージョンがスループットを変えるか | 検証済み（変えないことを確認） | 同記録。`vers=` 以外を変えず 4 版。v3 5,342.23 / v4.0 4,803.59 / v4.1 5,148.56 / v4.2 5,116.81 MB/s で **幅は 11%**、上のキャッシュ由来 45% より小さい。**差が出たのはばらつきで、v4.1 / v4.2 の標準偏差は v3 / v4.0 の 1/16**（21.5・25.7 対 348.9・358.7）、最大応答も 3〜6 分の 1 |
| Amazon EFS が対応する NFS のバージョン（NFSv4.0 と NFSv4.1 のみ。**NFSv2 と NFSv3 は非対応**、NFSv4.2 は対応プロトコルとして挙げられていない） | **documented** | [プロトコル別の可否](verification/protocol-matrix-efs-vs-ontap.md)。[Amazon EFS quotas](https://docs.aws.amazon.com/efs/latest/ug/limits.html) と [Using NFS to mount EFS file systems](https://docs.aws.amazon.com/efs/latest/ug/mounting-fs-old.html)。**NFSv4.2 の根拠は「列挙に無いこと」で、非対応と明記されているわけではない。** NFSv3 が要件なら、性能を見る前に EFS が候補から外れる |
| **Windows を実行する EC2 インスタンスからの EFS のマウントは非対応** | **documented** | 同記録・同出典。**「EFS は SMB 非対応」の唯一の根拠でもあるので、SMB 非対応を独立した主張として書かない。** SMB の比較対象が EFS 側に存在しないことがここで決まる |
| **EFS は `nconnect` に非対応**。ただし現れ方が拒否ではないこと | **documented（非対応）+ 検証済み（現れ方）** | 同記録。非対応の記載は同出典。**実測ではマウントが成功し、実効オプションに `nconnect=16` が現れ、そのうえで I/O が停滞する**（VDBENCH は 512 スレッド中 495 未完了で `Run aborted`、`dd` も 90 秒でタイムアウト）。**設定した本人には成功したように見える** |
| `nconnect` の可否が実効オプションでは判定できないこと | 検証済み | 同記録。**実効オプションに `nconnect=16` が現れるのは EFS でも FSx for ONTAP でも起きる。** 分かれるのはその先で、判定は `ss` で開いた TCP を数えて行った（FSx for ONTAP 側は v3 / v4.0 / v4.1 / v4.2 のいずれでも 16 本）。**要求値でも実効値でもなく接続数で見る** |
| FSx for ONTAP のマウント可否（NFSv3 / v4.0 / v4.1 / v4.2、SMB 2.0 / 3.0 / 3.1.1） | **版ごとに段階が違う**（NFSv3・v4.1・v4.2 は実測、v4.0 と SMB はドキュメント記載 + 部分実測） | 同記録。実測は ONTAP 9.18.1P5、SINGLE_AZ_2、Amazon Linux 2023（カーネル 6.18.44）。SMB は AD 参加済み SVM の作成と SMB エンドポイントの発行まで確認、v4.0 は SVM 側の `v4.0: enabled` を確認。**`vserver nfs` に `v4.2` フィールドは存在せず、有効化の切り替え手段は確認できていない**（`nfsvers=4.2` のマウントは `vers=4.2` で成立した） |
| NFSv4.0 で `nconnect` が機能するか | 検証済み（機能した。ただし対応表には無い） | 同記録。AWS の記載は「NFSv3 と NFSv4.1+」。実測では**マウント成功・実効オプションに `nconnect=16`・`ss` で実際に 16 本・4,803.59 MB/s（単一接続の 8.1 倍）**。EFS のような停滞もない。**「動いた」は「サポートされている」ではないので、これを根拠に本番構成にしない** |
| EFS マウントヘルパーが速いのはファイルサイズのせいか、モードのせいか | 検証済み（**モード。サイズは無関係**） | 同記録。違いを 1 つに減らすため Elastic を 32 GiB で測り直した。**Elastic は 300 GiB で 3.00 倍、32 GiB で 2.97 倍（1,484.07 MB/s）で 0.8% 差。Provisioned 32 GiB は 1.00 倍。** 素マウントは 3 条件すべてで 499.79 MB/s。**「ヘルパーは 3 倍」は Elastic に限って成立する。Provisioned で効かない理由は未確認**（そのときプロキシのフロー数を数えていなかった） |
| 自動バックアップのスナップショットが上書きの解放を止めること | **documented（当初「発見」と書いたのは誤り）** | [プロトコル別測定](verification/perf-matrix-results.md)と[性能検証の考慮点](reference/performance-testing-guide.md)。[Protecting your data with volume backups](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-backups.html) に、バックアップ用スナップショットは**ボリューム内に置かれて容量を消費し、次のバックアップまで残る**と記載。[スナップショットが空き容量を消費する理由](https://repost.aws/knowledge-center/fsx-ontap-correct-snapshot-spill) に、**削除したデータもスナップショットが参照する限り解放されない**と記載。実測（書き込み 2,200 → 267 MB/s、ボリューム 100%、`rm` で空きが戻らない）はこの仕様と整合する。**回避手段も documented**（[volume autosize と snapshot autodelete](https://kb.netapp.com/on-prem/ontap/Ontap_OS/OS-KBs/What_is_volume_autosize_in_Data_ONTAP)）で、この環境は `autosize_mode: off`・autodelete 未設定だった。**設定漏れであって未知の挙動ではない** |
| ボリューム削除時の最終バックアップの既定値 | **未確認（ただし記載漏れであることが同一ページ内で示せる。2026-09-20 に再確認）** | 同記録。**観測は「撤去後に 4 件残り、種別は `USER_INITIATED`、手動では 1 件も取っていない」だけである。** [DeleteVolumeOntapConfiguration](https://docs.aws.amazon.com/fsx/latest/APIReference/API_DeleteVolumeOntapConfiguration.html) は `SkipFinalBackup` を任意としながら**既定値を書いていない。一方で同じ構造体の `BypassSnaplockEnterpriseRetention` は「The default value is `false`」と明記している。** つまり**同一ページの中で記載が非対称**であり、これは暗黙の既定値ではなく記載漏れと読める（ファイルシステム側の `SkipFinalBackup` は既定 `true` と別ページに記載）。**既定値についての主張はしない。** テンプレートで明示した。**ベンダーへの記載改善要望の候補** |
| FSx for ONTAP S3 Access Point の断続的な `AccessDenied` | **未確認（切り分けなし）** | 同記録。490 オブジェクト成功後に発生。公式に原因候補が複数ある（[name service からユーザーが解決できない](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/troubleshooting-access-points-for-fsxn.html)、[IAM とファイルシステム権限の二層認可](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/s3-ap-manage-access-fsxn.html)、[centralized VPC endpoint 構成](https://www.repost.aws/articles/ARIOhwOHPMSOupacb7AbcdAQ/managing-fsxn-s3-access-points-in-centralized-vpc-endpoint-architectures)）。**どれが当たっているかは検証していない。「断続的に失敗する製品」と読まない** |
| EFS の 499.79 / 1,484〜1,496 MB/s がクライアント単位のクォータであること | **検証済み（当初 EC2 の 1 フロー上限と説明したのは誤り）** | [プロトコル別測定](verification/perf-matrix-results.md)。[Amazon EFS quotas](https://docs.aws.amazon.com/efs/latest/ug/limits.html) の Quotas for NFS clients に、**1 クライアントあたり 500 MiBps、Elastic かつ amazon-efs-utils 2.0 以降なら 1,500 MiBps** と記載。**実測 5 件すべてが一致する**（Elastic 素 499.79 / Provisioned 素 499.79 / Elastic ヘルパー 1,495.82 と 1,484.07 / Provisioned ヘルパー 498.61）。**Provisioned でヘルパーが効かない理由も同じ条件文にある**（1,500 は Elastic 限定）。読み取りに 1/3 のメータリング率を適用するという注記との関係は、**2026-09-20 に整理した。別の軸である** — [How Amazon EFS reports file system and object sizes](https://docs.aws.amazon.com/efs/latest/ug/metered-sizes.html) の 1/3 は**課金のためのメータリング**で（読み書き各 30 MiBps なら読みは 10 MiBps 相当に数えられ、合算 40 MiBps が `MeteredIOBytes` に出る）、**スループットの上限ではない。** 実測 499.79 は公表のクライアント単位クォータ 500 MiBps にそのまま一致しており、**1/3 でも 3 倍でもない。この上限にメータリング率は掛かっていない** |
| EFS Provisioned にプロビジョンできる値の上限 | 検証済み（**引き上げ可**） | 同記録。要求 3,072 MiB/s は `exceeds the maximum limit 1024.000000 MiB/s` で失敗。公表表では東京を含む「All other AWS Regions」が読み 3 GiBps / 書き 1 GiBps で、**エラーの 1,024 MiB/s は書き側の 1 GiBps に一致**。**AWS Support への申請で引き上げ可能**な種類のクォータ（Service Quotas コンソールで自己解決できるのはファイルシステム数と読み IOPS のみ）。当初「Service Quotas の値」と書いたのは不正確 |
| 4 列比較表の複数接続列のキャッシュ温度 | **揃っていない（記録済み）** | 同記録。SMB 4 チャネルは同一ボリュームで単一チャネルの直後（温）、NFS 16 接続は数時間前に別ボリュームを測った後（冷）。**同一設定で温度だけが 45% 動かすことは実測済み**なので、この 2 列から優劣を取らない。単一接続の 2 列は 1 フロー上限に張り付いており影響を受けない |
| ONTAP のインメモリ読みキャッシュを落とす手段 | **未確認（見つけられていない）。ただし確かめ方は判明し、費用は $0（2026-09-20）** | 同記録。FSx for ONTAP が文書化するキャッシュ操作は NVMe 層の `system node external-cache modify` のみ。ONTAP のコマンドリファレンスで見つかる `flush` は export-policy のアクセスキャッシュ用で無関係。**ここで 1 つ前提が誤っていた** — 「diag 特権に届かないから探せない」と考えていたが、**AWS 自身が[パケットトレースの手順で `set diag` を文書化している](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/network-issues.html)**。届く。**残る制約は `fsxadmin` ロールが実行できるコマンドが部分集合であること**で、[AWS はその一覧を `security login role show -role fsxadmin -access !none` で読めると書いている](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/managing-resources-ontap-apps.html)（378 エントリ）。**したがってこれは「ファイルシステムがあるセッションで 1 コマンド実行すれば済む」項目で、そのために環境を作る理由は無い。** 次に環境ができたときに一覧を取る |
| ヘルパーがクォータの上位枠に入る機構 | 検証済み（**当初「1 フローの上限を超える機構」と題したのは誤り**） | 同記録。読み取り中に数えると、**素マウントはマウントターゲット宛て TCP が 1 本、ヘルパー使用時は 5 本**で、すべて単一の `efs-proxy` プロセスが所有していた。**カーネルの NFS が話す相手は `127.0.0.1` なので `nconnect` は構造上届かず、代わりにプロキシが複数フローを張っている。** **ただしフロー数は上限そのものではない。** 倍率 2.97 は **1,500 ÷ 500 = 3.0** に一致し、フロー数 5 には比例しない。**ヘルパーが上げているのは適用されるクォータの枠であって、フローの本数が帯域を決めているのではない** |
| EFS Provisioned の上限 | 検証済み（アカウント既定として） | 同記録。3,072 MiB/s を要求するとスタック作成が `exceeds the maximum limit 1024.000000 MiB/s` で失敗。**Service Quotas の値なので引き上げ済みのアカウントでは異なる** |
| その 41% が ONTAP の内側にあるのか AWS 側の S3 変換層にあるのか | ~~未確認（観測不能）~~ → **観測できた（項目 H で完了。この行の更新が漏れていた）** | **ONTAP REST では届かないが CloudWatch の `CPUUtilization` で分かる。** S3 Access Point 経由 417 MB/s のとき CPU 21〜24%、NFS 800 MB/s のときも 18〜23% で、**同じ CPU で 2 倍出ているので代価は ONTAP の外側**（下の「残っている測定」の H）。ONTAP 側で届かなかったことの記録は残す: `/api/cluster/nodes?fields=statistics` は 0 件、`/api/private/cli/system/node/utilization` と `statistics/show-periodic` は `API not found`。**「観測不能」と書いたのは ONTAP API だけを見ていたためで、観測の境界はもっと外にあった** |
| FlexCache 経由の読み取りスループット（FSx for ONTAP → FSx for ONTAP） | 検証済み | 同記録。2026-09-01、両ファイルシステム 128 MBps、同一 AZ・同一 VPC、cluster peering と SVM peering 実施。**初回（充填しながら）558.7、常駐 616.0、origin 直読み（warm 対照）1158.9 MB/s。** 初回と常駐の差は 10%。**WAN ホップのない測定なので上限側の目安**。**2026-09-02 に両側を非圧縮で測り直すと逆になった。常駐 882.7〜907.1 対 origin 直読み 383.3 で FlexCache が 2.31 倍速く、初回充填の代価は 10% ではなく 2.88 倍。** 理由は cache が別のファイルシステムで自分の構成と自分のメモリを持つこと。**この行のゼロ埋め由来の数値と「origin の 53%」は撤回する**（[詳細](verification/throughput-iops-concurrency.md#c--origin-より速い-flexcache-と前回の53の逆転)） |
| S3 Access Point で origin に書いたオブジェクトが FlexCache 側のマウントに出ること | 検証済み（FSx for ONTAP どうし） | 同記録。5 秒後に両マウントで確認。反映の速さそのものはこの測定の対象外 |
| リージョンを跨いだ FlexCache（読み手が遠い場合） | 検証済み | [実測記録](verification/throughput-iops-concurrency.md#リージョンを跨いだ-flexcache読み手が遠い場合)。2026-09-01。origin は ap-northeast-1、cache は **ap-northeast-3**、リージョン間 VPC ピアリング、測定した往復は **connect 9.7 ms**（同一リージョン内は 0.2 ms）。大阪から読んで **1 ストリームでは 602.0 対 101.5 MB/s（5.9 倍）、8 ストリームでは 612.5 対 450.3（1.36 倍）。** 対照は東京の origin をピアリング越しに直接読む形。**並列度が遅延を隠すので、FlexCache が効くのは並列度が低いとき。** オンプレミスではなく、9.7 ms は都市間接続の代役 |
| クライアント台数 1〜4 での集約挙動 | 検証済み | 同記録。同一種別（c5n.2xlarge）で 1/2/3/4 台。**FSx for ONTAP 側の書き込みは 129.4 → 130.9 → 131.5 → 131.0 MB/s（4 台/1 台で 1.01 倍、完全に平ら）**、1 台あたりは台数で割った値。**Amazon S3 側は 583.4 → 1208.0 → 1799.0 → 2464.5（4.22 倍、ほぼ線形）**、1 台あたり不変。読み取りの FSx for ONTAP 側は 1 台（480.9）では上限に届かず、2 台で 600.7 に達してそこから平ら（上限は約 600 MB/s、8 vCPU 1 台では TLS 処理が先に頭打ち） |
| 10 分間の持続（バースト機構の枯渇） | 検証済み（枯渇しないことを確認） | 同記録。書き込み 8 MiB 並列 16 を 10 分、30 秒ごとに区切って報告。**20 区間すべてが 127.8〜130.6 MB/s**、全体 129.6。読み取りも別の 10 分で 481.5〜494.6。**この構成の書き込みにバースト機構は関与せず、購入した指定値が最初から最後まで上限** |
| S3 Access Point と FlexCache の origin 側読み取りが同じ容量を共有すること | 検証済み（対照付き） | 同記録。10 分の書き込み測定を 2 回行い、片方だけ途中で別リージョンの FlexCache 充填とぶつかった。**510 秒以降で 130 → 66 MB/s に半減**し、清浄な側は同区間で 129〜130 を維持。2 回の差は同時実行された FlexCache 充填だけ |
| 複数クライアントでの集約挙動 | 検証済み | 同記録。8 MiB、並列度 16。**FSx for ONTAP 側は共有された上限**（1 台 585.3 → 2 台合計 592.5、1 台あたり半減）。**Amazon S3 側は 1 台あたりの上限**（649.3 → 合計 1308.9、2.02 倍、1 台あたり不変）。**単一ホストで見えた 649 MB/s は S3 の上限ではなくクライアント側の上限** |
| `aws-origin` テンプレートが生成した fsxadmin パスワードが実効パスワードになること | **検証済み（ならないことを確認、修正済み）** | 2026-09-01。`ExcludeCharacters` が一部の記号しか除外しておらず、記号を含むパスワード（`!` `#` `<` `>` `]` `^` `}` と縦棒）が生成された結果、**シークレットの値と実際のパスワードが一致しなかった。** スタックは `CREATE_COMPLETE`、ファイルシステムは `AVAILABLE` で、ONTAP REST が HTTP 401 と `User is not authorized.` を返すだけ（認証の不一致なのに権限の問題に見えるメッセージ）。FlexCache と peering は ONTAP 専用 API なので、**この状態では配布層を作れない。** `ExcludePunctuation: true` + `RequireEachIncludedType: true` に変更し、テストで固定。原因文字は未特定 |
| ランダム IO とブロックサイズの掃引 | 未計測（このリポジトリでは測らない方針） | 公開実測がある（[e-dash による fio 実測](https://zenn.dev/edash_tech_blog/articles/4ece2a554ecb27)、2026-04、東京）。再測定のコストに見合う独自性がないため参照する |
| 各プラットフォームでの性能特性 | 未計測 | 計測する場合は環境・オブジェクトサイズ・並列度・スループット設定を併記する |
| コスト | 未計測 | サンプル実行の結果と本番見積りを区別して記載する |

## 性能値・コスト値の扱い

実測していない数値は書かない。実測した数値は、次をそろえて書く。

- 計測日
- リージョン
- ONTAP のバージョン
- ファイルシステムの世代・構成・スループット設定
- オブジェクトサイズと並列度
- **ペイロードの種別**（非圧縮か、圧縮可能か）と、ボリュームのインライン効率化の設定
- **SSD IOPS の設定**（`AUTOMATIC` か `USER_PROVISIONED` か、その値）
- **クライアント側のマウント設定**（NFS なら `nconnect` の有無）
- 何を測ったか（クライアント側か、サービスのメトリクスか、ONTAP のカウンタか）

これらを欠いた数値は再現できないので、比較にも見積りにも使えない。
姉妹リポジトリに数値がある場合も、環境が併記されていないものは引き写さない。

> **数値に関する補足**: 姉妹リポジトリの一部のドキュメントには、S3 Access Point への書き込みが
> Cache 側の NFS から読めるまでの所要時間として測定値が記載されている。このリポジトリでは
> 上表のとおり未検証として扱う。測定条件（クラスタ構成、キャッシュの設定、オブジェクトサイズ）が
> この構成の主経路と一致するかを確かめていないためで、数値の正しさを否定するものではない。

### ペイロードの記載が必須である理由

上の一覧に **ペイロードの種別**を足した。これは後から必須にした項目で、理由が実例にある。

**圧縮可能なペイロードで測った数値は、ストレージ側の上限と比較できない。** ボリュームの
インライン圧縮・重複排除・コンパクションが有効なとき、`/dev/zero` や 1 バイトの繰り返しは
ディスクに到達せず、読み出しも再構成で済みます。実測では **280 GiB の読み取りが、指定値の
ディスクスループットの 1.5 倍・既定水準の 4 倍で返りました。**

そのため、この一覧の数値は次のどちらかである。

| 種別 | 何と比較してよいか |
|---|---|
| 非圧縮（`--body random`、AES-CTR ブロック） | ストレージ側の上限と比較してよい |
| 圧縮可能（`--body fill`、`/dev/zero`） | **同じ潰れ方をした数値どうしの相対比だけ。** 上限に対する割合として読んではいけない |

**現状、2048 MBps 構成の一部だけが非圧縮で測り直されています。** 128 MBps 構成と FlexCache 側は
圧縮可能ペイロードのままです。該当行にその限定を書いてあります。

## 残っている測定（優先順）

**この一覧は 2026-09-02 に A〜I を実施して洗い替えました。** 結果は
[実測記録](verification/throughput-iops-concurrency.md#残していた-9-件を測ったこの記録の数値を-5-つ訂正します)。
**9 件のうち 5 件が、この一覧より上に書いてあった数値を訂正しました。**

| # | 項目 | 結果 |
|---|---|---|
| A | ペイロードだけを 1 変数にした対照 | **完了。** 書き込みでは **S3 で 0.5%、NFS で 4.7%** しか変わらない。**「17% 以上」は誤りだったので撤回。** 読み取りでは 4 倍変わるという非対称は、書き込みはクライアントが実際にバイトを送るのに対し読み取りは再構成できることで説明がつく |
| B | 128 MBps 構成を非圧縮で再測 | **完了。** warm 297.8 対 cold 297.2、**比 1.00。** 「warm 1164.1 対 cold 751.0、比 1.55」は撤回 |
| C | FlexCache 側を非圧縮で再測 | **完了。** 常駐 882.7〜907.1 対 origin 直読み 383.3 で **FlexCache が 2.31 倍速い。** 「origin の 53%」は逆だった。**2026-09-18 に origin だけ 2048 MBps へ上げると再び向きが変わり、origin が 8.1 倍速い。** この比は両側の指定値の組み合わせで決まる |
| D | 小さいオブジェクトの IOPS を 40,000 IOPS で再測 | **完了。** 指定値を 16 倍・IOPS を 13 倍にして **6 点すべて増えず、書き込みは 25% 低下。** 判定を追認 |
| E | インライン圧縮を戻す手順 | **完了。戻せる。** documented endpoint に `{"efficiency":{"compression":"inline"}}` → `{"efficiency":{"dedupe":"both"}}`。**条件は `efficiency.op_state` が `idle` であること。** private CLI では表現できない |
| F | S3 Files 側が単一フローの上限に当たっているか | **完了。当たっていない。** 読み取りは 8 ストリームで **451.3 MB/s** に達し 16 でも伸びない。450 MB/s は 3.6 Gbps で単一フロー上限の下。止めているのはローカルの `efs-proxy`（16 ストリーム時 CPU 67.3%）。マウントの相手が **127.0.0.1** なので `nconnect` は構造上届かず、指定すると**マウントがハングする** |
| G | 台数を増やす試験を 4 台より先へ | **完了。8 台まで比例が崩れない。** 書き込み 8.23 倍、読み取り 8.04 倍、1 台あたり不変、8 台合計 4783.2 MB/s = 38.3 Gbps。**プレフィックスはホストごとに分けたので、プレフィックスあたりの上限は未試験** |
| H | 41% のうち ONTAP より内側 | **完了。観測可能だった。** ONTAP REST では届かないが **CloudWatch の `CPUUtilization`** で分かる。S3 Access Point 経由 417 MB/s のとき CPU 21〜24%、NFS 800 MB/s のときも 18〜23%。**同じ CPU で 2 倍出ているので、代価は ONTAP の外側** |
| I | 時間帯差と日次の再現性 | **完了。ただし結果は警告寄り。** 同一環境・同一条件は **0.2% 以内**で再現（4 組の複製）。単一フローの天井も別日・別ファイルシステムで再現。一方 **280 GiB の読み取りは 2042.1 → 2667.2（+30.6%）で再現せず、「指定値の 99.7%」という一致は偶然だった** |

**新しく開いた項目**

| 項目 | なぜ要るか | 規模 |
|---|---|---|
| ~~キャッシュの 2 倍以上を一度に読む~~ | **測った（2026-09-17）。** ボリューム 800 GiB・測定ファイル 512 GiB（キャッシュ 238 GiB の 2.15 倍）で、`AUTOMATIC` 3,072 が 256.47 MB/s、40,000 が 1,246.67 MB/s（**4.86 倍**）。**7.14 倍は再現しない。** 低い側は `DiskIopsUtilization` 112% で飽和し、読んだバイトの 82〜103% がディスク経路。**高い側は未特定**（ディスク TP 67% / IOPS 43% / ネットワーク 43% で、スレッドを 8 → 64 にすると 1,071 → 958 と下がる）。[再測定](verification/throughput-iops-concurrency.md#キャッシュを超える作業セットでの再測定2026-09-17) | 済 |
| ~~高い側の約 1,250 MB/s を止めているものの特定~~ | **特定した（2026-09-19/20）。資源ではなく、クライアント側の設定 2 つだった。** 転送サイズ（`rsize` 64 KiB → 1 MiB で 1,195.27 → **1,446.66**、+21%）と多重度（8 → 16 スレッドで **1,646.17**、そこから 64 まで平ら）。**16 スレッド以降は `FileServerDiskThroughputUtilization` が 102.6% に張り付き**（8 スレッドでは 77.2%）、**応答だけが倍々に伸びる**（8.208 → 16.420 → 32.838 ms）。**IOPS 50.9% とネットワーク 66.3% はどの点でも飽和しない。** つまり**飽和はファイルシステム側**で、1 台でも 2 台と同じ 102.6% に達する。**「天井はクライアント側」（2026-09-19 の 2 台の測定）は、そこで使った設定に限った話であって、クライアント 1 台あたりの資源上限ではなかった。** 飽和したクライアント側の装置は**存在しないので名指しできない**。[実測](verification/throughput-iops-concurrency.md#スレッド数を振った結果--1195-を決めていたのは設定-2-つ2026-09-1920) | 済 |
| ~~6,144 MBps / 200,000 IOPS で 4 KiB フロントを止めているもの~~ | **特定した（2026-09-20）。クライアント側だった。** 同一ファイルシステムで分け方だけを 5 通り変えると、**ボリュームを増やしても +1.0%、SVM を増やすと +26.3%、クライアントを増やすと +52.7%**。**2 クライアントでディスク側が指定 200,000 の 96.6% に達する** — 1 クライアントが 50,000 IOPS で既に作った状態（99.1%）と同じ。**つまりサーバーは 200,000 でも律速ではなく、1 クライアントが律速だった。** 効くレバーはスレッド数（512 → 1,024 で +8.9%）ではなく**クライアントが話す相手の IP の数と台数**。増幅率は 5 通りすべて 1.54〜1.67 で動かない。**F-10 の 94,949.6 の再現ではない**（基準 81,313.9、14% 低い。F-10 の作業セットが未記録で同条件にできない）。[実測](verification/throughput-iops-concurrency.md#4-kib-ランダム読みの天井の所在2026-09-20) | 済 |
| ~~約 1,650（1 台）と約 1,901（2 台）の 15% 差~~ | **閉じた（2026-09-20、追加リソースなし）。前提が誤っていた。** **この構成は `Balance` を含むメトリクスを 1 つも公開しない**（両ファイルシステムで 0 件 / 77 件）ので、**揃えるべきバースト残量が存在しない。** そして `DiskReadBytes ÷ (使用率 ÷ 100)` は全分で **2,048 MB/s = 指定値**に収束する — 第一世代の使用率は**指定値に対する比**で、100% 超は「指定値より多く出た」であってバースト枠の消費ではない。**両セッションともサーバー側 `DataReadBytes` は約 2,040 MB/s で同じ天井に達していた**（増幅も 102〜106% でほぼ同一）。**クライアント報告の 15% 差はファイルシステムが出した量の差ではない。** [詳細](verification/throughput-iops-concurrency.md#保持された-cloudwatch-で閉じた-2-点2026-09-20) | 済（$0） |
| ~~サーバー側カウンタとクライアント側測定器の食い違い~~ | **閉じた（2026-09-20）。製品の食い違いではなく、測定方法の所見だった。** 窓の開始を分境界に合わせ、窓に完全に含まれる分だけを比べると、**両系統は 0.2% 以内で一致する**（300 秒窓 vdbench 271.04 対 CloudWatch 271.57 = +0.20%、900 秒窓 326.70 対 326.07 = −0.19%）。**以前の食い違いは、部分的にしか負荷が乗っていない分を 60 秒で平均した値をサーバー側として採ったために生じていた** — 同じ測定の除外した分に現れている（定常 271 に対し開始分 216.85、終了分 58.47）。**FSx for ONTAP について言い直すことは何もない。** [実測](verification/throughput-iops-concurrency.md#窓を分境界に合わせた-2-系統の比較2026-09-20) | 済 |
| ~~SMB の窓長 300 秒と 900 秒の差（1,698.42 対 1,488.03）~~ | **閉じた（2026-09-20）。再現しない。** 6,144 MBps で測り直すと**長いほうが 4.0% 高い**（short 1,375.4 対 long 1,430.3 MB/s）。元は長いほうが 12.4% 低く、**向きが逆**。チャネル数は 14 点すべて 4（1,536 MBps での 31 点に続く 2 度目）、測定時間だけを振っても書き込みは 1.9% しか動かない。**3 方向から否定されたので、元の対は窓長の性質ではなく一度きりの値と見る。** **限界**: 長い窓は vdbench の format が `data_errors=50` に当たり約 480 秒で中断（300 対 480 の比較）。絶対値も形が違うため比較不可（40 GiB × 16 本 対 1 ファイル上書き）。[実測](verification/throughput-iops-concurrency.md#smb-の窓長-124-の再現不成立2026-09-20) | 済 |
| ~~測定時間だけを振る~~ | **測った（2026-09-20）。測定時間は原因ではない。** 第二世代 1,536 MBps・50,000 IOPS で各時間を 2 回ずつ交互に測ると、**書き込みは 30 / 60 / 90 秒で 1,270.2 / 1,273.3 / 1,294.4 MB/s = 1.9% 差**にしかならず、**同じ時間の 2 回の差のほうが大きい**（30 秒で 4.4%）。**16% は残りの違い（指定 IOPS 3,072 対 40,000、ペイロードの圧縮可能性、個体差）が運んでいる。** 読み取りでは 30 / 90 / 300 秒が 1.4% 以内で揃い **60 秒だけ 8.6% 高い**（2 回とも再現、単調でない）。**限界**: 元の対は第一世代 2048 MBps の書き込みなので大きさは移らない。[実測](verification/throughput-iops-concurrency.md#測定時間だけを振った結果--16-の不在2026-09-20) | 済 |
| ~~2048 MBps 構成で FlexCache を非圧縮で~~ | **測った（2026-09-18）。逆転した。** origin 2048 / cache 128 で、常駐 210.59 対 origin 直読み 1,706.67 MB/s（**origin が 8.1 倍速い**）。初回と常駐の差も 2.88 倍から **+1.5%** に縮む。どちらも cache 自身の天井で止まるため。**常駐はバースト中の値**（cache 側のディスク 190〜214% / ネットワーク 325〜365%）、**origin 直読みは warm 対照**（origin 側 `DiskReadBytes` 0）。両クラスタ ONTAP 9.18.1P6。[詳細](verification/throughput-iops-concurrency.md#origin-を-2048-mbps-に上げたときの向きの逆転2026-09-18) | 済 |
| 128 MBps 構成のバースト残量 | **測定済み（2026-09-17、追加リソースなし）。バースト許容量が律速という読み方は否定された** — 保持されていた CloudWatch を 5 分粒度で読み、**残枠は 99 → 95% で止まり負荷停止後に 99% へ戻った**（枯渇していない）。同じ窓で `DiskReadBytes ÷ DataReadBytes` が 87〜97% なので読み取りはディスクから来ている。**ディスクバースト 600 MBps に対し実測 254 MB/s（42%）、ネットワークバースト 1,250 MBps に対し約 285 MB/s（23%）で、どちらの上限にも届いていない。** 約 300 MB/s の頭打ちの所在は**未解明**（単一フローの約 590 MB/s でもない）。`list-metrics` は直近 14 日しか列挙しないが 5 分粒度は 63 日保持で、`get-metric-statistics` に直接指定すれば返る | 完了 |

**J. 不可逆操作の系統は、意図的に測っていません。** SnapLock、スナップショットロック、
S3 Object Lock。**保持期間を名指しした指示がない限り有効化しません。** 姉妹リポジトリで
128 MiB の SnapLock 監査ログボリュームがファイルシステム全体を 6 か月削除不能にし、しかも
検証としての成果は出ませんでした。**検証環境は不可逆操作を置いてよい場所ではなく、置いては
いけない場所です。**

> **同一ボリュームの測定を FlexCache の答えとして読まないこと**: [検証記録](verification/s3ap-nfs-visibility.md)
> の数値は、1 つのボリュームに S3 Access Point と NFS の両方からアクセスした場合のものである。
> FlexCache を経由していない。前者は後者の前提条件だが、前者の数値を後者の答えとして
> 引用することはできない。この 2 つを区別することが、この表がある理由の半分である。

### ONTAP バージョンを併記できなかった件

上の測定では ONTAP のバージョンを特定できなかった。FSx for ONTAP の `DescribeFileSystems` が対象の
既存ファイルシステムに対して `FileSystemTypeVersion` を返さず、ONTAP の REST API は
資格情報なしにバージョンを返さないためである。

**この穴は環境を新しく作れば塞がる。**
[収集側のテンプレート](../../environments/aws-origin/template.yaml)は `fsxadmin` の資格情報を
ファイルシステムと同時に作り、検証ホストからそれを読めるようにし、ONTAP の 443 番ポートへの
経路を用意している。既存環境を借りて測ると、この種の情報が後から手に入らないことがある。

## 段階を上げるとき

- 未確認 → ドキュメント記載: 出典 URL を添える
- ドキュメント記載 → 検証済み: 上記の環境情報と、確認手順を添える
- 段階を下げるのはいつでもよい。上げるときだけ根拠を要求する

## 関連ドキュメント

| ドキュメント | 内容 |
|---|---|
| [測定記録の索引](verification/README.md) | 実測の記録と未実施の計画を、段階つきで一覧する |
| [PoC チェックリスト](poc-checklist.md) | 未検証項目を確かめる順序 |
| [サポート状況](support-matrix.md) | 公開ドキュメントに何が書かれているか |
| [他クラウドとの接続経路](multi-cloud-connectivity.md) | 他クラウドとの接続の選択肢、対応リージョン、暗号化の層 |
| [最初に決めること](design-first-decisions.md) | 未確認だが後戻りが高い判断 |
| [委任台帳](reference/tr-integration/delegation-ledger.md) | NetApp の Technical Report 由来の知見ごとに、本体を導入プレイブックとこのリポジトリのどちらに置いたかと、プレイブックの該当ノートへのリンク |
| [Issue #235](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/235) | 高ファイル数ワークロードのメタデータ操作・列挙・FlexCache 複製コストの計測を追跡する |

---

<!-- lang-switcher:start -->
🌐 [日本語](verification-status.md) | [English](../en/verification-status.md) | [🏠 リポジトリトップ](../../README.md)
<!-- lang-switcher:end -->
