# 検証記録 — Google Cloud NetApp Volumes を Cache とする FlexCache のデータ経路（NFS・SMB・S3 Access Points）

<!-- lang-switcher:start -->
🌐 [日本語](flexcache-gcnv-data-path.md) | [English](../../en/verification/flexcache-gcnv-data-path.md) | [🏠 リポジトリトップ](../../../README.md)
<!-- lang-switcher:end -->

Amazon FSx for NetApp ONTAP（以降 FSx for ONTAP）を Origin、Google Cloud NetApp Volumesの ONTAP モードを Cache とする FlexCache を、AWS と Google Cloud の間の HA VPN 越しに組み、Origin への書き込みが Cache でいつ読めるようになるかを測った記録です。あわせて、ピアの作成経路、Cache の write-back、SMB で待ち受けたときの値の広がりの原因、クライアントから各 LIF までの往復時間、認証ありのクラスタピア、NFS の読み取りの RPC の内訳、Google Cloud NetApp Volumes を Origin とする向き、Active Directory 参加の SMB、SMB の遅延の発生箇所、多数の小さいファイルの読み取りも測りました。FlexCache は、遠隔のボリューム（Origin）のデータを、手元のボリューム（Cache）にキャッシュする ONTAP の機能です。p50 は、30 回の測定値を小さい順に並べた中央の値です。LIF は、SVM がクライアントに見せるネットワーク上の接続先（IP アドレスを持つ論理インターフェース）です。fsync は、書いたデータをストレージへ確定させる OS の呼び出しです。SVM は ONTAP のストレージ仮想マシン、クラスタピアと SVM ピアは、2 つの ONTAP クラスタと 2 つの SVM の間の接続関係です。write-around は Cache への書き込みを Origin に転送して確定させる既定の動作、write-back は Cache で先に受け付ける動作です。cifs.ko は Linux カーネルの SMB クライアントです。RPC は、NFS のクライアントとサーバーのあいだの 1 回の要求と応答です。サーバー側の遅延（server-side latency）は、SMB2 の要求を送ってから応答を受け取るまでの時間のうち、クライアント内部の待ちを除いたもので、ネットワークの往復とサーバーの処理を含みます。クライアント側の遅延（client-side latency）は、応答を受け取ってから次の要求を出すまでの、クライアント内部の待ちです。AWS のドキュメントが挙げる FlexCache の対応構成に、この組み合わせは含まれません。AWS と Google Cloud をまたぐ FlexCache を検討している人に向けて、実機で動いた範囲と、動かすために必要だった設定を残します。

FSx for ONTAP どうしの測定は[S3 Access Point の書き込みが Cache で見える時間](flexcache-s3ap-visibility.md)にあります。接続経路、クライアント、読み方が違うため、値は同じ表に並べず、リンクだけを張っています。

## 結論

次の値は、AWS ap-northeast-1 の FSx for ONTAP（Origin）と Google Cloud asia-northeast1 の Google Cloud NetApp Volumes（Cache）を HA VPN でつないだ構成の値です。「Google Cloud NetApp Volumes を Origin とする向き」の行だけは、Origin と Cache を入れ替えています。各値は、3 つの測定日（2026-12-17、12-18、12-19）のどれかの 1 回の実施で観測しました。特に断らない限り、64 B のファイル、並列度 1、n=30 です。多数の小さいファイルの読み取りだけは、4 KiB のファイル 10,000 個を、並列度 1、8、32 で読みました。測定日と ONTAP のバージョンは「測定条件」の表に分けて書きました。日付はすべて日本時間です。一般化しません。

| 知りたいこと | 答え |
|---|---|
| Origin への書き込みが Cache で読めるまでの時間 | Origin への書き込みが Cache で、NFS と SMB のどちらでも数十 ms で見えました（NFS で p50 21.7 ms、SMB で p50 48.9 ms。「測定の値」の行 1 と行 4。2026-12-17） |
| S3 Access Points で書いたオブジェクトが Cache で見えるまでの時間 | Cache の NFS で p50 12.5 ms（UNIX の root）、Cache の SMB で p50 25 ms（`WINDOWS` の識別情報）（「測定の値」の行 3 と行 6。2026-12-17） |
| Cache に書いたときに、Origin で読めるまでの時間 | Origin に転送され、Origin の NFS で p50 34.5 ms、SMB で p50 26.3 ms で読めた（「測定の値」の行 2 と行 5。2026-12-17） |
| SMB の値を引用するとき | 読み方で p50 が変わる。2026-12-17 は 25〜548 ms、2026-12-18 は 37〜532 ms、2026-12-19 は 38.0〜550.8 ms（Cache）。読み方を併記する |
| SMB で約 1 秒に広がる原因 | Linux の SMB クライアント（cifs.ko）が、存在しない名前を 1 秒ごとにしか確認し直さないことで説明できる。パケットでは、存在しない名前への要求を送ってから応答を受け取るまでのサーバー側の遅延（server-side latency。ネットワークの往復と ONTAP の処理を含む）は p50 0.39 ms、応答を受け取ってから次の要求を出すまでのクライアント内部の待ち、つまりクライアント側の遅延（client-side latency）は p50 1,003 ms だった（Cache、n=30、2026-12-19）。マウントオプションを変えても変わらなかった（2026-12-18） |
| Cache を write-back にすると書き込みは短くなるか | 短くならなかった（64 B の新しいファイルを 1 つずつ書く条件）。fsync が返るまでの p50 は 9.18 ms（write-back）と 4.56 ms（write-around）（2026-12-18） |
| AWS 側のピアの作成経路 | AWS の API、コンソール、CloudFormation のどれでも作れ、Google Cloud NetApp Volumes と組めた。SVM ピアは Google Cloud NetApp Volumes 側の承認が要った。違いは「ピアの作成経路の比較」（2026-12-18） |
| 認証なしのクラスタピア | 作れたのは ONTAP の CLI だけ。AWS の API と CloudFormation は、`PassphraseSecretArn` を省くと失敗した。戻す順序は「認証なしのクラスタピアと認証必須への戻し方」（日本時間 2026-12-19 の 0 時台。UTC では 12-18） |
| クライアントから LIF までの往復時間 | FSx for ONTAP の NFS 用 LIF への ping は平均 3.95 ms。Google Cloud NetApp Volumes の NAS 用 LIF は ICMP に応答しなかった（2026-12-18） |
| 認証ありのクラスタピア | AWS の API、コンソール、CloudFormation のどれでも作れた。Google Cloud NetApp Volumes 側は ONTAP REST では作れ、CLI プロキシの `cluster peer create` は約 2 秒で `Interrupted` になった。AWS の API が available を返すまでは、API の 1 回目が 4 分 22 秒、2 回目が 12 分 19 秒、コンソールが 9 分 37 秒。ONTAP 側は、3 回とも Google Cloud NetApp Volumes 側の作成の 8〜12 秒後の確認で Available / ok だった（各 1 回、2026-12-19） |
| NFS の読み取り 1 回の RPC の内訳 | Cache のコールドな読み取り 1 回は 9 RPC。応答時間の合計は p50 18.30 ms で、往復全体の p50 19.90 ms の大半を占める。LOOKUP が p50 8.44 ms、READ が p50 4.17 ms（64 B、並列度 1、n=30、`actimeo=0`、2026-12-19） |
| Google Cloud NetApp Volumes を Origin、FSx for ONTAP を Cache とする向き | Google Cloud NetApp Volumes の Origin への書き込みが FSx for ONTAP の Cache で読めるまで p50 49.5 ms（min 45.3、max 55.1。NFS、64 B、並列度 1、n=30、2026-12-19）。Cache に書いて Origin で読めるまでの p50 2.8 ms は、書き込みの完了後から測り始めた値で、Cache への書き込み自体の時間ではない |
| Active Directory 参加の SMB | FSx for ONTAP と Google Cloud NetApp Volumes の SVM を同じ AWS Managed Microsoft AD に参加させ、ドメインユーザーで NTLMv2 と Kerberos のどちらでも、Cache と Origin に SMB でマウントできた。約 1 秒の間隔は、認証方式が変わっても同じだった。存在しない名前を open し続ける方法の Cache の p50 は、workgroup が 501.0 ms、NTLMv2 が 550.8 ms、Kerberos が 490.8 ms（n=30、各 1 回、2026-12-19） |
| 多数の小さいファイルの読み取り | 4 KiB のファイル 10,000 個を 1 つずつ読む（並列度 1）と、コールドな Cache は 1 ファイルあたり p50 18.0〜18.4 ms（`actimeo=0` と既定の属性キャッシュ。プール 1,024 IOPS / 64 MiB/s）。並列度を上げた Cache の値は、Google Cloud NetApp Volumes のプールの性能設定で頭打ちになった条件があり、FlexCache 自体の上限ではない。プールを 8,192 IOPS / 128 MiB/s に引き上げた同じ手順では、`actimeo=0` のコールドな Cache は並列 8 で 292.5 files/s、並列 32 で 581.5 files/s（各 1 回、2026-12-19） |
| ユースケースごとに見る点 | 多数の小さいファイル、大きなファイル、書いてすぐ読む場合、遠隔拠点の 4 つを「ユースケース別に見る点」にまとめた。大きなファイルと遠隔拠点は測っておらず、条件だけを書いた |
| この構成を組むとき | 順序と前提は「設計時の考慮事項」、つまずいた点は「つまずきと回避」 |
| ここに書いていない条件の値 | 大きなファイルのスループット、遠隔拠点、他のリージョン、他のサービスレベルなどは、この測定では答えられない。「測定していないこと」の表を参照 |

## 設計時の考慮事項

この構成を組むときに、先に決めておく項目です。測定で確かめた項目と、AWS・Google Cloud NetApp Volumes・NetApp のドキュメントの記述に基づく項目があり、後者は行の中に出典を書きました。

### 構築の順序と前提

| 項目 | 内容 |
|---|---|
| 構築の順序（ピアリングは最後） | プライベート サービス アクセス（範囲は /20）→ ストレージ プール（ONTAP モード）→ HA VPN（ゲートウェイ、ピア ゲートウェイ、Cloud Router、トンネル 4 本、BGP）→ Cloud Router のカスタム アドバタイズにプライベート サービス アクセスの範囲を追加 → ピアリング |
| クラスタピアのパスフレーズ | AWS が発行する値ではない。AWS 側には Secrets Manager のシークレットの ARN（`PassphraseSecretArn`）で渡し、同じ値を Google の Secret Manager にも置いた。Google Cloud NetApp Volumes 側の `-generate-passphrase` は 1 時間で失効し、値が画面に出るため採らなかった |
| AWS 側のピアの作成手段 | AWS の API、コンソール、CloudFormation のどれでも作成でき、Google Cloud NetApp Volumes と組めた。どの経路でも、ONTAP の CLI では作っていない。経路ごとの違いは次の節。ONTAP REST は、認証のないピアを許可する設定の変更と、削除前の確認にだけ使った |
| Google Cloud NetApp Volumes 側のピアの作成手段 | ONTAP REST（Google のプロキシ API）で作成する。理由は「つまずきと回避」の `cluster peer create` の行 |
| Cache（FlexCache）の最小サイズ | Google Cloud NetApp Volumes 側で 100 GB。これを下回るとジョブが失敗し、エラーに最小値が出る |
| Origin の atime 更新 | Google Cloud NetApp Volumes のドキュメントが、Origin 側で無効にすることを要求している。元から無効だったのは UNIX ボリューム。新しい NTFS ボリュームでは、`volume modify -atime-update false` を実行して無効にした |
| Google Cloud NetApp Volumes の SVM のエクスポートポリシー | 既定ではルールが 0 件。NFS で読むには、クライアントの範囲を許可するルールを足す |
| SMB の構成 | Google Cloud NetApp Volumes の ONTAP モードで、workgroup モードの CIFS サーバー、ローカルユーザー、共有を、REST プロキシ経由で作れた。1 つの SVM に作れる CIFS サーバーは 1 つで、2 つ目は ONTAP のエラーになった。Origin と Cache のどちらも、workgroup のローカルユーザーの NTLM で、Active Directory なしでマウントできた |
| FSx for ONTAP 側の S3 Access Points | `WINDOWS` の識別情報（ワークグループのローカルユーザー）でアクセスポイントを作成でき、NTFS ボリュームに PutObject できた。FSx for ONTAP の REST でローカルユーザーを扱うパスは `/api/protocols/cifs/local-users` |
| Cache への書き込み | 既定では write-around（Origin に転送されて確定）で動いた。write-back にする要件は「write-back の要件と作り方」 |
| NTFS の Origin の Cache のセキュリティスタイル | `ntfs` になった（Google Cloud NetApp Volumes を Cache、FSx for ONTAP を Origin とする組み合わせで 1 回観測）。FSx for ONTAP どうしの観測は[継承の検証記録](flexcache-security-style-inheritance.md)にある |

### ピアの作成経路の比較

AWS 側のクラスタピアと SVM ピアを、AWS の API、コンソール、CloudFormation の 3 つの経路でそれぞれ 1 回作りました（2026-12-18、`AllowedSvmMode` は `ALL`、`PassphraseSecretArn` あり）。入力項目の必須は AWS のドキュメントの記述（2026-12-18 に全文を読んだ）で、そのほかは観測です。所要時間は「測定結果」の「ピアの所要時間」にあります。

| 項目 | AWS の API | コンソール | CloudFormation |
|---|---|---|---|
| クラスタピアの入力項目 | `FileSystemId`、`PeerAddresses`、`AllowedSvmMode`、`PassphraseSecretArn`。API リファレンスでは `AllowedSvmMode` と `PassphraseSecretArn` を含む | ローカルのファイルシステム、クラスター間 IP、パスフレーズのシークレット ARN の 3 つ。`AllowedSvmMode` の欄はなく、作成後の値は `ALL` | `AWS::FSx::ClusterPeer` は `AllowedSvmMode` が必須、`PassphraseSecretArn` が任意とリファレンスに読める |
| SVM ピアの入力項目 | `StorageVirtualMachineId`、`PeerSvmName`、`Applications` | ローカルのファイルシステムと SVM、ピアの SVM 名、アプリケーション（1 つ以上）。ピアのクラスター名の欄もある | `StorageVirtualMachineId`、`PeerSvmName`、`Applications` |
| 順序を間違えたときの失敗 | SVM ピアを作る前にクラスタピアが無いと、BadRequest が同期で返る | 入力不足は項目ごとのメッセージ。作成後の失敗は赤いフラッシュだけが出て、理由は describe で見る | Google Cloud NetApp Volumes 側のクラスタピアを作らずにデプロイした 1 回目は、SvmPeer が CREATE_FAILED（`(no access)`）になりロールバックした。Google Cloud NetApp Volumes 側を先に作った 2 回目は 52 秒で成功した |
| 削除 | AWS 側で SVM ピアを消すと、Google Cloud NetApp Volumes 側の SVM ピアも消える。Google Cloud NetApp Volumes 側のクラスタピアは残り、REST で消す必要がある | コンソールでは削除していない | スタックを削除すると、FSx for ONTAP 側の SVM ピアとクラスタピアの両方が消える。Google Cloud NetApp Volumes 側のクラスタピアは残り、REST で消す必要がある（API で消したときと同じ） |
| テンプレートの検査 | 該当なし | 該当なし | cfn-lint 1.56.2 は `AWS::FSx::ClusterPeer` を収録しておらず E3006 を返す。`aws cloudformation validate-template` は通る |

AWS のユーザーガイドは、「全 SVM を許可していれば、SVM ピアは承認なしで有効になる」と書いています。FSx for ONTAP 側から作ったときは、どの経路でも Google Cloud NetApp Volumes 側の承認が要りました。

### `AllowedSvmMode` の動作

取りうる値は `ALL`、`NONE`、`SPECIFIED` です。`SPECIFIED` は `AllowedSvmIds` が必須です（API リファレンスで確認）。クラスタピアの describe は、どの値でも `AllowedSvmMode` を返しました。次の表は、値ごとに SVM ピアを 1 回ずつ作った結果です（2026-12-18）。

| `AllowedSvmMode` | FSx for ONTAP 側から AWS の API で作る SVM ピア | Google Cloud NetApp Volumes 側から ONTAP で作る SVM ピア |
|---|---|---|
| `ALL` | 作成できた | 約 10 秒で peered（承認なし） |
| `SPECIFIED`（FSx for ONTAP の SVM を含む） | 作成できた | 約 7 秒で peered（承認なし） |
| `NONE` | 作成できた | Google Cloud NetApp Volumes 側が initiated、FSx for ONTAP 側が pending のまま。拒否のエラー文は出なかった |
| `SPECIFIED`（FSx for ONTAP の SVM を含まない） | 作成できた | Google Cloud NetApp Volumes 側が initiated、FSx for ONTAP 側が pending のまま。拒否のエラー文は出なかった |

`AllowedSvmMode` が決めるのは、相手側の ONTAP から作る SVM ピアの要求を、承認の手順なしで受け入れるかどうかです。FSx for ONTAP 側から AWS の API で作る要求には影響しませんでした。

### 認証ありのクラスタピアの作成

AWS の API、コンソール、CloudFormation のそれぞれで、認証ありのクラスタピアを作りました（2026-12-19）。いずれも `is-unauthenticated-access-permitted` は、FSx for ONTAP 側と Google Cloud NetApp Volumes 側の両方で false のままです。所要時間は「測定結果」の「認証ありのクラスタピアと SVM ピアの所要時間」にあります。

| 項目 | 内容 |
|---|---|
| パスフレーズの用意 | AWS 側は、Secrets Manager のシークレットの ARN（`PassphraseSecretArn`）を渡す。パスフレーズは AWS が発行する値ではない。24 文字の乱数をシークレットに保存し、Google Cloud NetApp Volumes 側には同じ値を入力した。同じパスフレーズを使えば、認証ありのピアを作れた |
| シークレットのリソースポリシー | 測定時のシークレットには、`fsx.amazonaws.com` に `secretsmanager:GetSecretValue` を許可し、条件に `aws:SourceAccount` を付けたポリシーがあった。コンソールの作成画面にも、同じ趣旨のポリシーの追加を求める文言が出る。ポリシーが無いときに、API や CloudFormation の作成が失敗するか、どのエラーになるかは試していない |
| Google Cloud NetApp Volumes 側の作成 | CLI プロキシの `gcloud netapp storage-pools execute` で `cluster peer create` を実行すると、約 2 秒後に `ERROR: (gcloud.netapp.storage-pools.execute) Interrupted` で終わった。標準入力にパスフレーズを 2 回流しても同じだった。ONTAP REST（Google のプロキシ）の `POST` で cluster/peers に `authentication.passphrase` を含む本文を渡すと通り、応答に `authentication.expiry_time` が出た。作成後の `cluster peer show -instance` は、Authentication Status が Administrative `use-authentication`、Operational `ok`、Encryption Protocol が `tls-psk` |
| 同じ相手クラスターへのピア | 1 つのファイルシステムは、同じ相手クラスターに対してクラスタピアを 1 本しか持てない。ピアが 1 本ある状態で、同じ `PeerAddresses` の `AWS::FSx::ClusterPeer` を作ると、4 秒で CREATE_FAILED になった。エラー文は `Cluster peer '…' on file system '…' already peers with one or more of the requested PeerAddresses. A file system can have only one cluster peer to each remote cluster.`（ID と末尾のステータス表示は省略）。既存のピアは影響を受けなかった。CloudFormation でピアを作り直すときは、先に既存のピアを削除する |
| 記録に残る項目 | CloudTrail の `CreateClusterPeer` に残るのは `clientRequestToken`、`fileSystemId`、`peerClusterName`、`allowedSvmMode` だけで、`peerAddresses` と `passphraseSecretArn` は記録されない。describe の応答にも `PassphraseSecretArn` は含まれない（`AllowedSvmMode` は `ALL`、`PeerAddresses` は 2 つ、Lifecycle は CREATED） |
| SVM ピアの承認 | FSx for ONTAP 側から `create_storage_virtual_machine_peer`（Applications は SNAPMIRROR と FLEXCACHE）で作った SVM ピアは、Google Cloud NetApp Volumes 側で `vserver peer accept -vserver <GCNV の SVM> -peer-vserver <FSx for ONTAP の SVM>` を実行する必要があった |

### 認証なしのクラスタピアと認証必須への戻し方

`cluster peer policy` の `is-unauthenticated-access-permitted`（以下、ピア認証の設定）を true にしたときだけ、認証なしのクラスタピアを作れます。開始前は、FSx for ONTAP と Google Cloud NetApp Volumes のどちらも false（`is-unencrypted-access-permitted` は true）で、FSx for ONTAP のクラスタピアは 4 件あり、すべて認証ありでした。この節の測定は、日本時間の 2026-12-19 の 0 時台です（UTC では 12-18）。経路ごとの結果（各 1 回）は次のとおりです。

| 経路 | 認証なしのクラスタピアを作れるか |
|---|---|
| ONTAP の CLI（FSx for ONTAP は ONTAP REST、Google Cloud NetApp Volumes は CLI プロキシ）の `-no-authentication true` | 作れた。ピア認証の設定が false のときは拒否されるので、両側のピア認証の設定を true にする必要がある |
| AWS の API | `PassphraseSecretArn` を省くと、SDK（boto3）が送信前に `ParamValidationError` で拒否した。SDK の検証を切って送ると、サービスが `BadRequest: ... Member must not be null` を返した |
| CloudFormation | `PassphraseSecretArn` を省くと、4 秒で CREATE_FAILED（リファレンスは任意と読める） |
| Google Cloud NetApp Volumes の REST | 認証の項目を省くと、ONTAP がパスフレーズを自動生成する。`authentication.in_use=none` を指定すると 400 |

認証なしのピアは、AWS の API の `AuthenticationStatus` に State も InUse も無く、`AllowedSvmMode` は null になります。AWS の API に現れるまで 1〜2 分でした（1 回の観測）。

ピア認証の設定を false に戻す操作は、認証なしのクラスタピアが 1 つでも残る間は拒否されます。拒否の条件は、認証なしのクラスタピアが残っているかどうかだけでした。戻す順序は次の 4 段です（各段 1 回）。

1. Cache を削除する（unmount、offline、delete）。
2. AWS の API で SVM ピアを削除する（約 30 秒）。
3. AWS の API で、認証なしのクラスタピアを削除する（10 秒）。
4. FSx for ONTAP のピア認証の設定を false に戻す。ここで成功した。

1 と 2 の後は、まだ拒否されました。Google Cloud NetApp Volumes 側のピア認証の設定も、認証なしのピアが残る間は同じ文で拒否され、Google Cloud NetApp Volumes 側のピアを REST で削除すると false に戻せました。拒否文が示す別の道（`cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` でピアを認証ありに変える）は、実行していません。ピア認証の設定は、測定後に元の値（false）へ戻しました。

### write-back の要件と作り方

write-back にした Cache は、書き込みを Origin に確定する前に Cache で受け付けます。ONTAP のドキュメントの記述と、Google Cloud NetApp Volumes での作り方は次のとおりです。出典は、docs.netapp.com の FlexCache write-back の[概要](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-overview.html)、[有効化手順](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-writeback-enable-task.html)、[ガイドライン](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-guidelines.html)、[アーキテクチャ](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-architecture.html)、[前提条件](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-prerequisites.html)の 5 ページで、2026-12-18 と 2026-12-19 に全文を読みました（ページごとの日は記録していません）。

| 項目 | 内容 |
|---|---|
| 要件 | ONTAP 9.15.1 以降（概要）。advanced 権限が要る。作成時の `-is-writeback-enabled true`、または `volume flexcache config modify` で有効にする。削除するときは、先に無効にする（有効化手順） |
| バージョンの推奨 | 9.15.1 は本番の負荷には勧められていない。9.17.1P1 以降を、Origin と Cache の両方で推奨している（前提条件、ガイドライン） |
| 自動で write-around に戻る条件 | Origin ボリュームの空きが 20% 以下になると、write-around に自動で切り替わる（ガイドライン） |
| NFSv3 での反映 | 別の Cache からのアクセスがあったとき、またはファイルが 2 分以上アイドルのとき（最大 5 分）に Origin へ反映される（アーキテクチャ） |
| 切断時の扱い | write-back の Cache が排他ロックの委任（ファイル単位で Cache に渡す書き込みの権限）を持つファイルは、Cache が Origin から切断されると、どの拠点からも読み取りが止まる。長く切断されたとき、管理者が Origin でその委任を手動で取り消すと、切断した Cache の未反映データは失われる（アーキテクチャ）。 |
| Google Cloud NetApp Volumes の gcloud での作成 | `gcloud netapp volumes create ... --cache-parameters ... write-back-enabled=true` は、ONTAP モードのプールでは拒否された。エラーは `INVALID_ARGUMENT: cannot create volume in ONTAP Mode storage pool via the GCNV Create Volume API. Use the ONTAP Mode API ...` |
| Google Cloud NetApp Volumes の CLI プロキシでの作成 | `gcloud netapp storage-pools execute` で、コマンドの先頭に `set -privilege advanced;` と空白 1 つを付けると、`volume flexcache create ... -is-writeback-enabled true` が通った。作成は約 17 秒。Origin 側の設定は不要だった |

write-back の測定値は「測定結果」の「write-back の書き込み時間」にあります。

### Active Directory 参加の SMB の構成

FSx for ONTAP と Google Cloud NetApp Volumes の SVM を、同じ AWS Managed Microsoft AD に参加させました（2026-12-19）。測定値は「測定結果」の「Active Directory 参加の SMB の検出時間」にあります。VM から見えるのは VM の通信だけで、Google Cloud NetApp Volumes と AD の通信は見えません。AWS の VPC フローログは有効にしていません。

| 項目 | 内容 |
|---|---|
| AD | AWS Managed Microsoft AD（Standard）、ap-northeast-1、ドメイン `corp.gcnv-test.local`（NetBIOS `GCNVTEST`）。サブネットは別の AZ に 2 つ。作成要求は 14:51:24 で、15:20:07 の確認では Creating、15:26 以降の確認で Active だった（Active になった瞬間は記録していない） |
| AD のセキュリティグループ | 既定では、VPC の CIDR からの AD 用ポートだけが許可され、Google Cloud NetApp Volumes のプライベート サービス アクセスの範囲と VM のサブネットは含まれない。この 2 つの範囲から、TCP/UDP 53、88、389、464、UDP 123、TCP 135、445、636、3268-3269、49152-65535、ICMP（15 種類 × 2 範囲 = 30 ルール）を許可した。15 種類を一括で許可した状態でだけ確認していて、必須の最小の集合は確認していない |
| テスト用の AD ユーザー | Directory Service Data API（`aws ds-data create-user`）と `aws ds reset-user-password` で作成した。前提として `aws ds enable-directory-data-access` が要る（Disabled、Enabling、Enabled と変わり、約 10〜20 秒）。EC2 は使っていない |
| FSx for ONTAP 側 | 1 つの SVM に CIFS サーバーは 1 つだけ。workgroup の CIFS サーバーが先にあったので、共有、CIFS サーバーの順に削除してから、FSx for ONTAP の API `update-storage-virtual-machine` を 1 回実行した。ActiveDirectoryConfiguration には NetBiosName、DomainName、OrganizationalUnitDistinguishedName、UserName、DnsIps、FileSystemAdministratorsGroup（`Domain Admins`）を指定した。1 回で成功し、Lifecycle は CREATED、ONTAP REST で CIFS service が enabled、`ad_domain` が設定済みだった。NetBIOS 名は、AD の NetBIOS 名とは別の名前にした。共有は ONTAP REST で作り直した |
| Google Cloud NetApp Volumes 側 | この SVM には DNS の設定が無かった（workgroup のときは不要だった）。AD 参加の前に、ONTAP REST の `POST` で name-services/dns に、ドメインと AD の DNS サーバー 2 台を設定した。その後、`POST` で protocols/cifs/services に、名前と `ad_domain`（fqdn、user、password、organizational_unit）を渡して 1 回で成功した。`vserver cifs show` は Status up、Domain `GCNVTEST`。`vserver cifs domain discovered-servers show` に、AD の 2 台が MS-DC と MS-LDAP で出た |
| REST を使った理由 | `cluster peer create` が CLI プロキシで `Interrupted` になったため、パスワードを引数で渡せる REST（protocols/cifs/services）を選んだ。CLI プロキシでの `vserver cifs create` は実行していない。パスワードは、クリップボードから Cloud Shell の `read -rs` で渡し、履歴と画面には出していない |
| workgroup との違い | (1) Google Cloud NetApp Volumes 側は DNS の設定が前提になる。(2) AD のセキュリティグループに、Google Cloud NetApp Volumes のプライベート サービス アクセスの範囲からの許可が要る。(3) FSx for ONTAP 側は、CIFS サーバーの作成が REST ではなく FSx for ONTAP の API になる。(4) ローカルユーザーが不要になり、AD のユーザーで接続できる。(5) workgroup の CIFS サーバーを先に削除する必要がある |
| Kerberos の準備 | VM に `krb5-user` と `keyutils` を導入し、`/etc/krb5.conf` を手で作った（realm と KDC は AD の DNS と同じ 2 台）。Kerberos は IP アドレスでは使えず、サービス名（`cifs/<FQDN>`）が要る。AD の DNS には、FSx for ONTAP と Google Cloud NetApp Volumes の CIFS サーバー名の A レコードを置かなかったので、VM の `/etc/hosts` に FQDN を 2 行追加した。`kinit` は成功し、両方の SMB サーバーに `sec=krb5` でマウントできた。`klist` に、両サーバーの `cifs/<FQDN>` のサービスチケットが入った。ONTAP が AD 参加の時点で FQDN 形式の SPN を登録したと推定されるが、SPN の中身は確認していない |
| 撤去時の注意（FSx for ONTAP） | CIFS サーバーの削除（ONTAP REST の DELETE、本文に `ad_domain` の資格情報）は、1 回目が ONTAP のエラー 655637 で失敗した。AD への secure な DNS の動的更新が有効だったため。`dynamic_dns.use_secure` を false にしてから削除すると成功した。SVM の DNS 設定は別に削除した。AWS の `describe-storage-virtual-machines` の `ActiveDirectoryConfiguration` は、ONTAP 側の CIFS サーバーを削除した後も残った（ONTAP 側は CIFS 0 件）。`update-storage-virtual-machine` に、この設定を外す操作は見当たらなかった（API リファレンスの全文は確認していない） |
| 撤去時の注意（Google Cloud NetApp Volumes） | Cloud Shell の REST プロキシが DELETE の本文を渡さず、ジョブが 655525 で失敗した。パスワードを URL で渡す方法は 262202 で拒否された。CLI の `vserver cifs delete -skip-ad-account-delete true` で削除できた。この場合、コンピューターアカウントは AD に残るので、AD 側で別に削除する。CIFS サーバーを消したあとも、ローカルユーザー（workgroup のときに作ったもの、組み込みの Administrator）が SVM に残った。削除の順序は、共有、CIFS サーバーの順で、誤ると消せない |

### Google Cloud NetApp Volumes を Origin とする向きの作成

Google Cloud NetApp Volumes（ONTAP モード）を Origin、FSx for ONTAP を Cache とする FlexCache を作りました（2026-12-19）。

| 項目 | 内容 |
|---|---|
| Google Cloud NetApp Volumes 側の Origin ボリューム | CLI プロキシの `volume create -vserver … -volume … -aggregate aggr1 -size 100GB -junction-path … -security-style unix …` で作れた。`-aggregate` を付けないと、`One of the following parameters is required: -aggregate, -aggr-list, -auto-provision-as` で拒否された。失敗した名前は 180 秒間は再利用できない（`a volume named '…' already exists in this pool; … wait at least 180 seconds before reusing the name`） |
| FSx for ONTAP 側の Cache | ONTAP REST の `POST /api/storage/flexcache/flexcaches` で作れた（約 12 秒で online、flexgroup、tiering policy は none）。`aggregates` を省くと、`No suitable storage can be found for the specified requirements.Aggregates not matching FabricPool requirements: aggr1`（code 460770）で失敗した。`"aggregates":[{"name":"aggr1"}]` を足すと成功した。SVM ピアの applications に `flexcache` があれば、追加の設定は要らなかった |
| Google Cloud NetApp Volumes 側の export policy | 向きを逆にしても、Google Cloud NetApp Volumes 側の export policy に、クライアントの範囲を許可するルールが要る |

### 削除の順序

Cache、SVM ピア、クラスタピアは、この順に削除します（2026-12-18）。Cache が残ったまま SVM ピアを削除すると、AWS の API は要求を受理し、非同期に ONTAP のエラー 9896084 で拒否されます。SVM ピアが残ったままクラスタピアを削除すると、BadRequest が同期で返ります。

## つまずきと回避

| 症状 | 原因 | 回避と確認したこと |
|---|---|---|
| Google Cloud NetApp Volumes 側で `cluster peer create` が CLI プロキシから使えない | `cluster peer create` が対話入力を要する | ONTAP REST（Google のプロキシ API）で作った |
| REST のプロキシが 400 を返す | `fields=` に ONTAP のパスを渡した | `fields=` に ONTAP のパスを渡さない。REST の本文は `{"body": {...}}` で包み、応答も `body` で包まれて返る |
| AWS の API で、SVM ピアの State が作成後しばらく INITIATED のまま | 確認していない | その間も、ONTAP（FSx for ONTAP の REST と、Google Cloud NetApp Volumes の `vserver peer show`）では peered だった。FSx for ONTAP 側から作った SVM ピアは、Google Cloud NetApp Volumes 側の accept から約 6 秒で ONTAP 側が peered になり、AWS の API が PEERED を返したのは accept の約 13 分 40 秒後と約 10 分 54 秒後だった（各 1 回、10 秒間隔の確認、2026-12-19）。FSx for ONTAP のコンソールでは PEERED と表示された |
| ONTAP から作った SVM ピアが、AWS の describe に現れない | 確認していない | Google Cloud NetApp Volumes 側から ONTAP で作った SVM ピアは、観察時間が記録にある 2 条件（約 5 分、2 分 45 秒）で、AWS の describe に現れなかった。AWS 側の状態を確かめたいときは、AWS の API で作る |
| Cache の作成ジョブが失敗した（20 GB） | 最小サイズ 100 GB を下回った | 100 GB 以上で作る |
| 同じ名前の Cache を、削除や失敗の直後に作り直せない | 失敗した、または削除した直後の名前は 180 秒間は再利用できない | 別の名前にするか、180 秒待つ |
| write-back の Cache を作ると、`unable to parse command` になる | advanced 権限で実行していない | CLI プロキシのコマンドの先頭に `set -privilege advanced;` と空白 1 つを付ける |
| gcloud で write-back の Cache を作ると `INVALID_ARGUMENT` になる | ONTAP モードのプールには、Google Cloud NetApp Volumes の Create Volume API では作れない | CLI プロキシで作る（「write-back の要件と作り方」） |
| 認証なしのクラスタピアを作ると拒否される | `cluster peer policy` が認証なしのアクセスを許可していない。エラーは `Creation of an unauthenticated peering relationship is currently forbidden.` | 両側のピア認証の設定（`is-unauthenticated-access-permitted`）を true にする |
| ピア認証の設定を false に戻せない | 認証なしのクラスタピアが残っている。ONTAP エラー 4653209 の全文（文中の 2 つの改行は空白にして 1 行で書く）は `Cannot change the policy to require authenticated peering while any unauthenticated relationships exist. Command to list incompatible cluster peer relationships: cluster peer show -auth-status-admin no-authentication Command to authenticate a cluster peer relationship: cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` | 認証なしのクラスタピアを削除してから、ピア認証の設定を false に戻す。順序は「認証なしのクラスタピアと認証必須への戻し方」 |
| SMB で待ち受けると、p50 が約 500 ms、範囲が約 1 秒に広がる | cifs.ko が、存在しない名前を 1 秒ごとにしか確認し直さないことで説明できる。パケットでは、この間隔はクライアント側の遅延（client-side latency）に出た（「遅延の発生箇所」） | `os.listdir()` で名前が出るのを確かめてから open する。マウントオプションでは変わらない（「SMB の約 1 秒の広がりの原因」） |
| 名前が `san` の LIF に NFS でマウントすると、応答が返らずに止まる | 確認していない | NAS 用の LIF は、名前が `ilbnas` のもの |
| `gcloud netapp storage-pools execute` が 0 件を返す | `--location` にリージョンを渡した | `--location` にゾーンを渡す |
| ping が、FSx for ONTAP の NFS 用 LIF と Google Cloud NetApp Volumes の NAS 用 LIF のどちらにも通らない（クライアント VM から 5 回、100% 損失。2026-12-17） | FSx for ONTAP 側は、セキュリティグループが ICMP を許可していたのが Google Cloud NetApp Volumes のプライベート サービス アクセスの範囲だけで、VM の範囲を許可していなかった | セキュリティグループでクライアント VM の範囲にも ICMP を許可すると、FSx for ONTAP の LIF には通った（2026-12-18、100 回、損失 0%）。Google Cloud NetApp Volumes の NAS 用 LIF は、5 回とも応答せず、理由は確認していない。Google Cloud NetApp Volumes の LIF までの時間は、TCP 2049 の接続時間で測る |
| 同じ相手クラスターへの 2 本目のクラスタピアが CREATE_FAILED になる | 1 つのファイルシステムが、同じ相手クラスターに持てるクラスタピアは 1 本だけ（4 秒で失敗） | 既存のピアを先に削除する |
| ONTAP 側は Available / ok なのに、AWS の API のクラスタピアが available にならない | AWS の API の状態は、ONTAP 側が Available / ok になった後、Google Cloud NetApp Volumes 側の作成から 2 分 28 秒、8 分 30 秒、11 分 20 秒後（AWS 側の作成からは 4 分 22 秒、9 分 37 秒、12 分 19 秒後）に available になった（各 1 回）。原因は確認していない | 待ち時間は AWS の API の状態で見積もり、ONTAP 側の状態だけで判断しない |
| CloudFormation のスタックが CREATE_COMPLETE でも、ピアは接続できていない | `AWS::FSx::ClusterPeer` の CREATE_COMPLETE は 10 秒台で、相手側のピア作成や available を待たない | スタックの完了を、接続の完了と見なさない |
| CloudFormation で AWS 側の作成の約 2 秒後に Google Cloud NetApp Volumes 側を作ると、両側とも 10 分以上 unavailable / authentication pending のまま | 確認していない（1 回の観測、再現していない） | Google Cloud NetApp Volumes 側を削除して作り直すと、約 12 秒後に Available / ok になった |
| Google Cloud NetApp Volumes 側で Origin ボリュームを作ると拒否される | `-aggregate` が必須 | `-aggregate aggr1` を付ける。失敗した名前は 180 秒間は再利用できない |
| FSx for ONTAP 側で FlexCache を作ると、code 460770 で失敗する | `aggregates` を省いたため、FabricPool の要件に合う容量が見つからない | `"aggregates":[{"name":"aggr1"}]` を指定する |
| Google Cloud NetApp Volumes 側で AD 参加の CIFS サーバーを作る前に、ドメインの名前を引けない | この SVM に DNS の設定が無い | ONTAP REST で、ドメインと AD の DNS サーバーを設定してから作る |
| FSx for ONTAP 側の CIFS サーバーの削除が、ONTAP のエラー 655637 で失敗する | AD への secure な DNS の動的更新が有効 | `dynamic_dns.use_secure` を false にしてから削除する |
| Google Cloud NetApp Volumes 側の CIFS サーバーを REST の DELETE で削除できない（655525、262202） | Cloud Shell の REST プロキシが DELETE の本文を渡さない。パスワードを URL で渡す方法は拒否された | CLI の `vserver cifs delete -skip-ad-account-delete true` で削除する。AD のコンピューターアカウントは残るので、AD 側で別に削除する |
| Kerberos でマウントできない | Kerberos は IP アドレスでは使えず、サービス名 `cifs/<FQDN>` が要る | FQDN でマウントし、DNS の A レコードか、クライアントの `/etc/hosts` に FQDN を書く |
| ストレージ プールの IOPS とスループットを同時に大きく上げると失敗する | `unavailable: "The zone's resource pool is currently exhausted with specific constraints. Please try a different zone or resource configuration."`。8,192 IOPS と 512 MiB/s、4,096 IOPS と 256 MiB/s の同時指定が、約 80 秒後と約 110 秒後に失敗した。失敗後のプールは READY で、値は変わらなかった | IOPS を 2,048、4,096、8,192 と段階的に上げ、スループットは 128 MiB/s に据え置く指定は成功した |
| Cache の files/s が、並列度を上げても増えない | プールの IOPS の上限（1,024）に当たった可能性がある。RPC の数 ÷ 全体の時間が 1,030〜1,043 RPC/秒で頭打ちになった | 負荷の測定の前に、プールの `totalIops` と `totalThroughputMibps` を確認する |
| cfn-lint が `AWS::FSx::ClusterPeer` に E3006 を返す | cfn-lint 1.56.2 が、このリソースタイプを収録していない | `aws cloudformation validate-template` は通る |

## 測定結果

### 測定条件

| 項目 | 2026-12-17 | 2026-12-18 | 2026-12-19 |
|---|---|---|---|
| 対象の測定 | 「測定の値」の行 1〜6、「SMB の読み方で変わる値」 | 「往復時間」、「write-back の書き込み時間」、「SMB の約 1 秒の広がりの原因」、「ピアの所要時間」。認証なしのクラスタピアの測定は、日本時間で 2026-12-19 の 0 時台（UTC では 12-18） | 「認証ありのクラスタピアと SVM ピアの所要時間」、「NFS 読み取りの RPC の内訳」、「Google Cloud NetApp Volumes を Origin とする向きの書き込み時間」、「Active Directory 参加の SMB の検出時間」、「遅延の発生箇所」、「多数の小さいファイルの読み取り」、「プールの性能を引き上げた同じ読み取り」 |
| Origin 側のリージョン | AWS ap-northeast-1（東京） | 同じ | 同じ |
| Cache 側のリージョン | Google Cloud asia-northeast1（東京） | 同じ | 同じ |
| Origin の ONTAP | FSx for ONTAP、SINGLE_AZ_1、**ONTAP 9.18.1P6**。SVM に UNIX ボリュームと NTFS ボリュームを 1 本ずつ | FSx for ONTAP、SINGLE_AZ_1、**ONTAP 9.19.1P4D3** | FSx for ONTAP、SINGLE_AZ_1、1,024 GiB、**ONTAP 9.19.1P4D3**（2026-12-18 と同じ）。UNIX ボリューム 1 本（NFS）と、NTFS ボリューム 1 本（SMB。Active Directory 参加の SMB と遅延の発生箇所の期間だけ） |
| Cache の ONTAP | Google Cloud NetApp Volumes のストレージ プール（Flex サービスレベル、Unified、ゾーナル、**ONTAP モード**、1,024 GiB）上の FlexCache ボリューム。バージョンの記録なし | 同じ構成のプールで **ONTAP 9.19.1P5**。Cache は 100 GB | Google Cloud NetApp Volumes のストレージ プール（Flex サービスレベル、Unified、ゾーナル、ONTAP モード、1,024 GiB）で **ONTAP 9.19.1P5**（2026-12-18 と同じ）。プールの性能は、作成時の既定の 1,024 IOPS / 64 MiB/s。小さいファイルの読み取りの一部だけ、8,192 IOPS / 128 MiB/s に引き上げた |
| プールの IOPS とスループットの設定 | 記録なし | 記録なし | 既定の 1,024 IOPS / 64 MiB/s。小さいファイルの読み取りの一部だけ 8,192 IOPS / 128 MiB/s |
| 接続 | HA VPN（Google Cloud）と AWS の仮想プライベートゲートウェイ。トンネル 4 本（AWS の VPN 接続 2 本 × 2）、BGP。Cloud Router の ASN は 65010、AWS 側は 64526 | 同じ | 同じ。HA VPN のトンネル 4 本はすべて UP（各 2 BGP ルート） |
| クライアント | Google Compute Engine の e2-small（Debian 12）、default VPC | 同じ。カーネルは Debian 6.1.0-58 | 同じ。カーネルは Debian 6.1.0-58 |
| マウント | NFSv3（`actimeo=0`）、SMB は cifs.ko の `vers=3.0,cache=none`。マウントの全オプションは記録していない | NFSv3（`actimeo=0`）、SMB は `vers=3.0,cache=none`。`/proc/mounts` には既定値の `actimeo=1,closetimeo=1,serverino,soft` が付いた。2026-12-17 の全オプションは記録がなく、同一とは言えない | NFSv3（`actimeo=0`。小さいファイルの読み取りは `actimeo=0` と既定の属性キャッシュの両方）、SMB は cifs.ko の `vers=3.0,cache=none`（マウント表示は既定の `actimeo=1,closetimeo=1`） |
| SMB の認証 | workgroup のローカルユーザーの NTLM（Active Directory なし） | 同じ | workgroup のローカルユーザーの NTLM（遅延の発生箇所）、AD 参加の NTLMv2 と Kerberos（Active Directory 参加の SMB） |
| オブジェクトサイズ | 64 B | 同じ | 64 B。小さいファイルの読み取りは 4 KiB の乱数のファイル 10,000 個（100 ディレクトリ × 100） |
| 並列度 | 1 | 同じ | 1。小さいファイルの読み取りは 1、8、32 |
| 試行回数とタイムアウト | n=30、タイムアウト 0 件 | n=30（往復時間とピアの測定は、各行に書いた回数）。write-back の測定はタイムアウト 0 件 | n=30、タイムアウト 0 件。小さいファイルの読み取りは、各条件 1 回の pass で、不良ファイル（サイズが 4096 でない、または読めない）0 件 |
| 測定対象 | Origin への書き込みが Cache で読めるまでの時間。逆向き（Cache への書き込みが Origin で読めるまで）も測った | 上の「対象の測定」のとおり | Origin への書き込みが Cache で読めるまでの時間のほか、RPC の内訳、遅延の発生箇所、小さいファイルの読み取りの時間。Google Cloud NetApp Volumes を Origin とする向きも測った |

2026-12-17 と 2026-12-18 の 64 B、並列度 1 の測定は、1 秒あたり約 50 RPC 以下で、プールの上限（1,024 IOPS）には当たっていないと見えます。この 2 日はプールの IOPS 設定の記録がないので、未確認です。

日付と時刻はすべて日本時間です。2026-12-19 は、Google Cloud NetApp Volumes 側のコマンドが UTC で表示するため、日本時間 = UTC + 9 時間で換算しました。各値は、3 つの測定日のどれかの 1 回の実施で観測しました（往復時間の TCP 接続と write-back の fsync は 2 回実施し、write-back の表には 1 回目の値を載せています）。測定日の値を並べて比べるときは、Origin の ONTAP のバージョン（2026-12-17 は 9.18.1P6、2026-12-18 と 12-19 は 9.19.1P4D3）と、プールの性能設定が違いうることを確かめてください。

### 測定の値

条件: 2026-12-17、ONTAP 9.18.1P6（Origin）、64 B のファイル、並列度 1、n=30。「同一 VM」は書き込みと読み取りを 1 台のクライアント上の 1 つのクロックで測った値、「2 台」は書き込む側と待ち受ける側が別の VM で、時刻を突き合わせた値です。

| 行 | 書く側 → 読む側 | 読み方 | min（ms） | p50（ms） | max（ms） | クロック |
|---|---|---|---|---|---|---|
| 1 | Origin の NFS で書く → Cache の NFS | 書き終えてから読み始める（先に待ち受けない） | 21.3 | 21.7 | 23.6 | 同一 VM |
| 1c | 対照: Origin の NFS で書く → Origin の NFS | 書き終えてから読み始める（先に待ち受けない） | 30.1 | 30.8 | 31.8 | 同一 VM |
| 2 | Cache の NFS で書く → Origin の NFS | 書き終えてから読み始める（先に待ち受けない） | 33.7 | 34.5 | 49.6 | 同一 VM |
| 3 | S3 Access Points（UNIX の root）で PutObject → Cache の NFS | 先に待ち受け、読み続ける | 8.7 | 12.5 | 24.4 | 2 台 |
| 4 | Origin の SMB で書く → Cache の SMB | 書き終えてから読み始める（先に待ち受けない） | 38.9 | 48.9 | 49.7 | 同一 VM |
| 4c | 対照: Origin の SMB で書く → Origin の SMB | 書き終えてから読み始める（先に待ち受けない） | 15.5 | 15.9 | 17.0 | 同一 VM |
| 5 | Cache の SMB で書く → Origin の SMB | 書き終えてから読み始める（先に待ち受けない） | 26.0 | 26.3 | 26.8 | 同一 VM |
| 6 | S3 Access Points（`WINDOWS` の識別情報、ワークグループのローカルユーザー、NTFS）で PutObject → Cache の SMB | 先に待ち受け、ディレクトリ一覧で名前を確かめる | 20 | 25 | 38 | 2 台 |

行 1（Cache の NFS、p50 21.7 ms）と行 1c（Origin の NFS、p50 30.8 ms）の差は、Cache から読むほうが Origin から読むより短かったという観測です。理由は切り分けていません。

### 往復時間

条件: 2026-12-18、ONTAP 9.19.1P4D3（Origin）と 9.19.1P5（Cache）、クライアント VM から各 LIF まで。ping は `-c 100 -i 0.2`、TCP は 2049 番ポートへの接続と切断を 50 ms 間隔で繰り返した時間です。FSx for ONTAP の LIF への ICMP は、セキュリティグループでクライアント VM の範囲を許可しました。

| 測定 | 対象 | n | min（ms） | p50（ms） | 平均（ms） | max（ms） |
|---|---|---|---|---|---|---|
| ICMP ping（損失 0%） | FSx for ONTAP の NFS 用 LIF | 100 | 3.721 | 記録なし | 3.950（mdev 0.205） | 5.780 |
| TCP 2049 の接続と切断（1 回目） | Google Cloud NetApp Volumes の NAS 用 LIF | 100 | 1.09 | 1.44 | 1.61 | 11.48 |
| TCP 2049 の接続と切断（1 回目） | FSx for ONTAP の NFS 用 LIF | 100 | 3.87 | 4.70 | 4.74 | 11.99 |
| TCP 2049 の接続と切断（2 回目） | Google Cloud NetApp Volumes の NAS 用 LIF | 100 | 1.20 | 1.65 | 1.86 | 7.50 |
| TCP 2049 の接続と切断（2 回目） | FSx for ONTAP の NFS 用 LIF | 100 | 3.78 | 4.56 | 4.61 | 11.76 |

Google Cloud NetApp Volumes の NAS 用 LIF への ICMP ping は、5 回とも応答がありませんでした。

- 「測定の値」の行 1（Origin の NFS で書く → Cache の NFS、p50 21.7 ms。ONTAP 9.18.1P6）は、FSx for ONTAP への ping の平均 3.95 ms（ONTAP 9.19.1P4D3）の約 5.5 倍です。NFS の何回の往復で構成されるかは、パケットを取っていないので分けられません。
- Google Cloud NetApp Volumes の NAS 用 LIF への TCP の接続時間は、FSx for ONTAP の NFS 用 LIF の約 3 分の 1 でした。LIF の名前は `ilbnas` で、内部ロードバランサを思わせます。接続を受けるのが ONTAP のノードより VM に近い箇所だとすると、この値は ONTAP のノードまでの往復ではありません。この点は確認していません。

### write-back の書き込み時間

条件: 2026-12-18、ONTAP 9.19.1P4D3（Origin）と 9.19.1P5（Cache）、NFSv3 `actimeo=0`、64 B の新しいファイル、並列度 1、n=30、3 つの書き込み先を交互に測定。2 回の実施で同じ傾向でした。fsync と open から close までの値は 1 回目、「Cache に書いてから Origin で読めるまで」は 1 回だけの実施の値です。

| 測定 | write-back の Cache | write-around の Cache | Origin に直接 |
|---|---|---|---|
| fsync が返るまでの p50（ms、範囲） | 9.18（9.01〜10.16） | 4.56（4.41〜4.71） | 4.34（4.13〜4.51） |
| open から close までの p50（ms） | 約 28 | 約 28 | 約 24 |
| Cache に書いてから Origin で読めるまでの p50（ms、範囲。タイムアウト 0） | 59.21（57.94〜60.54） | 50.67（49.49〜52.15） | 該当なし |

書いた後にアイドルで待ってから、Origin で最初に取った stat の時間は、30 秒後と 150 秒後が、対照より 8〜12 ms 長く、360 秒後は対照とほぼ同じでした（各遅延 n=2）。反映の周期は決められませんでした。

この条件では、write-back は書き込みの時間を短くしませんでした。fsync は長くなりました。write-back の fsync は Origin への往復を待たないと予想していましたが、fsync は長くなりました。パケットは取っていません。書き込みの委任（Origin が Cache に、ファイル単位で書き込みの権限を渡す仕組み）を Origin から取る往復が、write-back では fsync に、write-around では close に現れる、と考えています（未確認）。

### SMB の読み方で変わる値

条件: 2026-12-17、ONTAP 9.18.1P6（Origin）。Cache の SMB を読む側の方法で、値が変わりました（まだ無い名前を open し続ける方法の 466〜548 ms と、`os.listdir()` で確かめる方法の 39 ms で、12〜14 倍。466〜548 ms は、SMB で書いた対照と S3 Access Points 経由を含む範囲）。

| 待ち受けの方法 | p50（ms） | 範囲（ms） |
|---|---|---|
| まだ無いファイル名を open し続ける | 466〜548 | 29〜1,026 |
| まだ無いファイル名を open し続け、Cache のマウントを `actimeo=0` にした | 328 | 広がりは変わらず |
| `os.listdir()` で名前が出るのを確かめてから open する | 39 | 22〜49 |
| `os.listdir()` で名前が出るのを確かめてから open し、書く側を S3 Access Points（2 台）にした | 25 | 20〜38 |

p50 466〜548 ms の方法では、S3 Access Points 経由で書いた場合も、SMB で書いた対照でも同じ広がりでした（n=30）。約 1 秒に広がる分は、Cache での見え方の遅れではなく、存在しない名前を open し続ける読み方で出たものです。広がりの説明は、次の節のとおり cifs.ko 側にあります。

この表の 39 ms と、「測定の値」の表の行 4（p50 48.9 ms）は、別々の測定回で得た値で、同じ条件の再測定ではありません。行 4 は書き終えてから読み始める方法で、39 ms は先に待ち受け、ディレクトリ一覧に名前が出るのを確かめてから読む方法です。

### SMB の約 1 秒の広がりの原因

条件: 2026-12-18、ONTAP 9.19.1P4D3（Origin）と 9.19.1P5（Cache）、Cache の SMB（NTFS、workgroup、`vers=3.0,cache=none`）、n=30、同じ VM。次の 4 通りの方法で待ち受けた値です。

| 待ち受けの方法 | p50（ms） | 範囲（ms） |
|---|---|---|
| (a) 存在しない名前を open し続ける | 498 | 29〜1,009 |
| (b) `os.listdir()` で名前が出てから open する | 41 | 25〜56 |
| (c) `smbclient` の `ls` を、存在するまで繰り返す | 37 | 9.6〜248 |
| (d) (a) の方法で、マウントオプションを替える | 次の表 | 次の表 |

(c) は、`ls` 1 回の起動の費用が、既知のファイルで p50 58 ms（53〜132 ms）あります。この費用を引くと値が負になるため、引いた値は使いません。(d) は次の表のとおりです。

| (a) の方法でのマウントオプション | p50（ms） | 範囲（ms） |
|---|---|---|
| 既定 | 532 | 36〜1,020 |
| `noserverino` | 518 | 33〜1,016 |
| `nosharesock` | 528 | 35〜1,028 |
| `actimeo=0,acdirmax=0` | 527 | 38〜1,034 |

Cache を介さない対照も測りました。書き手を `smbclient put` にして、Origin の SMB を (a) の方法で待つと、p50 は 532 ms（17〜998 ms）でした。同じ書き手で Cache を待つと、p50 は 483 ms（13〜1,001 ms）でした。書き手と待ち受けが同じマウントの Origin は p50 3.7 ms で、自分が作ったファイルがクライアントのキャッシュに入るためと考えられますが、確認していません。このため対照には使えません。

通信量も測りました。存在しない名前を 10 秒間 open し続けると、約 100 万回の open に対して、`/proc/fs/cifs/Stats` の CREATE は 10 回増えただけです（1 秒に 1 回）。同じ区間の tcpdump は 31 行でした。1 回の open は約 9 µs で、サーバーの応答を待っていません。

判定は次のとおりです。広がりは、Linux の SMB クライアントである cifs.ko が、存在しない名前を 1 秒に 1 回しかサーバーに問い合わせないことで説明できます。Origin も Cache も ONTAP の CIFS サーバーなので、待ち受けの方法を変えたこの対照だけでは、サーバー側の遅延（server-side latency）とクライアント側の遅延（client-side latency）を分けられません（定義は「遅延の発生箇所」）。2026-12-19 に取ったパケットでは、存在しない名前への要求に対するサーバー側の遅延が p50 0.39 ms、次の要求を出すまでのクライアント側の遅延が p50 1,003 ms でした。

- 機構: upstream の Linux v6.1 の `fs/cifs/dir.c` にある `cifs_d_revalidate` は、存在しない名前（negative dentry）を固定の 1 秒で再検証し、`actimeo` を参照しません（2026-12-18 に読んだ）。測定した VM のカーネルは Debian 6.1.0-58 で、このソースとの差分は確認していません。読んだソースと VM のカーネルが同じ挙動かは未確認です。
- 値の形: p50 約 500 ms は、1 秒周期の半分です。値が約 43 ms ずつ増えて折り返す形は、書き手の周期（約 3.04 秒）と待ち受けの周期（1 秒）の位相のずれで説明できます。書き手の周期を変えた確認はしていません。
- 回避: Cache への反映は、`listdir` か `smbclient` で待てば、数十 ms で見えます。

### ピアの所要時間

条件: 2026-12-18、ONTAP 9.19.1P4D3（FSx for ONTAP）と 9.19.1P5（Google Cloud NetApp Volumes）、`AllowedSvmMode` は `ALL`、`PassphraseSecretArn` あり、各経路 1 回。

| 経路 | 作成の呼び出しが返るまで | クラスタピアが available、認証 ok になるまで | SVM ピア: Google Cloud NetApp Volumes 側で承認してから、PEERED を確認するまで |
|---|---|---|---|
| AWS の API | 0.3 秒 | 約 10 分（Google Cloud NetApp Volumes 側が Available になった後） | 承認（16:41:36）の 1 分 24 秒後（16:43）は INITIATED、4 分 24 秒後（16:46）は PEERED（確認は分単位で、遷移はその間） |
| コンソール | 記録なし | 約 3 分 49 秒 | 47 秒 |
| CloudFormation | 記録なし | 70 秒以内（確認の開始が遅れた上限） | 約 5 分 |

- 到達時間のばらつき（クラスタピアの 3〜10 分、SVM ピアの 47 秒〜5 分）の原因は確認していません。`AllowedSvmMode` の 4 回の測定では、クラスタピアが available になるまで 10〜50 秒でした。Google Cloud NetApp Volumes 側を AWS 側の何秒後に作ったか、直前にピアを削除したかが影響する可能性はありますが、分けて測っていません。
- AWS の API の SVM ピア（日本時間 2026-12-18）は、作成が 16:40:17、Google Cloud NetApp Volumes 側の承認が 16:41:36 でした。AWS の API で State を確認したのは 16:43（INITIATED）と 16:46（PEERED）の 2 回だけで、PEERED になった時刻は 16:43 から 16:46 の間としか分かりません。承認からは 1 分 24 秒から 4 分 24 秒後、作成からは 2 分 43 秒から 5 分 43 秒後です。
- Google Cloud NetApp Volumes 側から ONTAP で作った SVM ピアは、約 7〜10 秒で peered になりました（`ALL` と、`SPECIFIED` で SVM を含む場合）。AWS の describe には、観察時間が記録にある 2 条件（`NONE` で約 5 分、`SPECIFIED` で SVM を含む場合に 2 分 45 秒）で現れませんでした。
- 認証なしのクラスタピアは、作成から AWS の API に現れるまで 1〜2 分でした。「認証必須への戻し方」の 4 段のうち、SVM ピアの削除は約 30 秒、クラスタピアの削除は 10 秒でした。

### 認証ありのクラスタピアと SVM ピアの所要時間

条件: 2026-12-19、FSx for ONTAP 9.19.1P4D3 と Google Cloud NetApp Volumes 9.19.1P5、`AllowedSvmMode` は `ALL`、`PassphraseSecretArn` あり。各経路 1 回の実施です（AWS の API は同じ手順で 2 回）。時刻は日本時間です。

| 経路 | AWS 側の作成から、AWS の API が available を返すまで | Google Cloud NetApp Volumes 側の作成から、ONTAP 側が Available / ok になるまで | 補足 |
|---|---|---|---|
| AWS の API（1 回目） | 11:17:42 から 11:22:04。4 分 22 秒（10 秒間隔の確認。11:21:54 は unavailable / State pending） | 11:19:36〜38 に作成。約 8 秒後の確認で Available / ok | 作成の呼び出しは 0.3 秒で返る。直後の describe は Status なし |
| コンソール | 12:12:24 から 12:22:01。9 分 37 秒 | 12:13:31 に作成（コンソールでの作成の約 67 秒後）。12:13:43 の確認で Available / ok | 入力は 4 項目（ピアロケーション、ピアクラスターのクラスタ間 IP アドレス、エイリアス（任意）、パスフレーズのシークレット ARN）。エイリアス欄の値が PeerClusterName になる |
| AWS の API（2 回目、同じ手順） | 12:24:42 から 12:37:01。12 分 19 秒 | 12:25:41〜43 に作成。12:25:53 の確認で Available / ok | 作成の呼び出しは 0.4 秒 |
| CloudFormation | スタックの作成開始 11:39:26 から、ClusterPeer が CREATE_COMPLETE になる 11:39:36 まで 10 秒（スタック全体で 11 秒）。AWS の API が available になったのは 11:50:12 から 11:55:31 のあいだで、その間は確認していない | 下の項目のとおり | CREATE_COMPLETE は、相手側のピア作成や available を待たない |

- CloudFormation では、AWS 側の作成開始の約 2 秒後に Google Cloud NetApp Volumes 側のピアを REST で作ったところ、両側とも 10 分以上、unavailable / authentication pending のままでした。理由は確認していません（1 回の観測、再現していません）。Google Cloud NetApp Volumes 側を削除して作り直すと、約 12 秒後に Available / ok になり、AWS の API は 11:55:31 の確認で available でした。
- SVM ピアは、Google Cloud NetApp Volumes 側の accept（12:41:07）から、ONTAP 側が peered になるまで約 6 秒でした（12:41:13 の確認）。AWS の API が PEERED を返したのは、accept の約 13 分 40 秒後（1 回目）と約 10 分 54 秒後（2 回目）でした（10 秒間隔の確認）。
- AWS の API の状態が available になるまでの 4〜12 分の幅の原因と、AWS の API の状態更新の間隔は、公開文書で確認していません。ONTAP 側は、3 回とも Google Cloud NetApp Volumes 側の作成の 8〜12 秒後の確認で Available / ok でした。

この測定で読み取れるのは、認証ありのクラスタピアが、AWS の API、コンソール、CloudFormation のどれでも作れたこと、Google Cloud NetApp Volumes 側は REST なら作れたこと、AWS 側の状態表示が、ONTAP 側が Available / ok になった後、Google Cloud NetApp Volumes 側の作成から 2 分 28 秒から 11 分 20 秒後（AWS 側の作成からは 4 分 22 秒から 12 分 19 秒後）に available になったことです。遅れの原因、他のリージョンや他のファイルシステムでの時間、シークレットのポリシーが無いときの挙動は、この測定では分かりません。

### NFS 読み取りの RPC の内訳

条件: 2026-12-19、FSx for ONTAP 9.19.1P4D3（Origin）と Google Cloud NetApp Volumes 9.19.1P5（Cache）、NFSv3 `actimeo=0`、64 B の新しいファイル、並列度 1、n=30、タイムアウト 0 件。書き込みは Origin の NFS 用 LIF、読み取りは Cache の NAS 用 LIF に向けました。`tcpdump` で取得し、`tshark` で要求から応答までを測りました。

往復全体の値は次のとおりです。

| 項目 | 値（ms） |
|---|---|
| 書き終えてから Cache を読む（キャプチャなし。2026-12-17 の行 1 と同じ方法） | min 19.3 / p50 19.88 / p95 20.69 / max 22.06（行 1 の p50 は 21.7） |
| 同じ方法で `tcpdump` を取りながら | p50 19.90 / p95 20.57。30 回とも、最初の読み取りで内容が一致した（再試行なし） |
| Origin への書き込み（open/CREATE、write、fsync、close） | p50 25.43。RPC は 5 つ（GETATTR 2、LOOKUP 1、CREATE 1、WRITE 1）。応答時間の合計は p50 24.14 |
| 書き込み後 2 秒待ってからの、Cache のコールドな読み取り（open、read、close） | p50 20.31（n=30）。待ちを 8 秒にした別の実施（キャプチャなし）は p50 15.87 / p95 16.78 |
| 同じファイルをすぐ再読み取り（ウォーム） | p50 2.09（キャプチャあり）、2.47（別の実施）。RPC は GETATTR のみ（`actimeo=0` のため毎回）。応答時間は p50 約 0.16 |

1 回のコールドな読み取りで発生する RPC（Cache の NAS 用 LIF とのあいだ）は、9 RPC（GETATTR 5、ACCESS 2、LOOKUP 1、READ 1）で、応答時間の合計は p50 18.30 ms でした。観測した p50 19.90 ms との差の約 1.6 ms は、クライアント側の処理と RPC どうしの隙間です。

| RPC | 回数 / 読み取り | 応答時間 p50（ms） | p95（ms） |
|---|---|---|---|
| LOOKUP（Cache に無い名前。結果は 30/30 が NFS3_OK） | 1 | 8.44 | 8.77 |
| READ（64 B） | 1 | 4.17 | 4.29 |
| GETATTR | 5 | 0.19 | 4.63（約 4.7 ms のものが 1 回 / 読み取り、残り 4 回は約 0.19） |
| ACCESS | 2 | 0.21 | 0.28 |

- `mountstats` の差分（Cache のマウント、30 回分）は、GETATTR 150（応答時間の合計 169 ms）、LOOKUP 30（257 ms）、ACCESS 60（18 ms）、READ 30（128 ms）でした。`/proc/net/rpc/nfs` の差分と一致しました。
- FSx for ONTAP の Origin の統計は、REST の `cluster/counter/tables/volume/rows/<ボリューム>` が取れました（`nfs.*` の累積値）。Cache のコールドな読み取り 30 件の間、Origin のカウンターは total_ops が +110（うち other ops が +100、1 操作あたり約 0.16 ms）、`nfs.*` の ops は 0 でした。ウォームな読み取りの間は増分 0 です。静かな状態の背景は約 2 操作/秒です。
- 取れなかった統計があります。FSx for ONTAP の `flexcache_per_volume` は、REST の counter table として 404（`Object "flexcache_per_volume" was not found.`、code 8585320）。`private/cli/statistics` は 403（`The "statistics" command is not supported from REST.`、code 12451842）。Google Cloud NetApp Volumes の REST プロキシは 400（`Cluster counter tables not allowed`）。Google Cloud NetApp Volumes の CLI プロキシの `statistics show` は `unable to parse command`。Cache 側の統計は取れていません。

この測定で読み取れるのは、コールドな読み取り 1 回が 9 RPC で、応答時間の合計が約 18 ms であること、LOOKUP（約 8.4 ms）、READ（約 4.2 ms）、遅い GETATTR 1 回（約 4.7 ms）の 3 つが大半を占め、残りの 6 RPC は 0.2 ms 前後であることです。約 4.7 ms 級の応答は、VM から FSx for ONTAP への ping の往復時間（2026-12-19 の測定の開始時に 3.2〜5.6 ms。回数は記録していません）の 1〜2 回分に近い値です。Cache から Origin への通信は VM から見えないので、これは数値の符合から見た推定で、確認していません。Origin の ONTAP の処理は 1 操作あたり約 0.2 ms で、コールドな読み取りの約 18 ms のうち小さいと見えます。Cache と Origin のあいだの通信の中身、Google Cloud NetApp Volumes 側の統計、他の並列度は、この測定では分かりません。

### Google Cloud NetApp Volumes を Origin とする向きの書き込み時間

条件: 2026-12-19、NFSv3 `actimeo=0`、64 B、並列度 1、n=30、タイムアウト 0 件。Origin は Google Cloud NetApp Volumes の UNIX ボリューム（100 GB）、Cache は FSx for ONTAP の FlexCache（100 GB）です。2026-12-17 の行 1 と同じ方法（書いて fsync、読み取りで内容を検査）で、VM は Google Cloud NetApp Volumes と同じ Google Cloud のリージョンにあります。

| 測定 | min（ms） | p50（ms） | max（ms） |
|---|---|---|---|
| Origin（Google Cloud NetApp Volumes）に書く → Cache（FSx for ONTAP）で読む | 45.3 | 49.5 | 55.1（値は 45〜46 と 49〜51 の 2 つの山に分かれた） |
| 対照: Origin（Google Cloud NetApp Volumes）に書く → 同じ Origin で読む | 1.7 | 2.1 | 2.6 |
| Cache（FSx for ONTAP）に書く → Origin（Google Cloud NetApp Volumes）で読む | 2.2 | 2.8 | 3.3 |

この測定で読み取れるのは、Google Cloud NetApp Volumes を Origin にする向きでも、NFS の Origin への書き込みが Cache（FSx for ONTAP）で数十 ms（p50 49.5 ms）で読めたこと、Cache に書いたものが Origin で読めたことです。読み取れないことは次のとおりです。

- 「Cache（FSx for ONTAP）に書く → Origin（Google Cloud NetApp Volumes）で読む」の 2.8 ms は、書き込み（fsync）が返ったあとから測り始める方法の値で、Cache から Origin への転送を含む書き込み自体の時間は測っていません。
- 「Origin に書く → 同じ Origin で読む」の 2.1 ms は、VM と同じ側の ONTAP への往復です。2026-12-17 の対照（行 1c の p50 30.8 ms。Origin が VPN の先）と並べて、向きの優劣を言う根拠にはなりません。
- 値が 2 つの山に分かれた理由は確認していません。SMB、並列度、他のファイルサイズ、SnapMirror は測っていません。

### Active Directory 参加の SMB の検出時間

条件: 2026-12-19 の 16:22〜16:32（NTLMv2）と 16:34〜16:37（Kerberos）、n=30、64 B、各条件 1 回、タイムアウト 0 件。Origin は FSx for ONTAP の NTFS ボリューム、Cache は Google Cloud NetApp Volumes の FlexCache で、どちらも同じ AWS Managed Microsoft AD に参加しています。VM から cifs.ko で、ドメインユーザーとして `vers=3.0,cache=none` でマウントしました。構成は「遅延の発生箇所」と同じで、認証だけが違います。書き手は cifs.ko（Origin のマウントへ 64 B を 3 秒間隔）、待ち受けは「遅延の発生箇所」と同じ 3 つの方法です。

NTLMv2 で、書き込みが完了してから待ち受けが一致を見るまでの時間は次のとおりです。`/proc/fs/cifs/DebugData` の Security type は RawNTLMSSP（NTLMSSP の NTLMv2。Kerberos ではない）、Dialect は 0x300 でした。

| 待ち受け | 場所 | min（ms） | p50（ms） | p90（ms） | max（ms） | workgroup の p50（ms。「遅延の発生箇所」） |
|---|---|---|---|---|---|---|
| (a) open の再試行 | Cache | 83.4 | 550.8 | 834.7 | 1020.1 | 501.0 |
| (b) listdir | Cache | 25.1 | 39.9 | 46.3 | 54.6 | 42.2 |
| (c) smbclient | Cache | 10.7 | 46.0 | 231.2 | 236.4 | 41.0 |
| (a) open の再試行 | Origin | 3.5 | 3.6 | 7.5 | 7.5 | 3.5 |
| (b) listdir | Origin | 13.3 | 13.8 | 21.0 | 23.9 | 15.7 |
| (c) smbclient | Origin | 21.2 | 68.0 | 111.5 | 128.8 | 69.0 |

- workgroup（ローカルユーザーの NTLM）と AD（NTLMv2、ドメインユーザー）の p50 の差は、(a) が 550.8 対 501.0、(b) が 39.9 対 42.2、(c) が 46.0 対 41.0 でした。差の向きが条件でそろわず、この測定では認証方式による一貫した差は見えませんでした。同じ条件の繰り返しはしていないので、ばらつきの幅は分かりません。
- `tshark` の内訳（Cache の NAS 用 LIF への接続のみ）では、(a) の NOT_FOUND のサーバー側の遅延は p50 0.40 ms、その後のクライアント側の遅延は p50 1,003.57 ms でした（88 件すべて 100 ms 超）。(a) で CREATE が成功する要求のサーバー側の遅延は p50 15.37 / p95 26.35 ms（60 件）です。(b) の成功 30,744 件は、サーバー側の遅延が p50 0.37 / p95 13.1 ms、クライアント側の遅延が p50 0.16 ms でした。
- (c) の `smbclient` は、呼び出しごとに新しい TCP 接続と SMB2 セッションを作ります（Cache 側 797 接続、NTLMSSP の SESSION_SETUP が 2 往復）。1 接続の最初から最後のフレームまでは p50 14.39 ms（workgroup は 6.08 ms）で、そのうちサーバー側の遅延の合計は p50 10.46 ms（workgroup は 2.72 ms）でした。AD 参加で増えた理由は確認していません。ONTAP がドメインコントローラーに問い合わせるためかもしれませんが、未確認です。Origin 側は p50 45.71 ms で、サーバー側の遅延の合計は 41.02 ms（workgroup は 45.19 ms と 40.72 ms）でした。

Kerberos は Cache だけで測りました（`/proc/fs/cifs/DebugData` の Security type は Kerberos、Dialect は 0x300）。(c) の `smbclient` は Kerberos を使っていないので実施していません。

| 待ち受け | 場所 | min（ms） | p50（ms） | p90（ms） | max（ms） |
|---|---|---|---|---|---|
| (a) open の再試行 | Cache | 54.9 | 490.8 | 818.1 | 1024.7 |
| (b) listdir | Cache | 29.0 | 38.0 | 49.0 | 57.5 |

Kerberos の `tshark` の内訳（Cache の NAS 用 LIF への接続）では、(a) の NOT_FOUND のサーバー側の遅延は p50 0.40 / p95 4.09 ms（88 件）、その後のクライアント側の遅延は p50 1,003.54 / p95 1,145.44 ms（88 件すべて 100 ms 超）でした。(b) の成功 30,739 件は、サーバー側の遅延が p50 0.36 / p95 13.02 ms でした。NTLMv2 の値（(a) が 550.8 ms、(b) が 39.9 ms）と同程度で、認証が Kerberos でも、約 1 秒の間隔と、Cache が Origin から取り寄せる時間は変わりませんでした。

この測定で読み取れるのは、FSx for ONTAP と Google Cloud NetApp Volumes の SVM を同じ AWS Managed Microsoft AD に参加させ、ドメインユーザーで NTLMv2 と Kerberos のどちらでも、Cache と Origin に SMB でマウントできたことです。約 1 秒の間隔は、認証方式が変わっても同じでした。読み取れないことは、AD 参加に必要な最小のポートの集合、Origin 側（FSx for ONTAP）の Kerberos、`smbclient` の Kerberos、AD 参加後に `smbclient` のサーバー側の遅延の合計が増える理由、複数ドメインと信頼関係、大きな負荷です。

### 遅延の発生箇所

条件: 2026-12-19 の 13:22:52〜13:32、各条件 n=30、1 回の実施。Origin は FSx for ONTAP の NTFS ボリューム（workgroup の CIFS サーバー、ローカルユーザー、AD なし）、Cache は Google Cloud NetApp Volumes の FlexCache（セキュリティスタイル ntfs、workgroup の CIFS）です。VM から cifs.ko（`vers=3.0,cache=none`。マウントの表示は既定の `actimeo=1,closetimeo=1`）で、書き手は cifs.ko で 64 B を 3 秒間隔で書きました。待ち受けは、2026-12-17 と 2026-12-18 と同じ 3 つです。(a) 存在しない名前の open を繰り返す、(b) `os.listdir()` に名前が出てから open する、(c) `smbclient` の `ls` を繰り返す。`tcpdump`（`tcp port 445`）を条件ごとに取り、`tshark` で SMB2 を解析しました。

遅延は 2 つに分けて測りました。サーバー側の遅延（server-side latency）は、VM のパケット取得点で、SMB2 の要求を送ってから応答を受け取るまでの時間のうち、クライアント内部の待ちを除いたものです。ネットワークの往復と ONTAP の CIFS サーバーの処理を含みます。クライアント側の遅延（client-side latency）は、応答を受け取ってから次の要求を出すまでの、クライアント内部の待ちで、VM の cifs.ko、smbclient、Python で発生します。この取得で分けられるのは、この 2 つです。サーバー側の遅延に含まれるネットワークの往復と ONTAP の処理は、この取得では分けていません。

書き込みの完了から、待ち受けが一致を見るまでの時間は次のとおりです。

| 待ち受け | 場所 | min（ms） | p50（ms） | p90（ms） | max（ms） |
|---|---|---|---|---|---|
| (a) open の再試行 | Cache | 36.7 | 501.0 | 818.0 | 1011.3 |
| (b) listdir | Cache | 24.0 | 42.2 | 49.8 | 54.6 |
| (c) smbclient | Cache | 8.2 | 41.0 | 240.4 | 243.8 |
| (a) open の再試行 | Origin | 3.5 | 3.5 | 7.2 | 7.4 |
| (b) listdir | Origin | 14.3 | 15.7 | 24.1 | 28.5 |
| (c) smbclient | Origin | 23.3 | 69.0 | 127.5 | 130.5 |

要求ごとの時間は次のとおりです（読み取り側の接続）。Cache の条件は、Cache の NAS 用 LIF への接続だけを抽出しました。Origin の条件は、書き手と読み取りが同じ接続で、書き手の要求約 60 件が混ざります。

| 条件 | 要求 | サーバー側の遅延 p50 / p95 / p99（ms） | 件数 | クライアント側の遅延 p50 / p95 / p99（ms） |
|---|---|---|---|---|
| Cache (a) | CREATE が NOT_FOUND | 0.39 / 4.08 / 4.13 | 88 | 1003.4 / 1154.8 / 1189.5（88 件すべて 100 ms 超） |
| Cache (a) | CREATE が成功 | 13.12 / 27.13 / 31.77 | 60 | 0.26 / 0.41 / 0.42 |
| Cache (b) | CREATE が成功（ディレクトリの open） | 0.35 / 13.32 / 16.57 | 30,732 | 0.15 / 0.25 / 0.29 |
| Cache (c) | CREATE が成功（smbclient の `ls`） | 0.24 / 0.31 / 0.35 | 894 | 0.10 / 0.17 / 0.21 |
| Origin (a) | CREATE が NOT_FOUND | 3.56 / 3.75 / 4.17 | 81 | 986.6 / 1181.8 / 1185.5（69 件が 100 ms 超） |
| Origin (a) | CREATE が成功 | 3.71 / 4.27 / 4.40 | 120 | 0.22 / 0.32 / 0.40 |
| Origin (b) | CREATE が成功 | 3.65 / 4.00 / 4.15 | 7,881 | 0.24 / 0.34 / 0.41 |
| Origin (c) | CREATE が成功 | 3.73 / 4.05 / 4.41 | 1,088 | 0.19 / 0.27 / 0.32 |

(c) の `smbclient` は、呼び出しごとに新しい TCP 接続と SMB2 セッションを作ります（Cache 側 864 接続、1 接続あたりの SMB2 フレームは p50 22）。1 回の呼び出しの最初から最後のフレームまでは、Cache が p50 6.08 / p95 23.28 ms（うちサーバー側の遅延の合計が 2.72 / 6.91 ms、残りが 3.35 / 4.33 ms）、Origin が p50 45.19 / p95 48.22 ms（サーバー側の遅延の合計が 40.72 / 43.33 ms、残りが 4.52 / 5.19 ms）でした。

この測定で読み取れるのは次の 3 点です。

- (a) の Cache で、名前が見つからない CREATE への応答は p50 0.39 ms と短く、その後、cifs.ko が次の要求を出すまでに約 1 秒（p50 1,003 ms）空きました。この間、ONTAP の CIFS サーバーには要求が送られていません。検出時間の 0〜1 秒の広がり（min 36.7、p50 501、max 1011 ms）は、この間隔に対応します。約 1 秒は、サーバー側の遅延ではなくクライアント側の遅延に出ました。
- NOT_FOUND のサーバー側の遅延は、Cache（p50 0.39 ms）が Origin（p50 3.56 ms）より短い値でした。VM は Cache（Google Cloud NetApp Volumes）と同じ Google Cloud のリージョンにあり、Origin（FSx for ONTAP）は VPN の先にあるので、差の約 3.2 ms は往復時間の差と符合します（2026-12-19 の測定の開始時の ping は 3.2〜5.6 ms。回数は記録していません）。ただし、サーバー側の遅延をネットワークの往復と ONTAP の処理に分けた測定はないので、差のすべてが往復によるとは言えません。0.39 ms は SMB2 の要求から応答までの値で、前の「往復時間」の節の TCP の接続と切断の値とは、測っている区間が違います。
- Cache で CREATE が成功する要求（書き込み後の初回）のサーバー側の遅延は p50 13.12 ms で、(b) の p95 13.32 ms も同じ水準です。Cache が Origin に問い合わせた時間を含むと推定されますが、Cache と Origin の通信は VM から見えないので、未確認です。

読み取れないことは、約 1 秒の間隔が `actimeo=1` に由来するかどうか（この取得では `actimeo` を変えていません。2026-12-18 は `actimeo=0` などにしても変わりませんでした）、書き手の周期を変えた確認、`closetimeo` など他のオプションです。

### 多数の小さいファイルの読み取り

この節の Cache の値は、1 秒あたり約 1,030 RPC を超える条件で、Google Cloud NetApp Volumes のプールの性能設定が頭打ちになっています。FlexCache 自体の性能や上限として読まないでください。

> **性能設定に関する注意**: この節の Cache は、IOPS の上限が 1,024 のストレージ プール上にあります。`gcloud netapp storage-pools describe` はサービスレベル FLEX、`customPerformanceEnabled true`、`totalIops 1024`、`totalThroughputMibps 64` を返し、ONTAP の `qos policy-group show` に、SVM の共有ポリシー `0-1024IOPS,64MB/s` が出ました。Cache の条件のうち、RPC の数 ÷ 全体の時間が 1,030〜1,043 RPC/秒で頭打ちになったのは、`actimeo=0` の find と cat の並列 8・32、既定の属性キャッシュのウォームな cat の並列 1・8・32 です。例えば、`actimeo=0` の cat の並列 8 と 32 は、コールドもウォームも、全体が 97.14〜97.15 秒です。Origin（FSx for ONTAP）の同じ操作は、並列 8 から 32 で 196.6 から 775.4 files/s に伸びたので、頭打ちはクライアントや VPN ではなく、Cache 側のプールの設定によると見えます。プールの値を引き上げた同じ手順は、次の「プールの性能を引き上げた同じ読み取り」にあります。

条件: 2026-12-19、各条件 1 回の実施。Origin は FSx for ONTAP 9.19.1P4D3 の UNIX ボリューム（NFS）、Cache は Google Cloud NetApp Volumes 9.19.1P5 の FlexCache、クライアントは e2-small の NFSv3 です。プールは 1,024 IOPS / 64 MiB/s です。

| 項目 | 内容 |
|---|---|
| データ | 4 KiB の乱数のファイル 10,000 個（100 ディレクトリ × 100）。8 スレッドで 76.1 秒かけて Origin に作成した。不良ファイル（サイズが 4096 でない、または読めない）は 0 |
| コールド | 条件ごとに新しい FlexCache ボリューム（100 GB）を作り、作成後に 1 度も読まずにマウントして、最初の pass を測る。毎 pass の前に `sync; echo 3 > /proc/sys/vm/drop_caches` を実行した |
| ウォーム | 同じ Cache への 2 回目の pass。クライアントのキャッシュは破棄済みで、Cache のボリュームには 1 回目で取り込まれたデータが残る |
| マウント | `actimeo=0` は `vers=3,actimeo=0,nosharecache`。既定の属性キャッシュは `vers=3,nosharecache`（カーネルの既定は acregmin=3、acregmax=60、acdirmin=30、acdirmax=60）。Origin 直接も同じオプション |
| cat 相当の読み取り | ディレクトリを一覧せず、決まった名前の open、EOF までの read、close を Python で行い、ファイルごとの時間を測る。並列 8 と 32 は、スレッドが共有カウンターから次のファイルを取る。並列のときの 1 ファイルあたりの時間は、スレッドどうしの待ちと、プールの IOPS 制限による待ちを含む（p50 ≒ 並列度 ÷ 1 秒あたりのファイル数） |
| find | `find` は `os.scandir(パス)` と `DirEntry.stat()`（フルパスの lstat。`actimeo=0` では経路の各要素が毎回 GETATTR で再検証されるので、1 ファイルあたり約 7 回の GETATTR。`actimeo=0` だけ実施）。`findfd` はディレクトリの fd を開いて `os.scandir(fd)` と `fstatat`（find(1) と同じ呼び方）。`findbin` は `find <dir> -type f -printf .`（全体の時間のみ） |
| RPC の数 | `/proc/self/mountstats` の操作別の差分（`nfsstat -c` と同じ数字。`/proc/net/rpc/nfs` の差分と一致）。find 系の READ の列は READDIRPLUS |

`actimeo=0` の結果は次のとおりです（プール 1,024 IOPS / 64 MiB/s）。

| 操作 | 場所 | 全体（秒） | files/s | 1 ファイル p50 / p95 / p99（ms） | RPC 合計 |
|---|---|---|---|---|---|
| find（パス lstat） | Cache コールド | 68.85 | 145.2 | 8.73 / 14.23 / 19.89 | 71,000 (GETATTR 70,597) |
| find（パス lstat） | Cache ウォーム | 68.82 | 145.3 | 8.74 / 15.93 / 19.83 | 71,000 |
| find（パス lstat） | Origin | 294.8 | 33.9 | 29.02 / 29.65 / 30.04 | 70,900 (GETATTR 平均 4.07 ms) |
| findfd | Cache コールド | 29.78 | 335.8 | 0.83 / 8.55 / 17.9 | 31,000 |
| findfd | Cache ウォーム | 29.77 | 335.9 | 0.83 / 8.71 / 18.22 | 31,000 |
| findfd | Origin | 133.49 | 74.9 | 12.92 / 13.23 / 13.45 | 30,900 |
| findbin | Cache コールド | 3.13 | 3,196 | - | 1,516 |
| findbin | Cache ウォーム | 0.98 | 10,157 | - | 1,516 |
| findbin | Origin | 6.17 | 1,622 | - | 1,415 |
| cat 並列 1 | Cache コールド | 181.81 | 55.0 | 17.99 / 18.69 / 25.4 | 100,000 (GETATTR 69,797, ACCESS 10,102, LOOKUP 10,101, READ 10,000) |
| cat 並列 1 | Cache ウォーム | 97.11 | 103.0 | 9.9 / 19.22 / 21.45 | 100,000 |
| cat 並列 1 | Origin | 374.7 | 26.7 | 37.15 / 39.38 / 42.09 | 100,000 |
| cat 並列 8 | Cache コールド | 97.14 | 102.9 | 79.23 / 138.41 / 161.17 | 100,000 |
| cat 並列 8 | Cache ウォーム | 97.14 | 102.9 | 79.84 / 99.32 / 100.11 | 100,000 |
| cat 並列 8 | Origin | 50.86 | 196.6 | 40.53 / 42.29 / 44.24 | 100,000 |
| cat 並列 32 | Cache コールド | 97.15 | 102.9 | 310.09 / 340.08 / 359.56 | 100,000 |
| cat 並列 32 | Cache ウォーム | 97.14 | 102.9 | 309.9 / 349.75 / 360.19 | 100,000 |
| cat 並列 32 | Origin | 12.9 | 775.4 | 40.84 / 44.26 / 47.49 | 100,000 |

既定の属性キャッシュの結果は次のとおりです（プール 1,024 IOPS / 64 MiB/s）。

| 操作 | 場所 | 全体（秒） | files/s | 1 ファイル p50 / p95 / p99（ms） | RPC 合計 |
|---|---|---|---|---|---|
| findfd | Cache コールド | 3.71 | 2,694 | 0.0 / 0.01 / 0.03 | 403 (READDIRPLUS 200, ACCESS 102, LOOKUP 101) |
| findfd | Cache ウォーム | 0.29 | 33,913 | 0.0 / 0.01 / 0.02 | 403 |
| findfd | Origin | 1.43 | 6,974 | 0.0 / 0.0 / 0.02 | 303 |
| findbin | Cache コールド | 2.87 | 3,486 | - | 407 |
| findbin | Cache ウォーム | 0.28 | 36,044 | - | 407 |
| findbin | Origin | 1.43 | 7,016 | - | 306 |
| cat 並列 1 | Cache コールド | 186.25 | 53.7 | 18.4 / 19.12 / 27.23 | 30,206 (ACCESS 10,102, LOOKUP 10,101, READ 10,000, GETATTR 3) |
| cat 並列 1 | Cache ウォーム | 28.96 | 345.3 | 1.07 / 8.49 / 17.5 | 30,203 |
| cat 並列 1 | Origin | 131.63 | 76.0 | 13.0 / 13.49 / 20.8 | 30,205 |
| cat 並列 8 | Cache コールド | 30.91 | 323.6 | 25.03 / 30.5 / 35.51 | 30,510 |
| cat 並列 8 | Cache ウォーム | 29.38 | 340.4 | 20.22 / 30.55 / 40.17 | 30,614 |
| cat 並列 8 | Origin | 17.15 | 583.1 | 13.34 / 14.62 / 22.36 | 30,534 |
| cat 並列 32 | Cache コールド | 30.43 | 328.6 | 94.4 / 140.12 / 168.93 | 31,654 |
| cat 並列 32 | Cache ウォーム | 30.99 | 322.6 | 90.36 / 139.89 / 150.16 | 32,258 |
| cat 並列 32 | Origin | 4.93 | 2,027 | 13.61 / 22.81 / 24.4 | 32,943 |

この測定で読み取れるのは、観測の範囲で次の 3 点です。

- コールドな cat の並列 1 は、属性キャッシュの設定によらず約 18 ms / ファイルでした（`actimeo=0` が 181.8 秒、既定が 186.3 秒）。RPC は LOOKUP と READ が 10,000 回ずつで、「NFS 読み取りの RPC の内訳」の LOOKUP（約 8.4 ms）と READ（約 4.2 ms）と合います。
- 1 ファイル 1 回の読み取りで、`actimeo=0` は既定の約 3.3 倍の RPC でした（100,000 対 30,206）。差はほぼ GETATTR です（約 69,800 対 3）。
- find 系で既定の属性キャッシュのとき、コールドとウォームの差は 3.71 秒から 0.29 秒でした（findfd）。`actimeo=0` では上限に当たり、68.85 秒と 68.82 秒の同じ値で、差は見えません。

読み取れないことは、Cache の files/s の絶対値です。上の注意のとおり、プールの 1,024 IOPS で頭打ちになった条件が多く、`actimeo=0` の Cache の並列 8 と 32 の値は、並列度の効果でも FlexCache の限界でもありません。1,024 IOPS の条件の `findfd` などが、プールの上限に当たったかどうかは、個別には確認していません（RPC の数 ÷ 時間による判定です）。

### プールの性能を引き上げた同じ読み取り

条件: 2026-12-19 の 15:03〜15:08、プールは 8,192 IOPS / 128 MiB/s。「多数の小さいファイルの読み取り」と同じデータセットを Origin に再作成しました（8 スレッドで 93.7 秒、10,000 ファイルを確認）。Cache は条件ごとに新規に作成し、作成後に 1 度も読まずに測りました。マウントと `drop_caches` は同じです。cat 相当の読み取りを、各条件 1 回、不良ファイル 0 で測りました。

プールの更新は、日本時間 2026-12-19 の 14:52〜15:26 に、`gcloud beta netapp storage-pools update … --total-iops=… --total-throughput=…` で行いました。

- 8,192 IOPS と 512 MiB/s の同時指定は約 80 秒後に、4,096 IOPS と 256 MiB/s の同時指定は約 110 秒後に失敗しました。どちらも同じエラーで、`unavailable: "The zone's resource pool is currently exhausted with specific constraints. Please try a different zone or resource configuration."` でした。失敗後のプールは READY で、値は 1,024 / 64 のままでした。
- 2,048 IOPS と 128 MiB/s は成功しました（約 40 秒）。続けて IOPS だけを 4,096、8,192 に上げると、それぞれ成功しました（各約 20 秒。スループットは 128 のまま）。最終は 8,192 IOPS / 128 MiB/s で、計画の 512 MiB/s には届いていません。スループットを 128 MiB/s としたのは、4 KiB のファイルの読み取りでは 8,192 IOPS × 4 KiB = 32 MiB/s で 128 MiB/s を下回り、律速は IOPS と想定したためです。
- SVM の QoS ポリシーは、プールの更新後に `0-8192IOPS,128MB/s`（共有）へ自動で変わりました。手動の変更は不要でした。
- 15:25:51〜15:26:12 に `--total-iops=1024 --total-throughput=64` へ戻しました。describe は READY、1,024 / 64 で、SVM の QoS ポリシーも自動で `0-1024IOPS,64MB/s` に戻りました。
- 費用は、Google の公開価格ページ（Flex ゾーナルのカスタム性能の表。2026-12-19 に取得。表は地域別に切り替わり、東京の値は確認していません）の list price で、IOPS が $0.000023288 / IOPS・時間、スループットが $0.002191781 / (MiB/s)・時間です。最初の 1,024 IOPS と 64 MiB/s はプール料金に含まれます。差分は (8,192 − 1,024) × 0.000023288 + (128 − 64) × 0.002191781 で、約 $0.307 / 時でした。引き上げていた約 28 分では約 $0.14 です。コンソールの価格表示は確認していません。

結果は次のとおりです。

| 属性キャッシュ | 並列度 | 場所 | 全体（秒） | files/s | 1 ファイル p50 / p95 / p99（ms） | RPC 合計 |
|---|---|---|---|---|---|---|
| `actimeo=0` | 8 | Cache コールド | 34.18 | 292.5 | 27.81 / 33.49 / 37.36 | 100,000 |
| `actimeo=0` | 8 | Cache ウォーム | 11.68 | 855.9 | 9.73 / 19.17 / 23.94 | 100,000 |
| `actimeo=0` | 8 | Origin | 59.56 | 167.9 | 47.19 / 49.3 / 51.59 | 100,000 |
| `actimeo=0` | 32 | Cache コールド | 17.20 | 581.5 | 55.28 / 78.29 / 87.24 | 100,000 |
| `actimeo=0` | 32 | Cache ウォーム | 11.70 | 855.0 | 38.83 / 57.39 / 61.03 | 100,000 |
| `actimeo=0` | 32 | Origin | 14.99 | 667.2 | 47.48 / 50.98 / 57.72 | 100,000 |
| 既定 | 8 | Cache コールド | 34.34 | 291.2 | 27.97 / 33.78 / 38.86 | 30,518 |
| 既定 | 8 | Cache ウォーム | 3.21 | 3,111.6 | 1.04 / 8.83 / 17.22 | 30,572 |
| 既定 | 8 | Origin | 18.14 | 551.2 | 14.26 / 15.55 / 23.9 | 30,536 |
| 既定 | 32 | Cache コールド | 17.25 | 579.9 | 55.6 / 79.06 / 89.29 | 30,815 |
| 既定 | 32 | Cache ウォーム | 3.31 | 3,021.6 | 9.53 / 24.4 / 29.24 | 31,239 |
| 既定 | 32 | Origin | 4.74 | 2,108.2 | 13.16 / 21.83 / 23.2 | 32,941 |

- RPC の内訳は、`actimeo=0` の Cache が GETATTR 約 69,700、LOOKUP 10,101、ACCESS 約 10,200、READ 10,000 でした。既定の Cache は、GETATTR 0〜1、LOOKUP 10,101、ACCESS 10,400〜11,100、READ 10,000 でした。
- この表の値も、8,192 IOPS / 128 MiB/s のプール設定の下での値で、FlexCache の上限ではありません。「多数の小さいファイルの読み取り」の表の値とは、プールの設定が違います。
- 同じ時間帯の Origin 直接の値は、「多数の小さいファイルの読み取り」の値とずれました（`actimeo=0` の並列 8 は 59.56 秒対 50.86 秒、並列 32 は 14.99 秒対 12.9 秒）。1 回ずつの実施で、ばらつきの幅は取っていません。

この測定で読み取れることは次の 3 点です。

- 1,024 IOPS で 97 秒に頭打ちだった `actimeo=0` の Cache（コールドとウォーム、並列 8 と 32）は、8,192 IOPS では 11.7〜34.2 秒に縮みました。同じ手順で値だけを変えたので、1,024 IOPS の条件の頭打ちは、プールの設定によると言えます。
- 並列 8 のコールド（292 files/s）から並列 32 のコールド（581 files/s）で、files/s は約 2 倍で、4 倍にはなりませんでした。`actimeo=0` と既定でほぼ同じ値です。コールドの律速は、属性キャッシュではなく Origin への往復に見えます（推定、未確認）。
- 既定の属性キャッシュのウォームは 3,000 files/s 前後（RPC 約 31,000 を約 3.2 秒）で、1,024 IOPS の条件の約 340 files/s の約 9 倍でした。

未確認のことがあります。`actimeo=0` のウォームは、並列 8 でも 32 でも約 855 files/s（RPC 約 8,560 / 秒）で、並列を上げても増えませんでした。8,560 は設定値 8,192 を超えています。QoS が RPC のうち一部の種類だけを数えるためかもしれません（例えば GETATTR を除く READ、LOOKUP、ACCESS は約 30,000 RPC / 11.7 秒で約 2,570 IOPS）が、確認していません。読み取れないことは、スループット（512 MiB/s が取れず、128 MiB/s は 4 KiB のファイルでは律速になりません）、4 KiB 以外のサイズ、10,000 を超える数、並列 32 を超える並列度、他のサービスレベルです。

### 2 台のクロック

行 3 と行 6 は、2 台の VM の時刻を突き合わせた値です。両方とも chrony で NTP に同期しており、自分の NTP 源との差は 1 ms 未満と表示されました。NTP の誤差そのものは測っていないため、数 ms の誤差を見込んでください。クロックの列が違う行どうし（同一 VM の行と 2 台の行）を比べるときは、この誤差と、読み方の列の違いを確かめてください。

## ユースケース別に見る点

ユースケースごとに、見る点と、この測定での扱いを整理します。出典は、NetApp と Google Cloud の公開ドキュメントとブログで、2026-12-19 に全文を読みました。内容は要約です。

| ユースケース | 見る点 | この測定での扱い |
|---|---|---|
| 多数の小さいファイル | 1 ファイルあたりの時間、1 秒あたりのファイル数、メタデータ操作（lookup、getattr、readdir）の回数、Cache のヒットとミスの差 | 「多数の小さいファイルの読み取り」と「プールの性能を引き上げた同じ読み取り」で測定。コールドな cat は約 18 ms / ファイル、RPC は LOOKUP と READ が 10,000 回ずつ。`actimeo=0` は既定の約 3.3 倍の RPC |
| 大きなファイル | スループット、Cache のサイズ、サービスレベル別のスループットの上限、ミスのときの VPN の帯域 | 測っていない。条件だけを書く |
| 書いてすぐ読む場合 | 書き込みが Origin で確定してから読めるまでの時間、write-back の有無 | 64 B を NFS と SMB で測定（「測定の値」、「NFS 読み取りの RPC の内訳」、「Google Cloud NetApp Volumes を Origin とする向きの書き込み時間」、「遅延の発生箇所」） |
| 遠隔拠点からの読み取り | Cache とクライアントの距離、初回アクセス（ミス）の遅延 | 同一リージョン内の 1 組だけ。遠隔拠点は測っていない |

### 多数の小さいファイル

- NetApp の FlexCache の[概要](https://docs.netapp.com/us-en/ontap/flexcache/index.html)は、主な対象を繰り返し読まれるデータとし、WAN の遅延と帯域のコストを減らすと説明しています。ONTAP 9.9.1 以降は、存在しないファイルの一覧を Cache が持ち、Origin への問い合わせを減らします。小さいファイルの検索に有効と説明しています。ONTAP 9.19.1 では、約 25,000 ファイル（2 MB 以下）の小さいディレクトリを、多数のクライアントが同時に一覧するときの性能が改善されたと説明しています。
- 小さいファイルが多い負荷（EDA）では、メタデータ操作が I/O の 60〜80% を占める、という記述が NetApp の[ブログ](https://www.netapp.com/blog/transform-eda-workflows-flexcache/)にあります。ベンダーの一般論で、この構成の測定ではありません。
- 測定との対応: 既定の属性キャッシュで `findfd` を 10,000 ファイルに実行すると、コールドが 3.71 秒、ウォームが 0.29 秒でした（プールの上限に当たらない条件）。ONTAP 9.19.1 の改善が、この構成の数値に表れているかは確認していません。
- Google Cloud NetApp Volumes の Cache の見積り: Google Cloud NetApp Volumes の[計画のページ](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/plan-flexcache-volumes)は、Cache のサイズを Origin の 10〜15% とし、15% を超えても性能には不要で、30% を超えると低下しうると説明しています。性能は、Cache のヒット（低遅延）、ミス（Cache と Origin のあいだのスループットと遅延に依存）、書き込み（すべて Origin へ。Cache と Origin のあいだのネットワークに依存）で決まり、ミスは prefetch で緩和できると説明しています。

### 大きなファイル

測っていません。見る点だけを書きます。

- Google Cloud NetApp Volumes の[計画のページ](https://docs.cloud.google.com/netapp/volumes/docs/configure-and-use/volumes/cache-ontap-volumes/plan-flexcache-volumes)は、スループットの上限を、容量 1 GiB あたり Premium が 64 KiB/s、Extreme が 128 KiB/s と説明しています。この測定のプールは Flex で、IOPS とスループットを個別に指定するカスタム性能の方式です。Flex の上限の式は、このページでは確認していません。
- 見る点は、Cache のサイズ（Origin の 10〜15%）、プールのスループット（この測定は 64 または 128 MiB/s）、ミスのときの VPN の帯域（トンネル 4 本。1 本あたりの帯域は測っていません）、Cache と Origin のあいだの遅延です。
- 4 KiB のファイルの読み取りでは、8,192 IOPS × 4 KiB = 32 MiB/s で、プールのスループットの設定値（128 MiB/s）を下回ります。大きなファイルでは、IOPS ではなくスループットが律速になるかもしれませんが、確認していません。

### 書いてすぐ読む場合

- NetApp の write-back の[ユースケース](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-use-cases.html)は、ファイルのサイズより、OPEN と CLOSE のあいだの WRITE の回数が重要と説明しています。小さいファイルは WRITE が少なく、write-back に向きません。CREATE、OPEN、CLOSE などは Origin で処理され、WAN を通ります。書いてすぐ読むユースケースは、write-around では不利で、write-back（ONTAP 9.15.1 以降）が向くと説明しています。
- 測定との対応: 2026-12-18 の測定では、64 B の新しいファイルを 1 つずつ書く条件で、write-back の fsync（p50 9.18 ms）が write-around（4.56 ms）より長くなりました。「Cache に書いて Origin で読めるまで」は、write-back が 59.21 ms、write-around が 50.67 ms でした。書いてすぐ読むには write-back が向くという記述は、この条件では確かめられていません。
- 2026-12-19 の測定では、Origin に書いて Cache で読むまでが、NFS で p50 19.88 ms（FSx for ONTAP が Origin）、p50 49.5 ms（Google Cloud NetApp Volumes が Origin）でした。

### 遠隔拠点からの読み取り

- 見る点は、Cache とクライアントの距離と、初回アクセス（ミス）の遅延です。WAN の遅延と帯域のコストを減らすことが FlexCache の主な目的と、NetApp は説明しています（上の概要）。
- 測定との対応: AWS と Google Cloud がどちらも東京の組で、VM から FSx for ONTAP への ping は 3.2〜5.6 ms でした（2026-12-19 の測定の開始時。回数は記録していません）。遠隔拠点や、より大きな遅延での値は測っていません。コールドな読み取りのうち LOOKUP と READ が、Origin への往復を含みます（「NFS 読み取りの RPC の内訳」）。往復が長くなれば、これらの時間が増えると予想されますが、確認していません。

## 測定していないこと

<!-- spoke-checked: gcnv -->
<!-- spoke-checked: protocol -->

| 問い | 理由の分類 | 備考 |
|---|---|---|
| Cache と Origin のあいだの通信の中身 | 技術的に難しい | VM から見えないので測っていません。VM のパケットから見えるのは、VM と各 LIF のあいだの通信だけです |
| Google Cloud NetApp Volumes の Cache 側の ONTAP の統計（RPC の時間、`flexcache_per_volume`） | 技術的に難しい | REST は 400、CLI プロキシは `unable to parse command` で取れませんでした。FSx for ONTAP 側は、`flexcache_per_volume` が REST で 404、`statistics` が 403 でした |
| Google Cloud NetApp Volumes の ONTAP のノードまでの往復時間 | 技術的に難しい | Google Cloud NetApp Volumes の NAS 用 LIF が ICMP に応答しません。TCP の接続時間は、ONTAP のノードまでの往復ではない可能性があります |
| 遠隔拠点やより高い遅延での値 | 範囲外 | AWS と Google Cloud がどちらも東京の組での、1 回の測定です |
| 大きなファイルの読み取りとスループット | 時間 | 小さいファイル（4 KiB）の読み取りだけを測りました。スループットは [Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) で追跡しています |
| 10,000 を超えるファイル数、4 KiB 以外のサイズ、並列 32 を超える並列度 | 時間 | 小さいファイルの読み取りは、4 KiB のファイル 10,000 個、並列 1、8、32 だけです |
| プールのスループットを 128 MiB/s 超にした条件 | 技術的に難しい | 512 MiB/s の指定が `resource pool is currently exhausted` で失敗しました |
| QoS が数える操作の種類（約 8,560 RPC/秒が、設定値 8,192 IOPS を超えた理由） | 時間 | 確認していません |
| 1,024 IOPS の条件で、`findfd` などがプールの上限に当たったかの個別の確認 | 時間 | RPC の数 ÷ 時間（約 1,030 RPC/秒）による判定です |
| 64 B の書き込みの見え方で並列度を上げたとき | 時間 | 64 B の測定は並列度 1 です |
| write-back での、大きなファイル、同じファイルへの繰り返しの書き込み、並列度、SMB、小さいファイルの多数の読み取り | 時間 | write-back の測定は、64 B の新しいファイルを NFS で 1 つずつ書く条件だけです |
| 書き込みの見え方（64 B）で `actimeo` を既定値にした NFS、`actimeo=0` 以外のマウントオプションでの NFS | 範囲外 | 64 B の NFS は `actimeo=0` だけです。[Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254) で追跡しています。SMB の約 1 秒の広がりは、`actimeo=0`、`noserverino`、`nosharesock` を試しても変わりませんでした。多数の小さいファイルの読み取りは、`actimeo=0` と既定の両方を測りました |
| 約 1 秒の間隔が `actimeo` に由来するか、SMB の書き手の周期を変えた位相の確認、`closetimeo` などほかの SMB のマウントオプション | 時間 | 2026-12-19 の取得では `actimeo` を変えていません。広がりの形の説明は、周期を変えた確認をしていません |
| 認証なしのクラスタピアを、`cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` で認証ありに変える操作 | 時間 | 両側に同じパスフレーズを置く操作が要るため、実行していません |
| API と CloudFormation で、シークレットのリソースポリシーが無いときの挙動 | 時間 | 測定時のシークレットには、ポリシーがありました |
| AWS の API が available になるまでの時間の幅（4〜12 分）の原因 | 時間 | AWS の API の状態更新の間隔は、公開文書で確認していません |
| ONTAP から作った SVM ピアが、AWS の describe に現れる条件 | 時間 | 観察時間が記録にある 2 条件（約 5 分、2 分 45 秒）では現れませんでした |
| Origin 側（FSx for ONTAP）の Kerberos、`smbclient` の Kerberos | 時間 | Kerberos は Cache だけを測りました |
| AD 参加に必要な最小のポートの集合 | 時間 | 15 種類を一括で許可した状態でだけ確認しました |
| AD 参加後に `smbclient` のサーバー側の遅延の合計が増える理由 | 時間 | 確認していません |
| 複数ドメインと信頼関係、AD 参加の SMB での大きな負荷 | 範囲外 | 1 つのドメインで、64 B の測定だけです |
| Google Cloud NetApp Volumes を Origin とする向きでの SMB、並列度、64 B 以外のサイズ、Cache への書き込み自体の時間（Origin への転送を含む） | 時間 | NFS の 64 B で、書き込みの完了後から測り始めた値だけです |
| Cache 側の FPolicy・監査 | 範囲外 | [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) で追跡しています |
| 他のリージョン、他のサービスレベル、SnapMirror | 範囲外 | |

## 関連ドキュメント

| ドキュメント | 内容 |
|---|---|
| [S3 Access Point の書き込みが Cache で見える時間](flexcache-s3ap-visibility.md) | FSx for ONTAP どうし、VPC ピアリング、同一サブネットのクライアントでの測定 |
| [継承の検証記録](flexcache-security-style-inheritance.md) | Cache 作成時のセキュリティスタイルの継承（FSx for ONTAP どうし） |
| [スクリーンショット付きの構築手順](crosscloud-flexcache-setup-procedure.md) | この構成を、Google Cloud のプロジェクトの作成から撤去まで、画面付きで組む手順 |
| [全方向比較](cross-protocol-directions.md) | S3 / NFS / SMB の書き込みと読み取りの全方向 |
| [検証状況](../verification-status.md) | 主張ごとの段階 |
| [他クラウドとの接続経路](../multi-cloud-connectivity.md) | AWS と他クラウドの間の経路 |

---

<!-- lang-switcher:start -->
🌐 [日本語](flexcache-gcnv-data-path.md) | [English](../../en/verification/flexcache-gcnv-data-path.md) | [🏠 リポジトリトップ](../../../README.md)
<!-- lang-switcher:end -->
