# 検証記録 — Google Cloud NetApp Volumes を Cache とする FlexCache のデータ経路（NFS・SMB・S3 Access Points）
<!-- lang-switcher:start -->
🌐 [日本語](flexcache-gcnv-data-path.md) | [English](../../en/verification/flexcache-gcnv-data-path.md) | [🏠 リポジトリトップ](../../../README.md)
<!-- lang-switcher:end -->

Amazon FSx for NetApp ONTAP（以降 FSx for ONTAP）を Origin、Google Cloud NetApp Volumes（GCNV）の ONTAP モードを Cache とする FlexCache を、AWS と Google Cloud の間の HA VPN 越しに組み、Origin への書き込みが Cache でいつ読めるようになるかを測った記録です。FlexCache は、遠隔のボリューム（Origin）のデータを、手元のボリューム（Cache）にキャッシュする ONTAP の機能です。p50 は、30 回の測定値を小さい順に並べた中央の値です。AWS のドキュメントが挙げる FlexCache の対応構成に、この組み合わせは含まれません。AWS と Google Cloud をまたぐ FlexCache を検討している人に向けて、実機で動いた範囲と、動かすために必要だった設定を残します。

FSx for ONTAP どうしの測定は[S3 Access Point の書き込みが Cache で見える時間](flexcache-s3ap-visibility.md)にあります。接続経路、クライアント、読み方が違うため、値は同じ表に並べず、リンクだけを張っています。

## 結論

次の値は、AWS ap-northeast-1 の FSx for ONTAP（Origin）と Google Cloud asia-northeast1 の GCNV（Cache）を HA VPN でつないだ、1 回の測定（2026-12-17、64 B、並列度 1、n=30）のものです。一般化しません。

| 知りたいこと | 答え |
|---|---|
| Origin への書き込みが Cache で読めるまでの時間 | Origin への書き込みが Cache で、NFS と SMB のどちらでも数十 ms で見えました（NFS で p50 21.7 ms、SMB で p50 48.9 ms。行 1、行 4） |
| S3 Access Points で書いたオブジェクトが Cache で見えるまでの時間 | Cache の NFS で p50 12.5 ms（UNIX の root）、Cache の SMB で p50 25 ms（`WINDOWS` の識別情報）（行 3、行 6） |
| Cache に書いたときに、Origin で読めるまでの時間 | Origin に転送され、Origin の NFS で p50 34.5 ms、SMB で p50 26.3 ms で読めた（行 2、行 5） |
| SMB の値を引用するとき | Cache の SMB を読む方法で、p50 は 25〜548 ms の範囲で変わる。読み方を併記する |
| この構成を組むとき | 順序と前提は「設計時の考慮事項」、つまずいた点は「つまずきと回避」 |
| ここに書いていない条件の値 | 「測定していないこと」の表のとおり、この測定では答えられない |

## 設計時の考慮事項

この構成を組むときに、先に決めておく項目です。測定で確かめた項目と、GCNV のドキュメントの記述に基づく項目があり、後者は行の中に出典を書きました。

### 構築の順序と前提

| 項目 | 内容 |
|---|---|
| 構築の順序（ピアリングは最後） | プライベート サービス アクセス（範囲は /20）→ ストレージ プール（ONTAP モード）→ HA VPN（ゲートウェイ、ピア ゲートウェイ、Cloud Router、トンネル 4 本、BGP）→ Cloud Router のカスタム アドバタイズにプライベート サービス アクセスの範囲を追加 → ピアリング |
| クラスタピアのパスフレーズ | AWS が発行する値ではない。AWS 側には Secrets Manager のシークレットの ARN（`PassphraseSecretArn`）で渡し、同じ値を Google の Secret Manager にも置いた。GCNV 側の `-generate-passphrase` は 1 時間で失効し、値が画面に出るため採らなかった |
| AWS 側のピアの作成手段 | AWS 側のクラスタピアと SVM ピアは、AWS の API（`create-cluster-peer` と `create-storage-virtual-machine-peer`）で作成でき、GCNV と組めた。ONTAP の CLI では作っていない。コンソールと CloudFormation での作成は試していない。ONTAP REST は、認証のないピアを許可する設定の変更と、削除前の確認にだけ使った |
| GCNV 側のピアの作成手段 | ONTAP REST（Google のプロキシ API）で作成する。理由は「つまずきと回避」の `cluster peer create` の行 |
| Cache（FlexCache）の最小サイズ | GCNV 側で 100 GB。これを下回るとジョブが失敗し、エラーに最小値が出る |
| Origin の atime 更新 | GCNV のドキュメントが、Origin 側で無効にすることを要求している。元から無効だったのは UNIX ボリューム。新しい NTFS ボリュームでは、`volume modify -atime-update false` を実行して無効にした |
| GCNV の SVM のエクスポートポリシー | 既定ではルールが 0 件。NFS で読むには、クライアントの範囲を許可するルールを足す |
| SMB の構成 | GCNV の ONTAP モードで、workgroup モードの CIFS サーバー、ローカルユーザー、共有を、REST プロキシ経由で作れた。1 つの SVM に作れる CIFS サーバーは 1 つで、2 つ目は ONTAP のエラーになった。Origin と Cache のどちらも、workgroup のローカルユーザーの NTLM で、Active Directory なしでマウントできた |
| FSx for ONTAP 側の S3 Access Points | `WINDOWS` の識別情報（ワークグループのローカルユーザー）でアクセスポイントを作成でき、NTFS ボリュームに PutObject できた。FSx for ONTAP の REST でローカルユーザーを扱うパスは `/api/protocols/cifs/local-users` |
| Cache への書き込み | write-around（Origin に転送されて確定）で動いた |
| NTFS の Origin の Cache のセキュリティスタイル | `ntfs` になった（GCNV を Cache、FSx for ONTAP を Origin とする組み合わせで 1 回観測）。FSx for ONTAP どうしの観測は[継承の検証記録](flexcache-security-style-inheritance.md)にある |

## つまずきと回避

| 症状 | 原因 | 回避と確認したこと |
|---|---|---|
| GCNV 側で `cluster peer create` が CLI プロキシから使えない | `cluster peer create` が対話入力を要する | ONTAP REST（Google のプロキシ API）で作った |
| REST のプロキシが 400 を返す | `fields=` に ONTAP のパスを渡した | `fields=` に ONTAP のパスを渡さない。REST の本文は `{"body": {...}}` で包み、応答も `body` で包まれて返る |
| AWS の API で、SVM ピアの State が作成後しばらく INITIATED のまま | 確認していない | その間も、ONTAP（FSx for ONTAP の REST と、GCNV の `vserver peer show`）では peered だった。同日の後に、FSx for ONTAP のコンソールでは PEERED と表示された。INITIATED から PEERED に変わるまでの時間は測っていない（1 回観測） |
| Cache の作成ジョブが失敗した（20 GB） | 最小サイズ 100 GB を下回った | 100 GB 以上で作る。失敗したボリューム名は 180 秒間は再利用できないので、別の名前にするか待つ |
| 名前が `san` の LIF に NFS でマウントすると、応答が返らずに止まる | 確認していない | NAS 用の LIF は、名前が `ilbnas` のもの |
| `gcloud netapp storage-pools execute` が 0 件を返す | `--location` にリージョンを渡した | `--location` にゾーンを渡す |
| ping が、FSx for ONTAP の NFS 用 LIF と GCNV の NAS 用 LIF のどちらにも通らない（クライアント VM から 5 回、100% 損失） | FSx for ONTAP 側は、セキュリティグループが ICMP を許可していたのが GCNV のプライベート サービス アクセスの範囲だけで、VM の範囲を許可していなかった。GCNV 側の LIF が応答しない理由は確認していない | この測定では往復時間を取れなかった。FSx for ONTAP 側の LIF に通すには、セキュリティグループでクライアント VM の範囲にも ICMP を許可する。GCNV 側の LIF は、許可を足しても通るかを確認していない |

## 測定結果

### 測定条件

| 項目 | 値 |
|---|---|
| 測定日 | 2026-12-17（1 回の実施） |
| Origin 側のリージョン | AWS ap-northeast-1（東京） |
| Cache 側のリージョン | Google Cloud asia-northeast1（東京） |
| Origin | FSx for ONTAP、SINGLE_AZ_1、**ONTAP 9.18.1P6**。SVM に UNIX ボリュームと NTFS ボリュームを 1 本ずつ |
| Cache | GCNV のストレージ プール（Flex サービスレベル、Unified、ゾーナル、**ONTAP モード**、1,024 GiB）上の FlexCache ボリューム |
| 接続 | HA VPN（Google Cloud）と AWS の仮想プライベートゲートウェイ。トンネル 4 本（AWS の VPN 接続 2 本 × 2）、BGP。Cloud Router の ASN は 65010、AWS 側は 64526 |
| クライアント | Google Compute Engine の e2-small（Debian 12）、default VPC |
| マウント | NFSv3（`actimeo=0`）、SMB は cifs.ko の `vers=3.0,cache=none` |
| SMB の認証 | workgroup のローカルユーザーの NTLM（Active Directory なし） |
| オブジェクトサイズ | 64 B |
| 並列度 | 1 |
| 試行回数とタイムアウト | n=30、タイムアウト 0 件 |
| 測定対象 | Origin への書き込みが Cache で読めるまでの時間。逆向き（Cache への書き込みが Origin で読めるまで）も測った |

### 測定の値

条件: 64 B のファイル、並列度 1、n=30。「同一 VM」は書き込みと読み取りを 1 台のクライアント上の 1 つのクロックで測った値、「2 台」は書き込む側と待ち受ける側が別の VM で、時刻を突き合わせた値です。

| 行 | 書く側 → 読む側 | 読み方 | min（ms） | p50（ms） | max（ms） | クロック |
|---|---|---|---|---|---|---|
| 1 | Origin の NFS で書く → Cache の NFS | 書いた直後から読み続ける | 21.3 | 21.7 | 23.6 | 同一 VM |
| 1c | 対照: Origin の NFS で書く → Origin の NFS | 書いた直後から読み続ける | 30.1 | 30.8 | 31.8 | 同一 VM |
| 2 | Cache の NFS で書く → Origin の NFS | 書いた直後から読み続ける | 33.7 | 34.5 | 49.6 | 同一 VM |
| 3 | S3 Access Points（UNIX の root）で PutObject → Cache の NFS | 先に待ち受けて読み続ける | 8.7 | 12.5 | 24.4 | 2 台 |
| 4 | Origin の SMB で書く → Cache の SMB | 書いた直後から読み続ける | 38.9 | 48.9 | 49.7 | 同一 VM |
| 4c | 対照: Origin の SMB で書く → Origin の SMB | 書いた直後から読み続ける | 15.5 | 15.9 | 17.0 | 同一 VM |
| 5 | Cache の SMB で書く → Origin の SMB | 書いた直後から読み続ける | 26.0 | 26.3 | 26.8 | 同一 VM |
| 6 | S3 Access Points（`WINDOWS` の識別情報、ワークグループのローカルユーザー、NTFS）で PutObject → Cache の SMB | 先に待ち受け、ディレクトリ一覧で名前を確かめる | 20 | 25 | 38 | 2 台 |

行 1（Cache の NFS、p50 21.7 ms）と行 1c（Origin の NFS、p50 30.8 ms）の差は、Cache から読むほうが Origin から読むより短かったという観測です。理由は切り分けていません。

### SMB の読み方で変わる値

Cache の SMB を読む側の方法で、値が 12〜22 倍に変わりました。

| 待ち受けの方法 | p50（ms） | 範囲（ms） |
|---|---|---|
| まだ無いファイル名を open し続ける | 466〜548 | 29〜1,026 |
| まだ無いファイル名を open し続け、Cache のマウントを `actimeo=0` にした | 328 | 広がりは変わらず |
| `os.listdir()` で名前が出るのを確かめてから open する | 39 | 22〜49 |
| `os.listdir()` で名前が出るのを確かめてから open し、書く側を S3 Access Points（2 台）にした | 25 | 20〜38 |

p50 466〜548 ms の方法では、S3 Access Points 経由で書いた場合も、SMB で書いた対照でも同じ広がりでした（n=30）。約 1 秒に広がる分は、Cache での見え方の遅れではなく、存在しない名前を open し続ける読み方で出たものです。原因が cifs.ko のクライアント側か、ONTAP の CIFS サーバー側かは切り分けていません。

この表の 39 ms と、「測定の値」の表の行 4（p50 48.9 ms）は、別々の測定回で得た値で、同じ条件の再測定ではありません。行 4 は書き終えてから読み始める方法で、39 ms は先に待ち受け、ディレクトリ一覧に名前が出るのを確かめてから読む方法です。

### 2 台のクロック

行 3 と行 6 は、2 台の VM の時刻を突き合わせた値です。両方とも chrony で NTP に同期しており、自分の NTP 源との差は 1 ms 未満と表示されました。NTP の誤差そのものは測っていないため、数 ms の誤差を見込んでください。クロックの列が違う行どうし（同一 VM の行と 2 台の行）を比べるときは、この誤差と、読み方の列の違いを確かめてください。

## 測定していないこと

| 問い | 理由の分類 | 備考 |
|---|---|---|
| 往復時間の内訳 | 技術的に難しい | ICMP が通らず、往復時間そのものを取れていません。原因は「つまずきと回避」の ping の行 |
| 遠隔拠点やより高い遅延での値 | 範囲外 | AWS と Google Cloud がどちらも東京の組での、1 回の測定です |
| 並列度を上げたとき、大きなファイルのとき、スループット | 範囲外 | 並列度 1、64 B のファイルです。スループットは [Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) で追跡しています |
| `actimeo` を既定値にした NFS | 範囲外 | NFS は `actimeo=0` だけです。[Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254) で追跡しています。SMB では `actimeo=0` にしても広がりが変わりませんでした |
| Cache 側の FPolicy・監査 | 範囲外 | [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) で追跡しています |
| Active Directory 参加の SMB | 範囲外 | workgroup のローカルユーザーの NTLM だけです |
| コンソールと CloudFormation での、AWS 側のクラスタピアと SVM ピアの作成 | 範囲外 | AWS の API での作成だけを実施しました |
| 他のリージョン、GCNV を Origin にする向き、SnapMirror | 範囲外 | |

## 関連ドキュメント

| ドキュメント | 内容 |
|---|---|
| [S3 Access Point の書き込みが Cache で見える時間](flexcache-s3ap-visibility.md) | FSx for ONTAP どうし、VPC ピアリング、同一サブネットのクライアントでの測定 |
| [継承の検証記録](flexcache-security-style-inheritance.md) | Cache 作成時のセキュリティスタイルの継承（FSx for ONTAP どうし） |
| [全方向比較](cross-protocol-directions.md) | S3 / NFS / SMB の書き込みと読み取りの全方向 |
| [検証状況](../verification-status.md) | 主張ごとの段階 |
| [他クラウドとの接続経路](../multi-cloud-connectivity.md) | AWS と他クラウドの間の経路 |

---

<!-- lang-switcher:start -->
🌐 [日本語](flexcache-gcnv-data-path.md) | [English](../../en/verification/flexcache-gcnv-data-path.md) | [🏠 リポジトリトップ](../../../README.md)
<!-- lang-switcher:end -->
