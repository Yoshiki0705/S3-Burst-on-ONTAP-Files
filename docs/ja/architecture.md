# 構成の形 — 収集は S3 API、利用は NFS / SMB

<!-- lang-switcher:start -->
🌐 [日本語](architecture.md) | [English](../en/architecture.md) | [🏠 リポジトリトップ](../../README.md)
<!-- lang-switcher:end -->

この構成は 2 つの層に分かれる。**収集層**が S3 API で書き込みを受け、**配布層**が FlexCache で
利用拠点へ配る。読む側のプロトコルは NFS / SMB のままで、両者の間に独立した複製・同期ジョブを置かない。

**FlexCache は疎なキャッシュで、アクセスされたデータを Origin から取り込んで Cache 側に保持する。**
データ転送が起きないわけではない。起きないのは全量の事前コピーと、鮮度と失敗を自分で管理する
同期の仕組みである。

**Cache は Origin の性能を分けてもらう仕組みではなく、読み取り側に別の容量を足す仕組みである。**
Cache は独立したファイルシステムなので、自分の throughput capacity・自分のメモリ・自分のバースト
許容量を持つ。実測では、非圧縮データで **Cache 常駐の読み取りが Origin 直読みの 2.31 倍**だった
（[実測記録](verification/throughput-iops-concurrency.md#c--origin-より速い-flexcache-と前回の53の逆転)、
両側 128 MBps 構成）。**代価は初回にかかる。** 一度も読まれていないデータの初回読み取りは常駐時の
2.88 分の 1 で、この差は設計時に見込む必要がある。

**ただしこの向きは指定値で変わる。** Origin だけを 2048 MBps に上げて測り直すと、Cache 常駐
210.59 に対して Origin 直読みが 1,706.67 MB/s で、**Origin のほうが 8.1 倍速くなった**
（[実測記録](verification/throughput-iops-concurrency.md#origin-を-2048-mbps-に上げたときの向きの逆転2026-09-18)、
Origin 2048 / Cache 128、2026-09-18）。**Cache 側の天井は Cache 自身の指定値で決まり、Origin を
上げても動かない。** 初回と常駐の差も、どちらも Cache の天井で止まるため +1.5% まで縮んだ。
**消費側の要求から Cache の指定値を決めること。**

```mermaid
flowchart LR
    subgraph AWS["AWS"]
        APP[アプリ / データ収集元]
        AP[S3 Access Point]
        ORIGIN[(FSx for ONTAP<br/>Origin ボリューム)]
        APP -->|PutObject| AP
        AP --> ORIGIN
    end
    subgraph EDGE["ファンアウト先（ONTAP ベース）"]
        C1[(Cache<br/>ボリューム)]
        C2[(Cache<br/>ボリューム)]
        N1[NFS クライアント]
        S1[SMB クライアント]
        C1 --> N1
        C2 --> S1
    end
    ORIGIN -.->|FlexCache| C1
    ORIGIN -.->|FlexCache| C2
```

図は下の表と同じことを述べている。Mermaid はすべての閲覧環境で描画されるわけではなく、
スクリーンリーダーからも読み取りにくいので、判断の根拠は必ず表か本文の側にも置く。

| 層 | 何を使うか | プロトコル |
|---|---|---|
| 収集（書き込み） | Amazon FSx for NetApp ONTAP の S3 Access Point | S3 API |
| 正本 | FSx for ONTAP の Origin ボリューム | — |
| 配布 | FlexCache | ONTAP 間のクラスタ / SVM ピアリング |
| 利用（本リポジトリの基準構成では読み取り専用） | ファンアウト先の Cache ボリューム | NFS / SMB のみ |

**「正本データ」は、書き込み先として管理するボリュームを指す。** この構成では Origin ボリュームである。
書き込み経路を 1 つに定めるという設計上の約束であり、**複数プロトコル間の競合解決、分散ロック、
アプリケーションレベルの整合性を FlexCache が保証するという意味ではない。** 同時書き込みの扱いは
[S3 AP 設計ガイド](reference/limits/s3ap-design-guide.md)にある。

## S3 Access Point の取り付け — Origin 側のみ

この 1 点が設計を大きく単純にする。Cache 側は S3 を提供せず、NFS / SMB で使う。

- **書き込み経路が 1 本になる。** 正本データは Origin であり、書き込みは常に AWS 側の S3 Access Point を
  通る。**FlexCache は書き込みを扱える**（既定の write-around、ONTAP 9.15.1 以降の write-back）が、
  **本リポジトリの基準構成では** Cache を読み取り用途に限定し、書き戻しの設計判断を主題から外している。
  AWS は FlexCache を読み取り主体のワークフローに適するとしている（[FlexCache での複製](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html)）。
- **ファンアウト先に S3 の実装差を持ち込まない。** 「ファイルを S3 で見せる」機能は
  プラットフォームごとに別実装だが（[用語の整理](reference/glossary/object-access-on-ontap.md)）、
  この構成ではその機能を Origin 側の 1 か所だけで使う。Cache 側に要求するのは FlexCache と
  NFS / SMB だけになる。
- 結果として、たとえば「あるプラットフォームのキャッシュボリュームではオブジェクト用バケットを
  作れない」という制約は、この設計には影響しない。Cache 側でオブジェクトアクセスを使わないため。

## Cache 側に S3 を出す機構は使わない

ONTAP の FlexCache duality は、Cache ボリュームに ONTAP 自身の S3 アクセスを許可する機能で、
FSx for ONTAP の S3 Access Point をボリュームに接続することとは**別の機構**である。
一方の対応状況をもう一方の根拠として使わない。この構成はどちらも使わない。

区別が必要な理由は[用語の整理](reference/glossary/object-access-on-ontap.md)に置いた。
現時点の対応状況は[サポート状況](support-matrix.md)、何を確かめていて何を確かめていないかは
[検証状況](verification-status.md)にある。

## Origin ボリュームを作る前に決めること

Origin のセキュリティスタイル（UNIX / NTFS）は、S3 Access Point の識別情報の種別と対応する。
**Cache 側はこれを Origin から継承する。実測した**
（[継承の検証記録](verification/flexcache-security-style-inheritance.md)、両側 FSx for ONTAP）。
**Cache 側で選び直す経路は無いので、後から変えると配布層の作り直しになる。**
**「現場で NFS を使うのか SMB を使うのか」は Origin ボリュームの作成前に決める。**
理由は非対称性ではなく、**あとから直す手段が無いこと**である。

詳細と出典は[最初に決めること](design-first-decisions.md)にまとめた。
Get Started の前に読む価値があるのはこの 1 点だけなので、他の設計判断とは分けてある。

## この構成が解くこと

- 収集を S3 API で受けつつ、利用側は NFS / SMB のまま。両者の間に独立した複製・同期ジョブを置かない。転送は読まれた範囲について発生する
- 書き込み経路を Origin 側の S3 Access Point に集約できる（本リポジトリの設計上の主張であり、
  引用先の実測がこの集約を検証したものではない）。**ただし認可は単一層ではない。**
  独立した 2 層（Layer 1 = AWS 側、Layer 2 = ファイルシステム側）を順に通り、両方を通らなければ
  データに届かない。**Layer 1（AWS 側）はさらに 5 つの Stage に分かれ、評価される順序が
  一様ではない**（[ネットワークアクセスの設定](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/configuring-network-access-for-s3-access-points.html)）。

  1. **Stage 1: Network origin check** — VPC origin のアクセスポイントでは、リクエストが
     束縛先の VPC のエンドポイントから来ているかを**他のポリシー評価より先に**見る。
     ここで一致しなければ、以降の Stage に進む前に拒否される
  2. **Stage 2: VPC endpoint policy** — VPC endpoint を経由するリクエストにだけ適用される
  3. **Stage 3: access point policy** — 同一アカウントでは identity-based ポリシーと
     どちらか一方が許可すれば足りるが、**クロスアカウントでは両方が許可を出す必要がある**。
     同一アカウントで絞り込みたい場合は `Allow` を狭くするのではなく明示的な**拒否**を書く
     （`Allow` だけでは identity-based ポリシー側の許可が残るため絞り込みにならない）
  4. **Stage 4: IAM identity policy** — 呼び出し元のプリンシパルと `s3:` アクションを評価する
  5. **Stage 5: Service control policies (SCPs)** — AWS Organizations 配下にある場合、
     明示的な拒否はアカウント配下のすべてに及ぶ
     （[IAM のポリシー評価ロジック](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic_policy-eval-denyallow.html)）

  **Stage 2〜5 はまとめて評価され、どの Stage の明示的な拒否も他 Stage の許可を上書きする。**
  Stage 1 だけが順序として先に立つ。**Layer 1 の 5 Stage すべてが正しく設定されていても、
  DNS 転送を集中させた centralized VPC endpoint 構成では別の理由で拒否されることがある**
  — VPC origin の束縛先 VPC と、実際にトラフィックが通った VPC endpoint の VPC が
  一致しないケースで、Route 53 Resolver のフォワーディングルールが原因になる
  （[ドキュメント記載](https://repost.aws/articles/ARIOhwOHPMSOupacb7AbcdAQ/managing-fsxn-s3-access-points-in-centralized-vpc-endpoint-architectures)、
  診断は CloudTrail の `vpcEndpointId` / `vpcEndpointAccountId` を見る）。
  **この構成での実測はなく、公式ドキュメントおよび AWS re:Post 記事の記載に基づく。**

  Layer 2（ファイルシステム側）はアクセスポイントに固定した識別情報が持つファイル権限
  （mode bits / ACL）を評価する。**層をまたいだ引き算は起きない**。Layer 1 内の結合と、
  `Allow` だけでは絞れないことは
  そのとおりになることを確かめた[実測記録](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/security-governance/notes/access-point-authorization-layers.md#layer-1--結合で評価されることの帰結)がある（実測は Stage 3 の access point policy と
  Stage 4 の identity-based ポリシーの結合を対象にしたもので、Stage 1 の Network origin check や
  Stage 2 の VPC endpoint policy を含まない）。
  Layer 2 が絞り込みを担うことの[対測定](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/security-governance/notes/access-point-authorization-layers.md#layer-2--絞り込みを担うファイルシステム側の権限)も同じ記録にある
- **集約すると監査でも主体が 1 つに潰れる。** ONTAP のファイルアクセス監査に残るのはアクセスポイントに
  固定した識別情報の SID だけで、`SubjectUserName` と `SubjectDomainName` は `Not Present`、
  `SubjectIP` は AWS のサービス側アドレスである（1 クライアントの連続 2 リクエストで別の値になった）。
  呼び出し元の特定には AWS CloudTrail との突き合わせが要る。**ファイル単位の操作を主体別に追跡する
  要件があるなら、アクセスポイントの分割が監査の粒度を決める。** 分割は実測ではなく、
  この実測から導かれる設計上の帰結である（[実測](https://github.com/Yoshiki0705/FSx-for-ONTAP-Adoption-Playbook/blob/main/docs/ja/domains/security-governance/notes/access-point-authorization-layers.md#監査ログに記録される主体)。追えないものの一覧は
  [上限値](reference/limits/s3-access-point.md#監査で追えるものと追えないもの)）
- 読み取りの局所化。必要な範囲だけを利用拠点に持ち込む
- 収集層を別のプラットフォームに置き換えても、配布層の設計が変わらない — **これは設計上の意図で
  あって、他プラットフォームでの成立は[未確認](portability.md)である**

## この構成が解かないこと

**FSx for ONTAP に接続された S3 Access Point が対応するのは S3 API の一部で、Amazon S3 の全機能ではない**（[対応表](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)）。適用できないワークロードを早い段階で判別できることは、
この構成を検討する価値の半分を占める。

| 期待 | 実際 |
|---|---|
| S3 の全機能が使える | 使えない。FSx for ONTAP の S3 Access Point では対応オペレーションが限られ、イベント通知・ライフサイクル・バージョニングは対象外 |
| 任意のオブジェクト名が使える | 使えない。S3 名は 1024 バイト、ファイル / ディレクトリ名は 255 文字まで。`part1/part2` と `part1/part2/part3` は NAS 上で同時に存在できない（[NAS データ要件](https://docs.netapp.com/us-en/ontap/s3-multiprotocol/nas-data-requirements-client-access-reference.html)） |
| オブジェクトストア並みにフラットな名前空間を扱える | 扱えない。スラッシュを含まない名前はすべてルートディレクトリに集まり、数が多いと性能問題になる。上記出典は、NAS フレンドリでない名前を多用するアプリにはオブジェクトストアのほうが適すると明記している |
| Cache 側でも S3 で読める | この構成では読めない。上記のとおり FlexCache duality と S3 Access Point の接続は別の機構であり、前者の対応状況は後者の根拠にならない |
| Cache 側に書けば速い | FlexCache は書き込みを扱えるが、この構成は Cache を読み取り用途とし、書き込みを Origin 側の S3 Access Point に集約する |
| S3 バケットと同じ料金体系になる | ならない。SSD 容量、キャパシティプール、SSD IOPS、スループットキャパシティ、バックアップに加えて、**S3 Access Point 経由のリクエストとデータ転送も課金される**（[FSx for ONTAP 料金](https://aws.amazon.com/fsx/netapp-ontap/pricing/)）。次元の対応は[FinOps の費用構造](reference/comparison/finops-s3-vs-s3ap.md) |
| どのプラットフォームでも同じ手順 | 同じではない。対応構成と最小バージョンが異なる（[移植性](portability.md)） |
| Cache 側でも Origin と同じ機能が使える | 使えない。**Snapshot・SnapRestore・クローン・SnapMirror・quota は Cache 側では非対応**で、**Cache 自体は階層化もできない**（[対応可否表](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html)）。下の 2 点が設計に効く |
| 階層化で Cache を安く大きくできる | できない。**Cache 自体を階層化できない**ので容量はすべて性能層に載る |

### Cache 側は復旧単位にならない

**Cache 側で使えない機能が、この構成の復旧設計を決めている。**
[Supported and unsupported features for ONTAP FlexCache volumes](https://docs.netapp.com/us-en/ontap/flexcache/supported-unsupported-features-concept.html)
によれば、**Snapshot・SnapRestore・ボリュームクローン・tamperproof snapshot・SnapMirror
非同期は、いずれも Cache 側では非対応**である。行ごとの一覧は[対応状況](support-matrix.md)にある。

**したがって取れる設計は 1 つに絞られる。**

| 決めること | この構成での答え |
|---|---|
| Cache が壊れたときの復旧 | **Origin から再充填する。** Cache 側に復旧点を置く手段がない |
| バックアップの対象 | **Origin ボリュームのみ。** Cache をバックアップ対象に数えない |
| 改ざん防止の保持 | Origin 側でのみ検討する |
| テナント別の容量制御 | Origin 側の quota / qtree で行う。**Cache 側では設定できない** |

**これは制約であって欠陥ではない。** Cache は疎な読み取り用の複製で、真正のデータは Origin に
ある。**Cache を「もう 1 つのコピー」として数えると、保護されていないものを保護済みと数える
ことになる。**

### Cache の容量は階層化で下げられない

**FabricPool 階層化が有効な Origin に対して Cache を作ることはできる**（ONTAP 9.7 以降）。
**ただし Cache ボリューム自体は階層化できない**（同じ対応可否表）。

**つまり Cache の容量はすべて性能層に載る。** 容量を抑える仕組みは階層化ではなく、
**Cache が疎であること**だけである。
[サイジング指針](https://docs.netapp.com/us-en/ontap/flexcache/sizing-concept.html)は
**Origin の最低 10%** を best practice としており、これが見積りの土台になる。

**「Cache 側にも全量置いて、コールドは階層化で安くする」は成り立たない。**
見積りでこれを前提にすると、配布先の拠点数だけ性能層の容量が積み上がる。

## 代表ユースケース

「クラウドの S3 API で収集し、現場の NFS/SMB で利用する」——この構造を持つワークロードは
業種を問わず存在する。

| 業種 | 収集側 | 利用側 | 参考 |
|---|---|---|---|
| 自動車（AV/ADAS） | 走行ログ・センサーデータを S3 に集約 | HiL テストベンチで NFS 再生 | [Hybrid Cloud HiL](https://aws.amazon.com/blogs/industries/accelerating-hil-testing-for-av-adas-with-a-hybrid-cloud-approach-aws-and-netapp/) |
| 半導体（EDA） | 設計ジョブの入出力を S3 でステージ | NFS 上のツールチェーン（Synopsys、Cadence）で実行 | [EDA Scale with FSx for ONTAP](https://aws.amazon.com/cn/blogs/industries/eda-scale-with-fsx-for-netapp-ontap-and-ibm-lsf/) |
| メディア・VFX | レンダリング素材を S3 で集約 | 制作端末が SMB/NFS でマウント | [FlexCache: distributed product development](https://www.netapp.com/data-storage/what-is-flex-cache/) |
| 石油・ガス | 地震探査データを S3 にアップロード | 解釈ワークステーションで NFS マウント | [VDI for Subsurface O&G](https://docs.aws.amazon.com/solutions/deploying-vdi-for-subsurface-oil-and-gas-on-aws/index.html) |
| ライフサイエンス | ゲノムシーケンサー出力を S3 に格納 | HPC が NFS で処理 | シーケンサー → S3 → NFS の定型パイプライン |
| 製造・品質検査 | 検査カメラ画像を S3 で収集 | ライン端末が NFS で読み取り | 画像 → 判定 → アーカイブの流れ |
| リモートワーク | 中央データを S3 経由で更新 | リモート WorkSpaces が FlexCache でアクセス | [FlexCache in WorkSpaces](https://community.netapp.com/t5/Tech-ONTAP-Blogs/Accelerating-Remote-Work-Harnessing-FlexCache-in-AWS-WorkSpaces-for-Data/ba-p/451852) |
| IoT・エッジ | センサーデータを S3 にストリーム | 現場の解析装置が NFS で読み取り | 工場内ゲートウェイ → クラウド → 現場 |

共通する構造: 書き込み拠点は少数（多くは 1 つ）、読み取り拠点は複数。書き込みはバースト的、
読み取りは必要な範囲だけ。

表の EDA のツール名、メディア・VFX の参考リンク、ライフサイエンス・製造・IoT の一言の例は、2026-08-10 の
記事の表にあった記述です。これらの記述には、この構成での実測がなく、業種ごとの傾向を示す公開の出典も
付けていません。

### HiL テストの対応付け（詳細）

AV / ADAS 開発では、実車で記録した走行ログとセンサーデータを、実機の ECU を組み込んだ
テストベンチで再生して検証する。AWS と NetApp によるハイブリッドクラウドでの取り組みが
公開されている（[Accelerating HiL Testing for AV/ADAS with a Hybrid Cloud Approach](https://aws.amazon.com/blogs/industries/accelerating-hil-testing-for-av-adas-with-a-hybrid-cloud-approach-aws-and-netapp/)）。

以下の対応付けは本リポジトリによる整理であり、上記記事の主張ではない。
**記事は S3 Access Point と FlexCache を組み合わせるこの構成を提案しているわけではない。**

左の列は**この worked example が仮定する条件**である。すべての HiL 環境がこうだという主張ではない。
自分の環境で成り立つかは、左の列から順に確認してほしい。

| この worked example が仮定する条件 | この構成での受け方 |
|---|---|
| テストベンチが実機の ECU を含み、物理的にオンプレミスにあって移設できない | Cache ボリュームをベンチ側に置き、NFS / SMB でマウントする |
| 収集・前処理・カタログ化はクラウド側で回したい | S3 Access Point に `PutObject` する。**ただし「S3 に対応しているから動く」とは限らない。** 対象のアプリケーションまたは AWS サービスが、アクセスポイントの ARN または alias を扱えるか、必要なオペレーションが[対応表](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/access-points-for-fsxn-object-api-support.html)にあるかを個別に確認する |
| 再生に使うのが全データではなく、その試験に必要な一部である | FlexCache は読まれた範囲だけを取り込む疎なキャッシュで、全量複製しない |
| 同じデータセットを複数のベンチ・複数拠点で使う | 1 つの Origin から複数の Cache へファンアウトする。**ファンアウト数を増やしたときの挙動は未検証**（[検証状況](verification-status.md)） |
| 再生中は書き戻さず、結果を別の経路に出す | Cache を読み取り用途に限定する本リポジトリの基準構成と噛み合う。**書き戻しが要る場合は FlexCache の書き込みモードを検討する**ことになり、この worked example の外に出る |
| 拠点への全量転送を避けたい | 転送されるのは実際に読まれた範囲に限られる |

同型の構造を持つワークロードは HiL に限らない。計測データを収集して現場の解析装置に配る、
レンダリングの素材を収集して制作拠点に配る、検査画像を収集して読影端末に配る、といった
「収集はクラウド、利用は現場のファイルプロトコル」という形は共通である。

## 関連ドキュメント

| ドキュメント | 内容 |
|---|---|
| [最初に決めること](design-first-decisions.md) | Origin 作成前に決める必要がある項目 |
| [用語の整理](reference/glossary/object-access-on-ontap.md) | 「ファイルを S3 で見せる」機能の呼び名と実装元の違い |
| [S3 AP 設計ガイド](reference/limits/s3ap-design-guide.md) | 対応オペレーション、並行度設計、ディレクトリ設計、ボリューム設計、NFS 側探索戦略 |
| [サポート状況](support-matrix.md) | 収集層・配布層の対応状況と最小バージョン |
| [検証状況](verification-status.md) | 検証済みと未検証の区別 |
| [移植性](portability.md) | 収集層・配布層をプラットフォームごとに置き換える場合 |
| [代替案との比較](reference/comparison/alternatives.md) | 他の方式が向く条件・向かない条件 |
| [FinOps の費用構造](reference/comparison/finops-s3-vs-s3ap.md) | 課金次元の違い、構成別の試算、周辺ワークロードへの影響 |
| [選び方](reference/decision-trees/choosing-this-architecture.md) | この構成を採るかどうかの判断 |
| [PoC チェックリスト](poc-checklist.md) | 何をどの順に確かめるか |

---

<!-- lang-switcher:start -->
🌐 [日本語](architecture.md) | [English](../en/architecture.md) | [🏠 リポジトリトップ](../../README.md)
<!-- lang-switcher:end -->
