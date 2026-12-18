# 検証記録 — Google Cloud NetApp Volumes を Cache とする FlexCache のデータ経路（NFS・SMB・S3 Access Points）
<!-- lang-switcher:start -->
🌐 [日本語](flexcache-gcnv-data-path.md) | [English](../../en/verification/flexcache-gcnv-data-path.md) | [🏠 リポジトリトップ](../../../README.md)
<!-- lang-switcher:end -->

Amazon FSx for NetApp ONTAP（以降 FSx for ONTAP）を Origin、Google Cloud NetApp Volumes（GCNV）の ONTAP モードを Cache とする FlexCache で、AWS と Google Cloud の間を HA VPN でつないだ場合に、Origin への書き込みが Cache でいつ読めるようになるかを測った記録です。AWS のドキュメントが挙げる FlexCache の対応構成にこの組み合わせは含まれません。この記録は、実機で動いた範囲と、動かすために必要だった設定を残すためのものです。

FSx for ONTAP どうしの測定は[S3 Access Point の書き込みが Cache で見える時間](flexcache-s3ap-visibility.md)にあります。接続経路、クライアント、読み方が違うため、値は同じ表に並べず、リンクだけを張っています。

## 検証環境

| 項目 | 値 |
|---|---|
| 測定日 | 2026-12-17（1 回の実施） |
| Origin 側のリージョン | AWS ap-northeast-1 |
| Cache 側のリージョン | Google Cloud asia-northeast1 |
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

## 測定結果

条件: 64 B のファイル、並列度 1、n=30、単位は ms。「同一 VM」は書き込みと読み取りを 1 台のクライアント上の 1 つのクロックで測った値、「2 台」は書き込む側と待ち受ける側が別の VM で、時刻を突き合わせた値です。

| # | 書く側 → 読む側 | 読み方 | min | p50 | max | クロック |
|---|---|---|---|---|---|---|
| 1 | Origin の NFS で書く → Cache の NFS | 書いた直後から読み続ける | 21.3 | 21.7 | 23.6 | 同一 VM |
| 1c | 対照: Origin の NFS で書く → Origin の NFS | 同上 | 30.1 | 30.8 | 31.8 | 同一 VM |
| 2 | Cache の NFS で書く → Origin の NFS | 同上 | 33.7 | 34.5 | 49.6 | 同一 VM |
| 3 | S3 Access Points（UNIX の root）で PutObject → Cache の NFS | 先に待ち受けて読み続ける | 8.7 | 12.5 | 24.4 | 2 台 |
| 4 | Origin の SMB で書く → Cache の SMB | 書いた直後から読み続ける | 38.9 | 48.9 | 49.7 | 同一 VM |
| 4c | 対照: Origin の SMB で書く → Origin の SMB | 同上 | 15.5 | 15.9 | 17.0 | 同一 VM |
| 5 | Cache の SMB で書く → Origin の SMB | 同上 | 26.0 | 26.3 | 26.8 | 同一 VM |
| 6 | S3 Access Points（`WINDOWS` の識別情報、ワークグループのローカルユーザー、NTFS）で PutObject → Cache の SMB | 先に待ち受け、ディレクトリ一覧で名前を確かめる | 20 | 25 | 38 | 2 台 |

1 行目と 1c 行目の差は、Cache から読むほうが Origin から読むより短かったという観測です。理由は切り分けていません。

### SMB の読み方で変わる値

Cache の SMB を読む側の方法で、値が 1 桁変わりました。

| 待ち受けの方法 | p50 | 範囲 |
|---|---|---|
| まだ無いファイル名を open し続ける | 466〜548 ms | 29〜1,026 ms |
| 同じ方法で、Cache のマウントを `actimeo=0` にした | 328 ms | 広がりは変わらず |
| `os.listdir()` で名前が出るのを確かめてから open する | 39 ms | 22〜49 ms |
| 同じ方法（`os.listdir()`）で、書く側を S3 Access Points（2 台）にした | 25 ms | 20〜38 ms |

p50 466〜548 ms の方法では、S3 Access Points 経由で書いた場合も、SMB で書いた対照でも同じ広がりでした（n=30）。約 1 秒に広がる分は、Cache での見え方の遅れではなく、存在しない名前を open し続ける読み方で出たものです。原因が cifs.ko のクライアント側か、ONTAP の CIFS サーバー側かは切り分けていません。この表の 39 ms と、上の表の 4 行目（p50 48.9 ms）は別々の測定で得た値で、同じ条件の再測定ではありません。

### 2 台のクロック

3 行目と 6 行目は 2 台の VM の時刻を突き合わせています。両方とも chrony で NTP に同期しており、自分の NTP 源との差は 1 ms 未満と表示されました。NTP の誤差そのものは測っていないため、数 ms の誤差を見込んでください。

## 再構築の手順で分かったこと

ピアリングを作り直す過程で分かった、動作と設定の事実です。

| # | 分かったこと |
|---|---|
| 1 | 順序は、プライベート サービス アクセス（範囲は /20）→ ストレージ プール（ONTAP モード）→ HA VPN（ゲートウェイ、ピア ゲートウェイ、Cloud Router、トンネル 4 本、BGP）→ Cloud Router のカスタム アドバタイズにプライベート サービス アクセスの範囲を追加 → ピアリング |
| 2 | クラスタピアのパスフレーズは AWS が発行する値ではない。AWS には Secrets Manager のシークレットの ARN（`PassphraseSecretArn`）を渡し、同じ値を Google の Secret Manager にも置いた。GCNV 側の `-generate-passphrase` は 1 時間で失効し、値が画面に出るため採らなかった |
| 3 | GCNV 側のクラスタピアは、CLI プロキシの `cluster peer create` が対話入力を要するため使えず、ONTAP REST（Google のプロキシ API）で作った。REST の本文は `{"body": {...}}` で包み、応答も `body` で包まれて返る。`fields=` に ONTAP のパスを渡すと 400 になる |
| 4 | AWS 側の SVM ピアの API の State は、作成後しばらく INITIATED だった。その間も ONTAP（FSx for ONTAP の REST と、GCNV の `vserver peer show`）では peered だった。同日の後に、FSx for ONTAP のコンソールでは PEERED と表示された。INITIATED から PEERED に変わるまでの時間は測っていない（1 回観測） |
| 5 | GCNV 側の Cache（FlexCache）の最小サイズは 100 GB。20 GB ではジョブが失敗し、エラーに最小値が出る。失敗したボリューム名は 180 秒間は再利用できない |
| 6 | GCNV の SVM の既定のエクスポートポリシーはルールが 0 件。NFS で読むには、クライアントの範囲を許可するルールを足す |
| 7 | NAS 用の LIF は、名前が `ilbnas` のもの。名前が `san` の LIF に NFS でマウントすると、応答が返らずに止まる |
| 8 | ICMP は、AWS 側のセキュリティグループと GCNV 側の双方で通らず、往復時間そのものは取れていない |
| 9 | Origin 側の atime 更新の無効化は GCNV のドキュメントが要求している。今回の Origin は元から無効だった。新しい NTFS ボリュームには `volume modify -atime-update false` を足した |
| 10 | Cache への書き込みは write-around（Origin に転送されて確定）で動いた |
| 11 | GCNV の ONTAP モードで、workgroup モードの CIFS サーバー、ローカルユーザー、共有を REST プロキシ経由で作れた。1 つの SVM に作れる CIFS サーバーは 1 つで、2 つ目は ONTAP のエラーになった。FSx for ONTAP 側の REST でローカルユーザーを扱うパスは `/api/protocols/cifs/local-users` |
| 12 | NTFS の Origin の Cache は、セキュリティスタイルが `ntfs` になった（GCNV を Cache、FSx for ONTAP を Origin とする組み合わせで 1 回観測）。FSx for ONTAP どうしの観測は[継承の検証記録](flexcache-security-style-inheritance.md)にある |
| 13 | SMB は、Origin と Cache のそれぞれで、workgroup のローカルユーザーの NTLM により、Active Directory なしでマウントできた。FSx for ONTAP 側の S3 Access Points は、`WINDOWS` の識別情報（ワークグループのローカルユーザー）で作成でき、NTFS ボリュームに PutObject できた |
| 14 | GCNV の `gcloud netapp storage-pools execute` は、`--location` にゾーンを渡す。リージョンを渡すと 0 件になる |

## 読み取れること

- 今回の経路（HA VPN 越し、同一リージョン内の AWS と Google Cloud）で、Origin への書き込みが Cache で、NFS と SMB のどちらでも数十 ms で見えました
- S3 Access Points で書いたオブジェクトも、UNIX と `WINDOWS` の両方の識別情報で、Cache のファイルとして同程度の時間で見えました（NFS で p50 12.5 ms、SMB で p50 25 ms）
- Cache 側への書き込みは Origin に転送され、Origin の NFS と SMB で数十 ms で読めました
- SMB の読み取りでは、待ち受けの方法で p50 が 25〜548 ms の範囲で変わりました。SMB の値を引用するときは、読み方を併記してください

## 読み取れないこと

| 問い | この測定では答えられない理由 |
|---|---|
| 往復時間の内訳 | ICMP が通らず、往復時間そのものを取れていません |
| 遠隔拠点やより高い遅延での値 | 同一リージョン内の AWS と Google Cloud の組での 1 回の測定です |
| 並列度を上げたとき、大きなファイルのとき、スループット | 並列度 1、64 B のファイルです。[Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) で追跡している問いは、今回の実施では扱っていません |
| `actimeo` を既定値にした NFS | NFS は `actimeo=0` だけです。[Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254) で追跡している問いは、今回の実施では扱っていません。SMB では `actimeo=0` にしても広がりが変わりませんでした |
| Cache 側の FPolicy・監査 | 今回の範囲外です。[Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) で追跡しています |
| Active Directory 参加の SMB | workgroup のローカルユーザーの NTLM だけです |
| 他のリージョン、GCNV を Origin にする向き、SnapMirror | 今回の範囲外です |
| 2 つの測定を比べたときの差 | クロックと読み方が行ごとに違います。比べるときは、表のクロックと読み方の列を確かめてください |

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
