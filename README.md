# S3 Burst on ONTAP Files

![docs](https://img.shields.io/badge/docs-lint%20passing-brightgreen) ![i18n](https://img.shields.io/badge/i18n-ja%20%2F%20en-blue) ![license](https://img.shields.io/badge/license-MIT-blue) [![verification](https://img.shields.io/badge/verification-scope%20per%20claim-blue)](docs/ja/verification-status.md)

<!-- lang-switcher:start -->
🌐 [日本語](README.md) | [English](docs/en/README.md)
<!-- lang-switcher:end -->

---

> **S3 API で収集したデータを Amazon FSx for NetApp ONTAP 上で正本として管理し、独立した複製・同期
> ジョブを追加せずに、FlexCache 経由で NFS / SMB の利用拠点へオンデマンドに提供する構成の実装集です。**
> 収集側は S3 API のまま、利用側は NFS / SMB のままにできます。**ただし S3 に対応していれば動く
> とは限りません。** アクセスポイントの ARN または alias を扱えるか、必要なオペレーションが対応表に
> あるかは個別に確認します。
>
> **全量を事前にコピーするのではなく、アクセスされたデータが FlexCache に取り込まれます。**
> 「コピージョブを置かない」は「データ転送が起きない」ではありません。転送は読まれた範囲について発生し、
> Cache 側に保持されます。置かないのは、鮮度と失敗を自分で管理することになる同期の仕組みです。
>
> 名前の `burst` は、集めたデータをファイルプロトコル側へ吹き出すことを指します。
> FSx for ONTAP のスループットのバーストクレジットとは関係ありません。

**English**: collect over the Amazon FSx for NetApp ONTAP S3 Access Point, keep the origin volume as
the source of truth, and serve it on demand to NFS / SMB consuming sites through FlexCache — with no
separate copy or scheduled replication job between the two. Data that is read is pulled into the
cache on demand. The worked example is hybrid-cloud AV / ADAS Hardware-in-the-Loop testing.
Full English hub: **[docs/en/README.md](docs/en/README.md)**.

---

## この構成

![Amazon S3 Access Point から Amazon FSx for NetApp ONTAP の Origin ボリュームへ書き込み、FlexCache でキャッシュ拠点の Cache ボリューム（Amazon FSx for NetApp ONTAP は検証済み、オンプレミスの ONTAP 9 は未検証、のいずれか）へ配り、NFS / SMB クライアントが読む](docs/_assets/images/s3burst-architecture-overview.svg)

図 1: 収集層と配布層。図と下の表は同じことを述べています。画像が表示されない環境でも
判断の根拠が残るように、内容は必ず表か本文の側にも置いています。
図の中の実測値は Cache 側も FSx for ONTAP という条件のものです。**どちらの Cache platform が
どこまで確かめられているかは画像の中に入れてあります** — キャプションに置くと、図をスクリーン
ショットで持ち出したときにその但し書きだけが落ちて、両方が同じだけ確からしく見えるためです。
オンプレミスの Cache はこの構成が設計上狙っている置き場ですが未検証で、範囲は
[検証状況](docs/ja/verification-status.md)にあります。

| 層 | 何を使うか | プロトコル |
|---|---|---|
| 収集（書き込み） | FSx for ONTAP の S3 Access Point。**Origin ボリュームにだけ付ける** | S3 API |
| 正本データ | FSx for ONTAP の Origin ボリューム | — |
| 配布 | FlexCache | ONTAP 間のクラスタ / SVM ピアリング |
| 利用（本リポジトリの基準構成では読み取り専用） | ファンアウト先の Cache ボリューム | NFS / SMB のみ |

**このリポジトリでは、書き込み先として管理する Origin ボリュームを正本データと呼びます。**
これは書き込み経路を 1 つに定めるという設計上の約束です。**複数プロトコル間の競合解決、
分散ロック、アプリケーションレベルの整合性を FlexCache が保証するという意味ではありません。**
（言語版の関係を指す「原文」とは別の語です。日本語版が原文であるという記述は多言語ポリシーの節にあります。）

書き込みは常に Origin 側の S3 Access Point を通り、Cache 側には S3 を出しません。
これで書き込み経路が 1 本になります。

**FlexCache は書き込みも扱えます。** 既定の write-around と、ONTAP 9.15.1 以降の write-back です
（[FlexCache での複製](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html)）。**本リポジトリの基準構成では**、競合・ロック・切断時の動作・書き戻しの
設計範囲を抑えるため Cache を読み取り用途に限定し、書き込みを Origin 側に集約しています。
AWS は FlexCache を読み取り主体のワークフローに適するとしています。
全体像は[構成の形](docs/ja/architecture.md)にあります。

## 利用拠点が Origin と同じとき

利用拠点が Origin と同じ場所にあるなら、**この構成は不要です。** S3 Access Point だけで
「S3 で集めてファイルで読む」が満たせます。正本データを S3 バケットに置いたまま同じことを実現する
手段が S3 Files で、分かれ目は費用ではなく対応プロトコルです。

![A は Amazon S3 Access Point から Amazon FSx for NetApp ONTAP へ書き NFS v3 / v4.x と SMB で読む形、B は Amazon S3 Bucket から Amazon S3 Files を介して NFS v4.1 / v4.2 で読む形](docs/_assets/images/s3burst-single-site-options.svg)

図 2: 1 拠点で完結する 2 つの形。どちらも FlexCache によるファンアウトを持ちません。
図と下の表は同じことを述べています。

| 方式 | 向く条件 | 向かない条件 |
|---|---|---|
| A. FSx for ONTAP S3 Access Point のみ | 利用側が NFSv3 や SMB を使う。Snapshot や FlexClone を収集直後のデータに効かせたい | 固定費の下限（SSD 1 TiB とスループットキャパシティ 1 つ）を回収できない。利用側が S3 API で足りる |
| B. S3 バケット + S3 Files | 利用側が AWS 上の Linux コンピュート（Amazon EC2、AWS Lambda、Amazon EKS、Amazon ECS）で、マウントヘルパーを入れられる。正本データを S3 バケットに残したい | NFSv3、SMB、AWS 外の利用側。ファイルシステム側の書き込みを 60 秒以内に S3 へ出したい。アーカイブ系ストレージクラスからファイルで読みたい |

B の対応プロトコルは NFSv4.1 と NFSv4.2 だけで、NFSv3 と SMB は対象外です
（[非対応事項とクォータ](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-files-quotas.html)）。
NFSv3 で固定された装置や Windows の工程があるなら、費用を見る前にここで絞られます。
逆に利用側が AWS 上の Linux で大きいオブジェクトを読むなら B のほうが安く出ます。
既定のしきい値を超えるファイルは高性能ストレージに載らず、バケットから直接ストリームされるためです。

### 書き込みの期待値

プロトコルの次に効くのが、書いたものがもう一方の面に現れるまでの時間です。
向きによって効く数値が変わります。**A の数値はこの構成での実測、B の数値は AWS のドキュメント記載**で、
性質が違うので同じ表に並べません。

- **収集を S3 API で行い、利用側が読み取りだけ**なら、効くのは取り込み側です。A は同一ボリュームで
  p50 9 ms（64 B、`actimeo=0`、n=30）、B は通常数秒です。
- **A は逆向きも測っています。** ファイル側で書いて S3 Access Point から読む向きは同一条件で
  p50 44 ms でした。取り込み側より遅いものの、どちらもミリ秒の範囲に収まります。
- **利用側が書き戻す設計にすると、B では約 60 秒が下流の鮮度になります。** これは待ち時間ではなく
  書き込みの無活動時間で、追記が続いている間はバケットに出ません。
- A 側の注意は既定マウントで、サーバ側の反映よりクライアントのキャッシュ期限が支配的になります。
  上の実測は `actimeo=0` での値です。

反映レートの上限、バージョニングの必須要件、競合時の扱いを含む B の仕様は
[S3 Files を選ぶ場合の仕様](docs/ja/reference/comparison/finops-s3-vs-s3ap.md#s3-files-を選ぶ場合の仕様)に、
A の測定条件は[検証状況](docs/ja/verification-status.md)にあります。

**この構成が向かないのもここです。** 配布層が効くのは利用側が別の場所にあって動かせないときで、
同じ場所にあるなら Cache の SSD とピアリングの運用は戻りのない費用になります。
分岐の全体は[選び方](docs/ja/reference/decision-trees/choosing-this-architecture.md)、
金額の内訳は[FinOps の費用構造](docs/ja/reference/comparison/finops-s3-vs-s3ap.md)にあります。

## この先に出てくる 4 語

ONTAP を触ったことがない方向けに、以下で断りなく使う語を先に置きます。

| 語 | 意味 |
|---|---|
| **Origin** | 正本を置くボリューム。S3 Access Point はここに付けます。この構成では FSx for ONTAP 上にあります |
| **Cache** | 読む場所に置く FlexCache ボリューム。**Origin の複製ではなく、実際に読まれた分だけを持ちます** |
| **SVM** | ボリュームとプロトコル設定（NFS / SMB / S3）を束ねる単位。1 つの FSx for ONTAP に複数置けます |
| **セキュリティスタイル** | ボリュームの権限体系。**UNIX なら NFS、NTFS なら SMB** と対応し、下のとおり作る前に決めます |

## 最初に決めること

**利用拠点で NFS を使うのか SMB を使うのかは、Origin ボリュームを作る前に決めておくと安全です。**
Origin のセキュリティスタイル（UNIX / NTFS）は S3 Access Point の識別情報の種別と対応し、
そこはこのリポジトリで確認できています。

**Cache 側はセキュリティスタイルを Origin から継承します。実測しました**
（[継承の検証記録](docs/ja/verification/flexcache-security-style-inheritance.md)、2026-09-13、
ONTAP 9.18.1P6、両側 FSx for ONTAP）。**そして Cache 側で選び直す経路がありません** —
作成時に渡す引数が無く、作成後の変更は ONTAP が明示的に拒否します。

**つまり先に決める理由は「念のため」ではなく、あとから直せないことです。** 間違えると配布層の
作り直しになります。確認手順は[PoC チェックリスト](docs/ja/poc-checklist.md)、
詳細と出典は[最初に決めること](docs/ja/design-first-decisions.md)にあります。
**Cache がオンプレミス ONTAP の場合は未検証です**（測ったのは両側 FSx for ONTAP の構成）。

## はじめ方

**初めてここに来た場合は、次の 3 つを順に読んでください。** 下の表は長く、**読む順序ではなく
索引です。** 全部読む必要はありません。

1. **[構成の形](docs/ja/architecture.md)（5 分）** — 何を解いて、何を解かないか
2. **[いまの構成から読む](docs/ja/reference/decision-trees/from-your-current-setup.md)（5 分）** —
   いまお使いの構成が当てはまるか。**当てはまらない形が 2 つあり、そこで終わってよいと書いてあります**
3. **[最初に決めること](docs/ja/design-first-decisions.md)（5 分）** —
   **Origin ボリュームを作る前に決める 1 つ**（セキュリティスタイル）。**あとから変えられません**

**そのうえで実際に動かすなら、まず [最初の 1 時間](docs/ja/quickstart.md)（1 時間、約 $0.4/時）へ。**
**最小構成で 1 回だけ通し、S3 API で書いたものがファイルから読めることを自分の環境で確かめます。**
判断は求めません。埋めるのは 2 個で、最後に撤去まで書いてあります。

**全手順と、うまくいかないときの表は
[収集側のデプロイ](docs/ja/deployment/aws-cloudformation.md)（40 分）にあります。**
**パラメータを自分の環境に合わせるときは
[パラメータの選び方](docs/ja/deployment/choosing-parameters.md)** — 21 個のうち考えるのは 5 個で、
**費用が桁で変わるのは 3 箇所だけ**です。

**いま動いているものがある場合は
[いま動いているものからの移り方](docs/ja/reference/scenarios/from-what-you-run-today.md)** —
コピージョブ・Amazon EFS・S3 中心のパイプラインの 3 つの出発点について、
**足さないほうがよい条件まで**書いてあります。

**測った結果だけ見たい場合は [測定記録の索引](docs/ja/verification/README.md) から入ってください。**
実測の記録と未実施の計画が同じディレクトリに並んでいるので、**段階つきの索引を 1 枚挟んであります。**
どの数値も測定条件つきでしか意味を持ちません。

| やりたいこと | ガイド | 所要時間 |
|---|---|---|
| 構成の全体像をつかむ | [構成の形](docs/ja/architecture.md) | 5 分 |
| **いまの構成が当てはまるか見る** | [いまの構成から読む](docs/ja/reference/decision-trees/from-your-current-setup.md) | 5 分 |
| 採るべき構成か判断する | [選び方](docs/ja/reference/decision-trees/choosing-this-architecture.md) | 5 分 |
| 他の方式と比べる | [代替案との比較](docs/ja/reference/comparison/alternatives.md) | 10 分 |
| Amazon S3 Files と比べる | [S3 Files と本構成の比較検証](docs/ja/verification/s3files-vs-flexcache.md) | 10 分 |
| S3 Files の実測値と落とし穴を見る | [S3 Files 実測記録](docs/ja/verification/s3files-measured.md) | 10 分 |
| **測った記録を段階つきで一覧する** | [測定記録の索引](docs/ja/verification/README.md) | 5 分 |
| **測らずに性能の期待値を読む** | [測る前に読む性能の期待値](docs/ja/performance-expectations.md) | 15 分 |
| **自分の環境で測り直す（環境構築込み）** | [再現の手引き](docs/ja/verification/reproduction-guide.md) | 20 分 |
| スループット / IOPS / 並列度の実測を見る | [スループット実測記録](docs/ja/verification/throughput-iops-concurrency.md) | 10 分 |
| プロトコル別に測れる組み合わせを知る | [プロトコル別の可否](docs/ja/verification/protocol-matrix-efs-vs-ontap.md) | 5 分 |
| NFS / SMB / EFS の実測値を見る | [プロトコル別測定の結果](docs/ja/verification/perf-matrix-results.md) | 20 分 |
| **指定値がスループットの上限かを確かめる** | [指定値・バースト・ベースラインの実測](docs/ja/verification/throughput-capacity-burst-and-baseline.md) | 10 分 |
| SMB の台数を増やしたときの伸びを見る | [SMB の台数試験](docs/ja/verification/perf-matrix-results.md#smb-の台数試験1--4--8-台) | 5 分 |
| SMB の書き込みが持続するか見る | [SMB の書き込みの持続](docs/ja/verification/perf-matrix-results.md#smb-の書き込みの持続15-分) | 5 分 |
| 初期サイジングを測る計画を読む | [初期サイジングの測定計画](docs/ja/verification/initial-sizing-measurement-plan.md) | 15 分 |
| iSCSI / NVMe/TCP を測る計画を読む | [ブロックプロトコルの測定計画](docs/ja/verification/block-protocol-matrix-plan.md) | 15 分 |
| iSCSI / NVMe/TCP の測定結果を読む | [iSCSI の実測](docs/ja/verification/perf-matrix-results.md#f-1-iscsi-の実測)、[NVMe/TCP の実測](docs/ja/verification/perf-matrix-results.md#f-2-nvmetcp-の実測) | 15 分 |
| S3 Files のファイルシステム性能を測る計画を読む | [S3 Files のファイルシステム性能の測定計画](docs/ja/verification/s3files-throughput-matrix-plan.md) | 15 分 |
| ブロックプロトコルとこの構成の関係を先に確認する | [選び方の分岐点 0](docs/ja/reference/decision-trees/choosing-this-architecture.md#分岐点の一覧) と [代替案との比較](docs/ja/reference/comparison/alternatives.md#ブロックプロトコルiscsi--nvmetcpの構成) | 5 分 |
| 性能を測る前の考慮点を確認する | [性能検証の考慮点](docs/ja/reference/performance-testing-guide.md) | 15 分 |
| **セキュリティスタイルが Cache に継承されるかを確かめた記録を読む** | [継承の検証記録](docs/ja/verification/flexcache-security-style-inheritance.md) | 10 分 |
| SMB でマウントする前に読む | [SMB でマウントできる名前と、識別子を読む場所](docs/ja/reference/limits/smb-share-and-identifier-reading.md) | 5 分 |
| SMB の性能を測る前に読む | [SMB Multichannel が既定で無効であることと、有効化が既に張られた接続に届かないこと](docs/ja/reference/limits/smb-multichannel-enablement.md) | 5 分 |
| 検証環境の費用を見積もる | [検証パターンごとの費用構造](docs/ja/reference/comparison/finops-performance-test-patterns.md) | 10 分 |
| 費用を見積もる | [FinOps の費用構造](docs/ja/reference/comparison/finops-s3-vs-s3ap.md) | 15 分 |
| 作る前に決めることを確認する | [最初に決めること](docs/ja/design-first-decisions.md) | 5 分 |
| 何がどこまで確かめられているか知る | [検証状況](docs/ja/verification-status.md) | 5 分 |
| 対応バージョンと制約を調べる | [サポート状況](docs/ja/support-matrix.md) | 10 分 |
| 他クラウドとの接続経路を調べる | [他クラウドとの接続経路](docs/ja/multi-cloud-connectivity.md) | 10 分 |
| 用語の違いを確認する | [用語の整理](docs/ja/reference/glossary/object-access-on-ontap.md) | 5 分 |
| NetApp の Technical Report 由来の知見が、このリポジトリと導入プレイブックのどちらにあるかを見る | [TR のスコープ台帳](docs/ja/reference/tr-integration/scope-ledger.md) と [委任台帳](docs/ja/reference/tr-integration/delegation-ledger.md) | 15 分 |
| 最小構成で 1 回通す | [最初の 1 時間](docs/ja/quickstart.md) | 1 時間 |
| 検証環境をデプロイする（AWS 側） | [収集側のデプロイ](docs/ja/deployment/aws-cloudformation.md) | 40 分 |
| パラメータを自分の環境に合わせる | [パラメータの選び方](docs/ja/deployment/choosing-parameters.md) | 10 分 |
| いま動いているものから移る | [いま動いているものからの移り方](docs/ja/reference/scenarios/from-what-you-run-today.md) | 15 分 |
| 本番に持っていくときの差分 | [検証環境と本番の差分](docs/ja/from-verification-to-production.md) | 15 分 |
| 検証環境をデプロイする（AWS 以外） | [配布側のデプロイ](docs/ja/deployment/onprem-terraform.md) | 40 分 |
| 実測値と測定条件を見る | [検証記録](docs/ja/verification/s3ap-nfs-visibility.md) | 10 分 |
| 実機で確かめる | [PoC チェックリスト](docs/ja/poc-checklist.md) | 10 分 |

> **中核の end-to-end は、Cache 側も FSx for ONTAP という条件で検証済みです。**
> S3 Access Point で Origin に書いたオブジェクトは、FlexCache の Cache ボリューム上の NFS マウントから
> **p50 8 ms** で読めました（2026-08-09、ap-northeast-1、ONTAP 9.18.1P3D1 両クラスタ、
> 同一リージョンの VPC ピアリング、NFSv3、UNIX、64 B、`actimeo=0`、n=30、boto3 の持続セッション）。
> **同じ方向を 3 回測っており、p50 は 7〜14 ms に散ります。**
> SMB でも同条件で測っています（[FlexCache 検証記録](docs/ja/verification/flexcache-s3ap-visibility.md)、
> [全方向比較](docs/ja/verification/cross-protocol-directions.md)）。
>
> **主経路として掲げている「Cache をオンプレミス ONTAP に置く形」は未検証です。**
> 遠隔・高レイテンシ経路、NTFS、Cache 複数も未検証です。
> 検証済みの範囲と未検証の範囲は[検証状況](docs/ja/verification-status.md)に 1 か所でまとめてあります。
> 実測していない性能値・コスト値はこのリポジトリには書きません。

## 実装パターン

拡張の単位を「集める側」「配る側」「つなぐ側」に分けてあります。片方だけ足せます。

| ディレクトリ | 何が入るか |
|---|---|
| [`patterns/collect/`](patterns/collect/) | S3 Access Point でデータを集める |
| [`patterns/serve/`](patterns/serve/README.md) | FlexCache で NFS / SMB に配る。**いまは空で、理由がそこに書いてあります**（ピアリングと FlexCache に AWS API が無く、テンプレート 1 枚で表せない） |
| [`patterns/pipelines/`](patterns/pipelines/README.md) | 収集と配布を組んだワークロード単位の構成。**いまは空**（配る側が先。かつ主経路が未検証） |

雛形は [`patterns/_template/`](patterns/_template/README.md) です。
`make new-pattern AXIS=collect SLUG=<名前>` で起こせます。

<details>
<summary><strong>📁 リポジトリの構成</strong></summary>

```text
├── README.md                # 日本語ハブ（このファイル）
├── AGENTS.md                # コーディングエージェント向けの規約
├── llms.txt                 # LLM / クローラー向けのリポジトリマップ
├── docs/
│   ├── ja/                  # 原文
│   │   ├── architecture.md            # 構成の形
│   │   ├── design-first-decisions.md  # 作る前に決めること
│   │   ├── support-matrix.md          # 対応状況と制約
│   │   ├── verification-status.md     # 検証済み / 未検証
│   │   ├── portability.md             # 層ごとの置き換え
│   │   ├── poc-checklist.md           # 検証の順序
│   │   └── reference/
│   │       ├── comparison/            # 代替案との比較
│   │       ├── decision-trees/        # 選び方
│   │       ├── glossary/              # 用語
│   │       └── limits/                # 上限値
│   ├── en/                  # Tier 1 のみ
│   ├── i18n-manifest.txt    # どの文書にどの言語が必要か
│   └── i18n-terms.md        # 訳語と、訳さないもの
├── patterns/                # collect / serve / pipelines
├── shared/                  # パターン間で共有するモジュール
├── tools/                   # ドキュメント検査
├── scripts/                 # 保守用スクリプト
└── tests/                   # 検査ツール自体のテスト
```

`docs/ja/README.md` は存在しません。GitHub がトップページに描画するのはルートの `README.md` で、
それが日本語のハブそのものだからです。

</details>

<details>
<summary><strong>🔧 ローカル検証</strong></summary>

```bash
pip install -r requirements-dev.txt   # ruff / pytest / cfn-lint（バージョン固定）
npm install -g markdownlint-cli2      # pip では入らない
brew install gitleaks                 # pip では入らない

make help    # ターゲット一覧
make all     # コミットゲート
```

`make all` は lint / i18n / スイッチャー / 監査 / 秘密情報 / リンク / AGENTS.md 予算 /
英語ドキュメントの言語 / 本文中の数値 / テストをまとめて通します。
**最後の編集のあとに**実行してください。

`make audit` は命名（`FSx for ONTAP` 以外の表記）、出典マーカー、比較の書き方、個人情報、
そして「FlexCache duality と S3 Access Point の接続を別の機構として書けているか」を見ます。
`make counts` は本文に書かれたパターン数を `patterns/*/*/template.yaml` から数え直します。

執筆規約は [CONTRIBUTING.md](CONTRIBUTING.md) にあります。

</details>

<details>
<summary><strong>🌐 多言語ポリシー</strong></summary>

日本語が原文です。文書の言語はディレクトリで表します（`docs/ja/` / `docs/en/`）。
ファイル名に `.en` は付けません。

| ティア | 対象 | 言語 |
|---|---|---|
| Tier 1 | ルート `README.md` と `docs/en/README.md`、および [`docs/i18n-manifest.txt`](docs/i18n-manifest.txt) に列挙した文書 | 日本語 + English |
| Tier 2 | まだ昇格していない文書 | 日本語 |

`docs/ja/` の文書はすべて昇格済みで、現在 Tier 2 は空です。Tier 2 は仕組みとして残しています。
新しい文書は日本語で先に書き、内容が動かなくなってから英語版を作るためです。
翻訳の早すぎる着手は、その後の編集をすべて 2 倍にします。

英語版が正確さについて日本語版に劣ることは各文書の冒頭に書いてあります。
機械支援で作り、公開前のネイティブレビューを経ていないためです。
食い違いを見つけた読者が報告できる状態を先に作り、翻訳の誤りは通常の修正として扱います。

言語スイッチャーは手で書きません。`make switcher-write` が実在する言語から生成します。
訳語と訳さないものは [`docs/i18n-terms.md`](docs/i18n-terms.md) にあります。

</details>

<details>
<summary><strong>🤖 AI エージェント / クローラー向け</strong></summary>

| ファイル | 用途 |
|---|---|
| [`llms.txt`](llms.txt) | リポジトリ全体のマップ（[llmstxt.org](https://llmstxt.org/) 準拠） |
| [`AGENTS.md`](AGENTS.md) | 規約・禁止事項・検証手順 |
| [`docs/ja/verification-status.md`](docs/ja/verification-status.md) | 主張ごとの段階（検証済み / ドキュメント記載 / 未検証 / 未確認） |

**引用する側への注意**: 主張ごとに段階が違います。中核の end-to-end は Cache 側も
FSx for ONTAP という条件で検証済みですが、**主経路であるオンプレミス ONTAP Cache は未検証です。**
段階を確認せずに事実として引用しないでください。「未確認」は「できない」ではありません。
数値は環境（リージョン、ONTAP バージョン、構成、オブジェクトサイズ、並列度）と
併せてのみ意味を持ちます。

**混同しやすい点**: ONTAP の FlexCache duality と S3 Access Point の接続は**別の機構**です。
一方の対応状況を他方の根拠として使わないでください。
この構成はどちらも使いません。区別は
[用語の整理](docs/ja/reference/glossary/object-access-on-ontap.md)にあります。

</details>

## 関連リポジトリ

このリポジトリは**構成そのもの**を扱います。収集と配布を 1 本の設計として記述し、
プラットフォーム差と未検証箇所を表で明示することが役割です。**FSx for ONTAP 全体の入口ではありません。**
判断の前に読むもの、この構成の前後で必要になるものは別のリポジトリにあります。

**先に読む — 構成を決める前**

| リポジトリ | ここに来る前に答えが出ること |
|---|---|
| [FSx-for-ONTAP-Adoption-Playbook](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook) | 評価から運用までのライフサイクルと、データ保護・性能・コスト・マルチプロトコル ID などのテーマ別知見。**知見ごとの根拠の段階が明示されています。** そもそも FSx for ONTAP を採るのか、どう移行するのかはここ |
| [VMware-Migration-EC2-ONTAP](https://github.com/Yoshiki0705/VMware-Migration-EC2-ONTAP) | VMware ESXi から Amazon EC2 + FSx for ONTAP への移行経路の実機検証。既存の ONTAP 運用モデルを AWS へ引き継ぐ場合の入口 |
| [BLEA-FSx-for-ONTAP-Usecase](https://github.com/Yoshiki0705/BLEA-FSx-for-ONTAP-Usecase) | ガードレールを敷いた土台の上に FSx for ONTAP を載せる形。ゲストシステムのユースケースとして構成されています |

**収集側の下流 — S3 API で集めたあと**

| リポジトリ | 何を足せるか |
|---|---|
| [FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns](https://github.com/Yoshiki0705/FSx-for-ONTAP-S3AccessPoints-Serverless-Patterns) | S3 Access Point を起点にしたサーバーレスの処理パターン。イベント駆動のパイプライン、容量のガードレール、シークレットのローテーション。**個別パターンはそちらに残ります** |
| [FSx-for-ONTAP-Lakehouse-Integrations](https://github.com/Yoshiki0705/FSx-for-ONTAP-Lakehouse-Integrations) | 集めたデータをデータレイク / レイクハウス基盤から扱う経路 |
| [FSx-for-ONTAP-Agentic-Access-Aware-RAG](https://github.com/Yoshiki0705/FSx-for-ONTAP-Agentic-Access-Aware-RAG) | 同じデータを RAG から扱う形。**ファイル側のアクセス制御を検索結果に反映させる構成**で、AWS CDK のサンプルがあります |
| [ONTAP-Edge-to-Cloud-AI](https://github.com/Yoshiki0705/ONTAP-Edge-to-Cloud-AI) | 収集元がエッジ機器の場合。分散したデータを集約してから AI / 分析へ渡す経路 |

**組んだあと — 運用と保護**

| リポジトリ | 何を答えるか |
|---|---|
| [FSx-for-ONTAP-Observability-integrations](https://github.com/Yoshiki0705/FSx-for-ONTAP-Observability-integrations) | 監査ログを外部の可観測性基盤へ送る経路。**EC2 を置かない形**で、S3 Access Point と AWS Lambda を使います。**このリポジトリには監視の設計がありません。** 性能を測ったあとに続けて読む先はここ |
| [FSx-for-ONTAP-Cyber-Resilience-Patterns](https://github.com/Yoshiki0705/FSx-for-ONTAP-Cyber-Resilience-Patterns) | 正本データの保護。ONTAP 側の検知機構、FPolicy によるイベント駆動の対応、サードパーティのファイルセキュリティ連携、ストレージネイティブのデータ保護 |

**このリポジトリと Playbook の分担は取り決めがあります。** 測定と、それを生む環境はこちらが持ち、
判断とガイダンスは Playbook が持ちます。Playbook はこちらの主張を条件付きで引用し、**引用した文字列が
消えたことを検出する仕組みを双方に置いています**（`make incoming-probes`）。同じ測定値を 2 か所に置くと、
更新が止まった側が訂正された側より長く生き残るためです。

## 免責

本リポジトリは個人が整理した技術情報であり、所属組織の公式見解ではありません。
ガバナンスや規制対応に関する記述は**一般的な設計上の考慮事項**であり、
法務・コンプライアンス上の判断ではありません。

対応状況は AWS のサービス仕様と ONTAP のバージョンの両方に依存します。
「ドキュメントに記載がある」ことは「実機で動く」ことを意味しません。
本番環境に適用する前に、必ず自分の環境で確認してください。

本リポジトリの日本語版が原文です。英語版は機械支援による訳文で、
公開前のネイティブレビューを経ていません。内容が食い違う場合は日本語版が優先します。
誤りを見つけた場合は Issue でお知らせください。

## ライセンス

MIT — [LICENSE](LICENSE)

---

<!-- lang-switcher:start -->
🌐 [日本語](README.md) | [English](docs/en/README.md)
<!-- lang-switcher:end -->
