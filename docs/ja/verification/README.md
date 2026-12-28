
# 測定記録の索引

このディレクトリには、**この構成について実際に測った記録**と、**まだ測っていないものの計画**が
入っています。どちらもファイル名からは区別できないので、下の表の「段階」で見てください。

**最初に見るなら 2 つです。**

1. **[S3 Access Point で書いたものが Cache 側の NFS で読めること](flexcache-s3ap-visibility.md)** —
   この構成の中心にある主張そのもの。**p50 8 ms**（2026-08-09）
2. **[スループット / IOPS / 並列度の実測](throughput-iops-concurrency.md)** —
   数値を引用する前に読む記録。**1 台の測定をストレージの上限と読むと間違える**ことが、
   この記録の中で 2 回起きています

> **どの数値も測定条件つきでしか意味を持ちません。** 引用するときはリージョン・ONTAP の版・
> ファイルシステムの世代とスループット設定・オブジェクトサイズ・並列度・何を測ったか（クライアント側か
> サービスのメトリクスか ONTAP のカウンタか）を一緒に運んでください。理由と必須項目は
> [検証状況](../verification-status.md#性能値コスト値の扱い)にあります。

## 構成の中心を確かめた記録

| 記録 | 答える問い | 段階 |
|---|---|---|
| [S3 Access Point の書き込みが Cache 側でいつ見えるか](flexcache-s3ap-visibility.md) | 別クラスタの Cache ボリューム上の NFS マウントから、いつ読めるか | 検証済み（FSx for ONTAP どうし） |
| [S3 Access Point と NFS の相互可視性](s3ap-nfs-visibility.md) | **同一ボリューム**に両方から入ったときの可視性。**FlexCache の検証ではありません** | 検証済み |
| [全方向の可視性比較と NAS バケットの制約](cross-protocol-directions.md) | 4 方向の反映速度と、FlexCache duality が FSx for ONTAP で有効化できるか | 検証済み |
| [Google Cloud NetApp Volumes を Cache とするデータ経路](flexcache-gcnv-data-path.md) | HA VPN 越しの NFS・SMB・S3 Access Points の書き込みが、Google Cloud NetApp Volumes（ONTAP モード）の Cache でいつ見えるか | 検証済み（各条件 1 回、2026-12-17、12-18、12-19。SMB は読み方で値が変わる） |
| [スクリーンショット付きの構築手順（Google Cloud NetApp Volumes との FlexCache）](crosscloud-flexcache-setup-procedure.md) | 上の記録の構成を、プロジェクトの作成から VPN、クラスタピア、SVM ピア、FlexCache、撤去まで、画面付きで組む手順 | 手順（1 つの環境、1 回の実施の記録。測定値は載せない） |
| [セキュリティスタイルの継承](flexcache-security-style-inheritance.md) | Cache は Origin のスタイルを継承するか、作成後に変えられるか | 検証済み（継承する。作成時指定も後からの変更も手段が無い） |

## スループットと上限の記録

| 記録 | 答える問い | 段階 |
|---|---|---|
| [スループット / IOPS / 並列度の実測](throughput-iops-concurrency.md) | 何が数値を動かすか。**1 台の測定を上限と読むと外れる件**（単独 1,195.27 が、転送サイズと多重度を直すと 1,646.17 まで伸びる）を含む | 検証済み |
| [指定値・バースト・ベースラインの実測](throughput-capacity-burst-and-baseline.md) | 購入した指定値がそのまま上限なのか、バーストが混ざるのか | 検証済み |
| [プロトコル別測定の結果](perf-matrix-results.md) | NFS / SMB / EFS に加え、iSCSI と NVMe/TCP（F-1〜F-8）を同じ手法で並べた結果。**同じデータを共有するかで読み取り合計が 5.5 倍変わる** | 検証済み |
| [iSCSI の実測](perf-matrix-results.md#f-1-iscsi-の実測) | iSCSI のスループットと IOPS（セッション数 1 / 2 / 16） | 検証済み |
| [NVMe/TCP の実測](perf-matrix-results.md#f-2-nvmetcp-の実測) | NVMe/TCP のスループットと IOPS。iSCSI と同じセッション数で並べた結果 | 検証済み |
| [capacity pool の読み取り操作数](fsx-ontap-cpool-read-operations-measured.md) | FSx for ONTAP の S3 Access Points で ALL ボリュームを読んだとき、CloudWatch の `CapacityPoolReadOperations` が 1 回の `GetObject` で何回立つか。**4 MiB で 34.67〜36.73 回（ALL だけ読んだ Single-AZ の 4 バッチ）。操作数が 0 回のバッチが 35 バッチ中 18 バッチ** | 検証済み（2 ファイルシステム、1 日、バッチごとに 1 回）。CloudWatch の操作数。請求との突き合わせは別の日・別のファイルシステムで 1 回行い、請求に約 5,650 件 / 日の基準値があった。GET 1 回あたりの請求件数は未確認 |
| [Windows の 1 台から SMB・S3 Access Points・S3 標準を読んだ記録（Playbook）](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/performance/notes/smb-s3-access-points-and-s3-standard-first-read-from-one-windows-client.md) | S3 Access Points と SMB の読み取りを Windows から並べた記録。同じクライアント・同じファイル・同じ日で、8 KiB・64 KiB・1 MiB を測っている。この Spoke の記録は Linux のみで SMB を含まない | Playbook 側の記録（参照） |
| [階層別の `GetObject` 遅延（VPC 内、Single-AZ と Multi-AZ 第 1 世代）](fsx-ontap-tier-latency-in-vpc-measured.md) | SSD と capacity pool のボリュームを VPC 内の EC2 から交互に読んだときの差。**届いた 4 MiB で ALL が +110.4 ms 遅い（Multi-AZ 優先 AZ、4 バッチ）。届かなかったバッチの差は capacity pool の遅延ではない** | 検証済み（1 日、Single-AZ の届いたバッチは 1 バッチ）。オンプレミスのクライアントは未測定 |

**1 台で測った数字を上限として引用しないでください。** 同じファイルシステムで、8 スレッド・
転送サイズ 64 KiB のときは約 1,200 MB/s でした。**転送サイズを 1 MiB にすると 1,446.66、
スレッドを 16 にすると 1,646.17 まで伸び、そこでファイルシステム側が飽和します。**
**クライアント側で飽和していた装置はありません** — 効いていたのは設定 2 つです。

## 他のサービスと並べた記録

| 記録 | 答える問い | 段階 |
|---|---|---|
| [Amazon S3 Files の実測](s3files-measured.md) | S3 Files 単体での反映の速さと意味論 | 検証済み |
| [S3 Files のファイルシステム性能](s3files-throughput-measured.md) | S3 Files 単体のスループット / IOPS。**頭打ちは efs-proxy の 1 コア** | 検証済み（1 台 1 回のサンプル） |
| [S3 Files の `StorageBytes` 増分と作業セット比](s3files-active-ratio-measured.md) | 作業セットの一部を読んだとき高性能ストレージに載る量。**読んだバイトの 1.094 倍（データ + メタデータ合計）** | 検証済み（1 回の観測）。読み取りの請求数量は CloudWatch に一致、書き込みは増分から見積った取り込み量の約 0.97（[突き合わせ](s3files-billing-reconciled.md)）。保管の時間積分は未確認 |
| [S3 Files の 64 KiB 読み取りにおけるコールドとウォームの遅延](s3files-warm-cold-latency-measured.md) | 初めて読むファイルと 2 分後の再読みの遅延。**p50 は 230.22 ms 対 18.71 ms（各 n = 360）。コールドの経路は区別できていない** | 検証済み（1 クライアント、1 日、1 回の実行）。経路は未確認 |
| [S3 Files の請求数量と CloudWatch 指標の突き合わせ](s3files-billing-reconciled.md) | 2 日分の測定で、読み取りの請求数量が `DataReadBytes` + `MetadataReadBytes` に一致するか。**4 MiB のオブジェクトの読み取りにもメタデータ課金が立つ** | 検証済み（2 日、各 1 回の観測）。請求額は未確認（Estimated、クレジットで相殺） |
| [S3 Files と本構成の比較検証](s3files-vs-flexcache.md) | 同一ホスト・単一クロックで 4 方向を並べた結果 | 検証済み（両側とも実測） |
| [プロトコル別の可否](protocol-matrix-efs-vs-ontap.md) | Amazon EFS と並べて測れる組み合わせはどこまでか。**可否は実測、性能値は未測定** | 可否は検証済み |

## 機能の可否を確かめた記録

| 記録 | 答える問い | 段階 |
|---|---|---|
| [presigned URL と UploadPartCopy](s3ap-operations.md) | 公式対応表と実際の挙動が一致するか（**測定時は 2 点とも逆向きだった。presigned URL は 2026-10-08 時点の対応表と一致。`UploadPartCopy` の `NoSuchKey` は、2026-11-24 に FSx-for-ONTAP-Adoption-Playbook が再確認したところ再現しなかった（[記録](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/data-utilization/notes/s3-access-point-constraints.md)）**） | 検証済み（測定日の結果として） |
| [マルチパートの境界と Internet origin 経由の書き込み](s3ap-multipart-internet-origin.md) | パート 5 GiB と全体 50 GiB の境界でどう振る舞うか、NFS 直書き込みとどれだけ差があるか。**1 構成・回数限定のサンプル実行** | 検証済み（1 構成・各 1〜2 回）。全体 50 GiB 超の判定は未観測 |

## 自分で測るときに読むもの

| ドキュメント | 内容 | 段階 |
|---|---|---|
| [再現の手引き](reproduction-guide.md) | 環境の作り方と合格条件。**測定を無効にする既定値の一覧つき** | 手順 |
| [ブロック測定の実行手順](block-measurement-runbook.md) | iSCSI / NVMe-TCP を測るときの手順 | 手順 |
| [性能検証の考慮点](../reference/performance-testing-guide.md) | 測る前に踏む落とし穴（ファイル / S3） | 手順 |
| [S3 Files のマウントで踏んだ落とし穴](s3files-mount-pitfalls.md) | マウントが無言でハングする原因（CloudWatch Logs）と EFS 由来の経路 | 手順 |
| [ブロックプロトコルを測るときの考慮点](../reference/block-protocol-testing-guide.md) | 測る前に踏む落とし穴（iSCSI / NVMe-TCP） | 手順 |

**測らずに設計を進められるなら、そのほうが速くて安いです。**
数値と条件は[測る前に読む性能の期待値](../performance-expectations.md)にまとめてあります。

## まだ測っていないものの計画

| 計画 | 何を測る予定か | 段階 |
|---|---|---|
| [初期サイジングの測定計画](initial-sizing-measurement-plan.md) | 最初に買う指定値を決めるための測定 | 計画（未実施） |
| [プロトコル別スループットの測定計画](throughput-protocol-matrix-plan.md) | プロトコルを揃えて並べる測定 | 計画 |
| [S3 Files のファイルシステム性能の測定計画](s3files-throughput-matrix-plan.md) | S3 Files 単体のスループット・IOPS・並列度・台数 | 計画（未実施） |
| [ブロックプロトコルの測定計画](block-protocol-matrix-plan.md) | iSCSI / NVMe-TCP の測定 | 計画と実施記録（F-1〜F-8 は実施済み。結果は上の「プロトコル別測定の結果」） |

## 未検証の範囲

**何が確かめられていて何がまだかは、記録ごとに散らさず 1 か所にまとめてあります。**
[検証状況](../verification-status.md)を見てください。**主経路として掲げている「Cache を
オンプレミス ONTAP に置く形」は未検証です。**
