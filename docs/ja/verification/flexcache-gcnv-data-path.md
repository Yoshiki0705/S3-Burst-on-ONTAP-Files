# 検証記録 — Google Cloud NetApp Volumes を Cache とする FlexCache のデータ経路（NFS・SMB・S3 Access Points）

<!-- lang-switcher:start -->
🌐 [日本語](flexcache-gcnv-data-path.md) | [English](../../en/verification/flexcache-gcnv-data-path.md) | [🏠 リポジトリトップ](../../../README.md)
<!-- lang-switcher:end -->

Amazon FSx for NetApp ONTAP（以降 FSx for ONTAP）を Origin、Google Cloud NetApp Volumes（GCNV）の ONTAP モードを Cache とする FlexCache を、AWS と Google Cloud の間の HA VPN 越しに組み、Origin への書き込みが Cache でいつ読めるようになるかを測った記録です。あわせて、ピアの作成経路、Cache の write-back、SMB で待ち受けたときの値の広がりの原因、クライアントから各 LIF までの往復時間も測りました。FlexCache は、遠隔のボリューム（Origin）のデータを、手元のボリューム（Cache）にキャッシュする ONTAP の機能です。p50 は、30 回の測定値を小さい順に並べた中央の値です。LIF は、SVM がクライアントに見せるネットワーク上の接続先（IP アドレスを持つ論理インターフェース）です。fsync は、書いたデータをストレージへ確定させる OS の呼び出しです。SVM は ONTAP のストレージ仮想マシン、クラスタピアと SVM ピアは、2 つの ONTAP クラスタと 2 つの SVM の間の接続関係です。write-around は Cache への書き込みを Origin に転送して確定させる既定の動作、write-back は Cache で先に受け付ける動作です。cifs.ko は Linux カーネルの SMB クライアントです。AWS のドキュメントが挙げる FlexCache の対応構成に、この組み合わせは含まれません。AWS と Google Cloud をまたぐ FlexCache を検討している人に向けて、実機で動いた範囲と、動かすために必要だった設定を残します。

FSx for ONTAP どうしの測定は[S3 Access Point の書き込みが Cache で見える時間](flexcache-s3ap-visibility.md)にあります。接続経路、クライアント、読み方が違うため、値は同じ表に並べず、リンクだけを張っています。

## 結論

次の値は、AWS ap-northeast-1 の FSx for ONTAP（Origin）と Google Cloud asia-northeast1 の GCNV（Cache）を HA VPN でつないだ構成の値です。各値は、2 つの測定日のどちらかの 1 回の実施で観測しました。64 B のファイル、並列度 1、n=30 は共通です。測定日と ONTAP のバージョンは「測定条件」の表に分けて書きました。日付は日本時間です。ただし 2026-12-17 の測定は、時刻の基準を記録していません。一般化しません。

| 知りたいこと | 答え |
|---|---|
| Origin への書き込みが Cache で読めるまでの時間 | Origin への書き込みが Cache で、NFS と SMB のどちらでも数十 ms で見えました（NFS で p50 21.7 ms、SMB で p50 48.9 ms。「測定の値」の行 1 と行 4。2026-12-17） |
| S3 Access Points で書いたオブジェクトが Cache で見えるまでの時間 | Cache の NFS で p50 12.5 ms（UNIX の root）、Cache の SMB で p50 25 ms（`WINDOWS` の識別情報）（「測定の値」の行 3 と行 6。2026-12-17） |
| Cache に書いたときに、Origin で読めるまでの時間 | Origin に転送され、Origin の NFS で p50 34.5 ms、SMB で p50 26.3 ms で読めた（「測定の値」の行 2 と行 5。2026-12-17） |
| SMB の値を引用するとき | 読み方で p50 が変わる。2026-12-17 は 25〜548 ms、2026-12-18 は 37〜532 ms。読み方を併記する |
| SMB で約 1 秒に広がる原因 | Linux の SMB クライアント（cifs.ko）が、存在しない名前を 1 秒ごとにしか確認し直さないことで説明できる。サーバー側の寄与がないことまでは示していない。マウントオプションを変えても変わらなかった（2026-12-18） |
| Cache を write-back にすると書き込みは短くなるか | 短くならなかった（64 B の新しいファイルを 1 つずつ書く条件）。fsync が返るまでの p50 は 9.18 ms（write-back）と 4.56 ms（write-around）（2026-12-18） |
| AWS 側のピアの作成経路 | AWS の API、コンソール、CloudFormation のどれでも作れ、GCNV と組めた。SVM ピアは GCNV 側の承認が要った。違いは「ピアの作成経路の比較」（2026-12-18） |
| 認証なしのクラスタピア | 作れたのは ONTAP の CLI だけ。AWS の API と CloudFormation は、`PassphraseSecretArn` を省くと失敗した。戻す順序は「認証なしのクラスタピアと認証必須への戻し方」（日本時間 2026-12-19 の 0 時台。UTC では 12-18） |
| クライアントから LIF までの往復時間 | FSx for ONTAP の NFS 用 LIF への ping は平均 3.95 ms。GCNV の NAS 用 LIF は ICMP に応答しなかった（2026-12-18） |
| この構成を組むとき | 順序と前提は「設計時の考慮事項」、つまずいた点は「つまずきと回避」 |
| ここに書いていない条件の値 | 並列度、64 B より大きいファイル、他のリージョン、Active Directory 参加の SMB などは、この測定では答えられない。「測定していないこと」の表を参照 |

## 設計時の考慮事項

この構成を組むときに、先に決めておく項目です。測定で確かめた項目と、AWS・GCNV・NetApp のドキュメントの記述に基づく項目があり、後者は行の中に出典を書きました。

### 構築の順序と前提

| 項目 | 内容 |
|---|---|
| 構築の順序（ピアリングは最後） | プライベート サービス アクセス（範囲は /20）→ ストレージ プール（ONTAP モード）→ HA VPN（ゲートウェイ、ピア ゲートウェイ、Cloud Router、トンネル 4 本、BGP）→ Cloud Router のカスタム アドバタイズにプライベート サービス アクセスの範囲を追加 → ピアリング |
| クラスタピアのパスフレーズ | AWS が発行する値ではない。AWS 側には Secrets Manager のシークレットの ARN（`PassphraseSecretArn`）で渡し、同じ値を Google の Secret Manager にも置いた。GCNV 側の `-generate-passphrase` は 1 時間で失効し、値が画面に出るため採らなかった |
| AWS 側のピアの作成手段 | AWS の API、コンソール、CloudFormation のどれでも作成でき、GCNV と組めた。どの経路でも、ONTAP の CLI では作っていない。経路ごとの違いは次の節。ONTAP REST は、認証のないピアを許可する設定の変更と、削除前の確認にだけ使った |
| GCNV 側のピアの作成手段 | ONTAP REST（Google のプロキシ API）で作成する。理由は「つまずきと回避」の `cluster peer create` の行 |
| Cache（FlexCache）の最小サイズ | GCNV 側で 100 GB。これを下回るとジョブが失敗し、エラーに最小値が出る |
| Origin の atime 更新 | GCNV のドキュメントが、Origin 側で無効にすることを要求している。元から無効だったのは UNIX ボリューム。新しい NTFS ボリュームでは、`volume modify -atime-update false` を実行して無効にした |
| GCNV の SVM のエクスポートポリシー | 既定ではルールが 0 件。NFS で読むには、クライアントの範囲を許可するルールを足す |
| SMB の構成 | GCNV の ONTAP モードで、workgroup モードの CIFS サーバー、ローカルユーザー、共有を、REST プロキシ経由で作れた。1 つの SVM に作れる CIFS サーバーは 1 つで、2 つ目は ONTAP のエラーになった。Origin と Cache のどちらも、workgroup のローカルユーザーの NTLM で、Active Directory なしでマウントできた |
| FSx for ONTAP 側の S3 Access Points | `WINDOWS` の識別情報（ワークグループのローカルユーザー）でアクセスポイントを作成でき、NTFS ボリュームに PutObject できた。FSx for ONTAP の REST でローカルユーザーを扱うパスは `/api/protocols/cifs/local-users` |
| Cache への書き込み | 既定では write-around（Origin に転送されて確定）で動いた。write-back にする要件は「write-back の要件と作り方」 |
| NTFS の Origin の Cache のセキュリティスタイル | `ntfs` になった（GCNV を Cache、FSx for ONTAP を Origin とする組み合わせで 1 回観測）。FSx for ONTAP どうしの観測は[継承の検証記録](flexcache-security-style-inheritance.md)にある |

### ピアの作成経路の比較

AWS 側のクラスタピアと SVM ピアを、AWS の API、コンソール、CloudFormation の 3 つの経路でそれぞれ 1 回作りました（2026-12-18、`AllowedSvmMode` は `ALL`、`PassphraseSecretArn` あり）。入力項目の必須は AWS のドキュメントの記述（2026-12-18 に全文を読んだ）で、そのほかは観測です。所要時間は「測定結果」の「ピアの所要時間」にあります。

| 項目 | AWS の API | コンソール | CloudFormation |
|---|---|---|---|
| クラスタピアの入力項目 | `FileSystemId`、`PeerAddresses`、`AllowedSvmMode`、`PassphraseSecretArn`。API リファレンスでは `AllowedSvmMode` と `PassphraseSecretArn` を含む | ローカルのファイルシステム、クラスター間 IP、パスフレーズのシークレット ARN の 3 つ。`AllowedSvmMode` の欄はなく、作成後の値は `ALL` | `AWS::FSx::ClusterPeer` は `AllowedSvmMode` が必須、`PassphraseSecretArn` が任意とリファレンスに読める |
| SVM ピアの入力項目 | `StorageVirtualMachineId`、`PeerSvmName`、`Applications` | ローカルのファイルシステムと SVM、ピアの SVM 名、アプリケーション（1 つ以上）。ピアのクラスター名の欄もある | `StorageVirtualMachineId`、`PeerSvmName`、`Applications` |
| 順序を間違えたときの失敗 | SVM ピアを作る前にクラスタピアが無いと、BadRequest が同期で返る | 入力不足は項目ごとのメッセージ。作成後の失敗は赤いフラッシュだけが出て、理由は describe で見る | GCNV 側のクラスタピアを作らずにデプロイした 1 回目は、SvmPeer が CREATE_FAILED（`(no access)`）になりロールバックした。GCNV 側を先に作った 2 回目は 52 秒で成功した |
| 削除 | AWS 側で SVM ピアを消すと、GCNV 側の SVM ピアも消える。GCNV 側のクラスタピアは残り、REST で消す必要がある | コンソールでは削除していない | スタックを削除すると、FSx for ONTAP 側の SVM ピアとクラスタピアの両方が消える。GCNV 側のクラスタピアは残り、REST で消す必要がある（API で消したときと同じ） |
| テンプレートの検査 | 該当なし | 該当なし | cfn-lint 1.56.2 は `AWS::FSx::ClusterPeer` を収録しておらず E3006 を返す。`aws cloudformation validate-template` は通る |

AWS のユーザーガイドは、「全 SVM を許可していれば、SVM ピアは承認なしで有効になる」と書いています。FSx for ONTAP 側から作ったときは、どの経路でも GCNV 側の承認が要りました。

### `AllowedSvmMode` の動作

取りうる値は `ALL`、`NONE`、`SPECIFIED` です。`SPECIFIED` は `AllowedSvmIds` が必須です（API リファレンスで確認）。クラスタピアの describe は、どの値でも `AllowedSvmMode` を返しました。次の表は、値ごとに SVM ピアを 1 回ずつ作った結果です（2026-12-18）。

| `AllowedSvmMode` | FSx for ONTAP 側から AWS の API で作る SVM ピア | GCNV 側から ONTAP で作る SVM ピア |
|---|---|---|
| `ALL` | 作成できた | 約 10 秒で peered（承認なし） |
| `SPECIFIED`（FSx for ONTAP の SVM を含む） | 作成できた | 約 7 秒で peered（承認なし） |
| `NONE` | 作成できた | GCNV 側が initiated、FSx for ONTAP 側が pending のまま。拒否のエラー文は出なかった |
| `SPECIFIED`（FSx for ONTAP の SVM を含まない） | 作成できた | GCNV 側が initiated、FSx for ONTAP 側が pending のまま。拒否のエラー文は出なかった |

`AllowedSvmMode` が決めるのは、相手側の ONTAP から作る SVM ピアの要求を、承認の手順なしで受け入れるかどうかです。FSx for ONTAP 側から AWS の API で作る要求には影響しませんでした。

### 認証なしのクラスタピアと認証必須への戻し方

`cluster peer policy` の `is-unauthenticated-access-permitted`（以下、ピア認証の設定）を true にしたときだけ、認証なしのクラスタピアを作れます。開始前は、FSx for ONTAP と GCNV のどちらも false（`is-unencrypted-access-permitted` は true）で、FSx for ONTAP のクラスタピアは 4 件あり、すべて認証ありでした。この節の測定は、日本時間の 2026-12-19 の 0 時台です（UTC では 12-18）。経路ごとの結果（各 1 回）は次のとおりです。

| 経路 | 認証なしのクラスタピアを作れるか |
|---|---|
| ONTAP の CLI（FSx for ONTAP は ONTAP REST、GCNV は CLI プロキシ）の `-no-authentication true` | 作れた。ピア認証の設定が false のときは拒否されるので、両側のピア認証の設定を true にする必要がある |
| AWS の API | `PassphraseSecretArn` を省くと、SDK（boto3）が送信前に `ParamValidationError` で拒否した。SDK の検証を切って送ると、サービスが `BadRequest: ... Member must not be null` を返した |
| CloudFormation | `PassphraseSecretArn` を省くと、4 秒で CREATE_FAILED（リファレンスは任意と読める） |
| GCNV の REST | 認証の項目を省くと、ONTAP がパスフレーズを自動生成する。`authentication.in_use=none` を指定すると 400 |

認証なしのピアは、AWS の API の `AuthenticationStatus` に State も InUse も無く、`AllowedSvmMode` は null になります。AWS の API に現れるまで 1〜2 分でした（1 回の観測）。

ピア認証の設定を false に戻す操作は、認証なしのクラスタピアが 1 つでも残る間は拒否されます。拒否の条件は、認証なしのクラスタピアが残っているかどうかだけでした。戻す順序は次の 4 段です（各段 1 回）。

1. Cache を削除する（unmount、offline、delete）。
2. AWS の API で SVM ピアを削除する（約 30 秒）。
3. AWS の API で、認証なしのクラスタピアを削除する（10 秒）。
4. FSx for ONTAP のピア認証の設定を false に戻す。ここで成功した。

1 と 2 の後は、まだ拒否されました。GCNV 側のピア認証の設定も、認証なしのピアが残る間は同じ文で拒否され、GCNV 側のピアを REST で削除すると false に戻せました。拒否文が示す別の道（`cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` でピアを認証ありに変える）は、実行していません。ピア認証の設定は、測定後に元の値（false）へ戻しました。

### write-back の要件と作り方

write-back にした Cache は、書き込みを Origin に確定する前に Cache で受け付けます。ONTAP のドキュメントの記述と、GCNV での作り方は次のとおりです。出典は、docs.netapp.com の FlexCache write-back の[概要](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-overview.html)、[有効化手順](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-writeback-enable-task.html)、[ガイドライン](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-guidelines.html)、[アーキテクチャ](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-architecture.html)、[前提条件](https://docs.netapp.com/us-en/ontap/flexcache-writeback/flexcache-write-back-prerequisites.html)の 5 ページで、2026-12-18 と 2026-12-19 に全文を読みました（ページごとの日は記録していません）。

| 項目 | 内容 |
|---|---|
| 要件 | ONTAP 9.15.1 以降（概要）。advanced 権限が要る。作成時の `-is-writeback-enabled true`、または `volume flexcache config modify` で有効にする。削除するときは、先に無効にする（有効化手順） |
| バージョンの推奨 | 9.15.1 は本番の負荷には勧められていない。9.17.1P1 以降を、Origin と Cache の両方で推奨している（前提条件、ガイドライン） |
| 自動で write-around に戻る条件 | Origin ボリュームの空きが 20% 以下になると、write-around に自動で切り替わる（ガイドライン） |
| NFSv3 での反映 | 別の Cache からのアクセスがあったとき、またはファイルが 2 分以上アイドルのとき（最大 5 分）に Origin へ反映される（アーキテクチャ） |
| 切断時の扱い | write-back の Cache が排他ロックの委任（ファイル単位で Cache に渡す書き込みの権限）を持つファイルは、Cache が Origin から切断されると、どの拠点からも読み取りが止まる。長く切断されたとき、管理者が Origin でその委任を手動で取り消すと、切断した Cache の未反映データは失われる（アーキテクチャ）。Cache の障害で未反映データが失われるかは、読んだページに記述を見つけられていない |
| GCNV の gcloud での作成 | `gcloud netapp volumes create ... --cache-parameters ... write-back-enabled=true` は、ONTAP モードのプールでは拒否された。エラーは `INVALID_ARGUMENT: cannot create volume in ONTAP Mode storage pool via the GCNV Create Volume API. Use the ONTAP Mode API ...` |
| GCNV の CLI プロキシでの作成 | `gcloud netapp storage-pools execute` で、コマンドの先頭に `set -privilege advanced;` と空白 1 つを付けると、`volume flexcache create ... -is-writeback-enabled true` が通った。作成は約 17 秒。Origin 側の設定は不要だった |

write-back の測定値は「測定結果」の「write-back の書き込み時間」にあります。

### 削除の順序

Cache、SVM ピア、クラスタピアは、この順に削除します（2026-12-18）。Cache が残ったまま SVM ピアを削除すると、AWS の API は要求を受理し、非同期に ONTAP のエラー 9896084 で拒否されます。SVM ピアが残ったままクラスタピアを削除すると、BadRequest が同期で返ります。

## つまずきと回避

| 症状 | 原因 | 回避と確認したこと |
|---|---|---|
| GCNV 側で `cluster peer create` が CLI プロキシから使えない | `cluster peer create` が対話入力を要する | ONTAP REST（Google のプロキシ API）で作った |
| REST のプロキシが 400 を返す | `fields=` に ONTAP のパスを渡した | `fields=` に ONTAP のパスを渡さない。REST の本文は `{"body": {...}}` で包み、応答も `body` で包まれて返る |
| AWS の API で、SVM ピアの State が作成後しばらく INITIATED のまま | 確認していない | その間も、ONTAP（FSx for ONTAP の REST と、GCNV の `vserver peer show`）では peered だった。FSx for ONTAP のコンソールでは PEERED と表示された。INITIATED から PEERED に変わるまでの時間は測っていない（1 回観測） |
| ONTAP から作った SVM ピアが、AWS の describe に現れない | 確認していない | GCNV 側から ONTAP で作った SVM ピアは、観察時間が記録にある 2 条件（約 5 分、2 分 45 秒）で、AWS の describe に現れなかった。AWS 側の状態を確かめたいときは、AWS の API で作る |
| Cache の作成ジョブが失敗した（20 GB） | 最小サイズ 100 GB を下回った | 100 GB 以上で作る |
| 同じ名前の Cache を、削除や失敗の直後に作り直せない | 失敗した、または削除した直後の名前は 180 秒間は再利用できない | 別の名前にするか、180 秒待つ |
| write-back の Cache を作ると、`unable to parse command` になる | advanced 権限で実行していない | CLI プロキシのコマンドの先頭に `set -privilege advanced;` と空白 1 つを付ける |
| gcloud で write-back の Cache を作ると `INVALID_ARGUMENT` になる | ONTAP モードのプールには、GCNV の Create Volume API では作れない | CLI プロキシで作る（「write-back の要件と作り方」） |
| 認証なしのクラスタピアを作ると拒否される | `cluster peer policy` が認証なしのアクセスを許可していない。エラーは `Creation of an unauthenticated peering relationship is currently forbidden.` | 両側のピア認証の設定（`is-unauthenticated-access-permitted`）を true にする |
| ピア認証の設定を false に戻せない | 認証なしのクラスタピアが残っている。ONTAP エラー 4653209 の全文（文中の 2 つの改行は空白にして 1 行で書く）は `Cannot change the policy to require authenticated peering while any unauthenticated relationships exist. Command to list incompatible cluster peer relationships: cluster peer show -auth-status-admin no-authentication Command to authenticate a cluster peer relationship: cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` | 認証なしのクラスタピアを削除してから、ピア認証の設定を false に戻す。順序は「認証なしのクラスタピアと認証必須への戻し方」 |
| SMB で待ち受けると、p50 が約 500 ms、範囲が約 1 秒に広がる | cifs.ko が、存在しない名前を 1 秒ごとにしか確認し直さないことで説明できる | `os.listdir()` で名前が出るのを確かめてから open する。マウントオプションでは変わらない（「SMB の約 1 秒の広がりの原因」） |
| 名前が `san` の LIF に NFS でマウントすると、応答が返らずに止まる | 確認していない | NAS 用の LIF は、名前が `ilbnas` のもの |
| `gcloud netapp storage-pools execute` が 0 件を返す | `--location` にリージョンを渡した | `--location` にゾーンを渡す |
| ping が、FSx for ONTAP の NFS 用 LIF と GCNV の NAS 用 LIF のどちらにも通らない（クライアント VM から 5 回、100% 損失。2026-12-17） | FSx for ONTAP 側は、セキュリティグループが ICMP を許可していたのが GCNV のプライベート サービス アクセスの範囲だけで、VM の範囲を許可していなかった | セキュリティグループでクライアント VM の範囲にも ICMP を許可すると、FSx for ONTAP の LIF には通った（2026-12-18、100 回、損失 0%）。GCNV の NAS 用 LIF は、5 回とも応答せず、理由は確認していない。GCNV の LIF までの時間は、TCP 2049 の接続時間で測る |
| cfn-lint が `AWS::FSx::ClusterPeer` に E3006 を返す | cfn-lint 1.56.2 が、このリソースタイプを収録していない | `aws cloudformation validate-template` は通る |

## 測定結果

### 測定条件

| 項目 | 2026-12-17 | 2026-12-18 |
|---|---|---|
| 対象の測定 | 「測定の値」の行 1〜6、「SMB の読み方で変わる値」 | 「往復時間」、「write-back の書き込み時間」、「SMB の約 1 秒の広がりの原因」、「ピアの所要時間」。認証なしのクラスタピアの測定は、日本時間で 2026-12-19 の 0 時台（UTC では 12-18） |
| Origin 側のリージョン | AWS ap-northeast-1（東京） | 同じ |
| Cache 側のリージョン | Google Cloud asia-northeast1（東京） | 同じ |
| Origin の ONTAP | FSx for ONTAP、SINGLE_AZ_1、**ONTAP 9.18.1P6**。SVM に UNIX ボリュームと NTFS ボリュームを 1 本ずつ | FSx for ONTAP、SINGLE_AZ_1、**ONTAP 9.19.1P4D3** |
| Cache の ONTAP | GCNV のストレージ プール（Flex サービスレベル、Unified、ゾーナル、**ONTAP モード**、1,024 GiB）上の FlexCache ボリューム。バージョンの記録なし | 同じ構成のプールで **ONTAP 9.19.1P5**。Cache は 100 GB |
| 接続 | HA VPN（Google Cloud）と AWS の仮想プライベートゲートウェイ。トンネル 4 本（AWS の VPN 接続 2 本 × 2）、BGP。Cloud Router の ASN は 65010、AWS 側は 64526 | 同じ |
| クライアント | Google Compute Engine の e2-small（Debian 12）、default VPC | 同じ。カーネルは Debian 6.1.0-58 |
| マウント | NFSv3（`actimeo=0`）、SMB は cifs.ko の `vers=3.0,cache=none`。マウントの全オプションは記録していない | NFSv3（`actimeo=0`）、SMB は `vers=3.0,cache=none`。`/proc/mounts` には既定値の `actimeo=1,closetimeo=1,serverino,soft` が付いた。2026-12-17 の全オプションは記録がなく、同一とは言えない |
| SMB の認証 | workgroup のローカルユーザーの NTLM（Active Directory なし） | 同じ |
| オブジェクトサイズ | 64 B | 同じ |
| 並列度 | 1 | 同じ |
| 試行回数とタイムアウト | n=30、タイムアウト 0 件 | n=30（往復時間とピアの測定は、各行に書いた回数）。write-back の測定はタイムアウト 0 件 |
| 測定対象 | Origin への書き込みが Cache で読めるまでの時間。逆向き（Cache への書き込みが Origin で読めるまで）も測った | 上の「対象の測定」のとおり |

日付は日本時間です。ただし 2026-12-17 の測定は、時刻の基準を記録していません。各値は、2 つの測定日のどちらかの 1 回の実施で観測しました（往復時間の TCP 接続と write-back の fsync は 2 回実施し、write-back の表には 1 回目の値を載せています）。2 つの測定日の値を並べて比べるときは、Origin の ONTAP のバージョンが違う（9.18.1P6 と 9.19.1P4D3）ことを確かめてください。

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
| TCP 2049 の接続と切断（1 回目） | GCNV の NAS 用 LIF | 100 | 1.09 | 1.44 | 1.61 | 11.48 |
| TCP 2049 の接続と切断（1 回目） | FSx for ONTAP の NFS 用 LIF | 100 | 3.87 | 4.70 | 4.74 | 11.99 |
| TCP 2049 の接続と切断（2 回目） | GCNV の NAS 用 LIF | 100 | 1.20 | 1.65 | 1.86 | 7.50 |
| TCP 2049 の接続と切断（2 回目） | FSx for ONTAP の NFS 用 LIF | 100 | 3.78 | 4.56 | 4.61 | 11.76 |

GCNV の NAS 用 LIF への ICMP ping は、5 回とも応答がありませんでした。

- 「測定の値」の行 1（Origin の NFS で書く → Cache の NFS、p50 21.7 ms。ONTAP 9.18.1P6）は、FSx for ONTAP への ping の平均 3.95 ms（ONTAP 9.19.1P4D3）の約 5.5 倍です。NFS の何回の往復で構成されるかは、パケットを取っていないので分けられません。
- GCNV の NAS 用 LIF への TCP の接続時間は、FSx for ONTAP の NFS 用 LIF の約 3 分の 1 でした。LIF の名前は `ilbnas` で、内部ロードバランサを思わせます。接続を受けるのが ONTAP のノードより VM に近い箇所だとすると、この値は ONTAP のノードまでの往復ではありません。この点は確認していません。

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

判定は次のとおりです。広がりは、Linux の SMB クライアントである cifs.ko が、存在しない名前を 1 秒に 1 回しかサーバーに問い合わせないことで説明できます。サーバー側の寄与がないことまでは示していません。Origin も Cache も ONTAP の CIFS サーバーなので、この対照ではサーバー側の寄与を分離できません。

- 機構: upstream の Linux v6.1 の `fs/cifs/dir.c` にある `cifs_d_revalidate` は、存在しない名前（negative dentry）を固定の 1 秒で再検証し、`actimeo` を参照しません（2026-12-18 に読んだ）。測定した VM のカーネルは Debian 6.1.0-58 で、このソースとの差分は確認していません。読んだソースと VM のカーネルが同じ挙動かは未確認です。
- 値の形: p50 約 500 ms は、1 秒周期の半分です。値が約 43 ms ずつ増えて折り返す形は、書き手の周期（約 3.04 秒）と待ち受けの周期（1 秒）の位相のずれで説明できます。書き手の周期を変えた確認はしていません。
- 回避: Cache への反映は、`listdir` か `smbclient` で待てば、数十 ms で見えます。

### ピアの所要時間

条件: 2026-12-18、ONTAP 9.19.1P4D3（FSx for ONTAP）と 9.19.1P5（GCNV）、`AllowedSvmMode` は `ALL`、`PassphraseSecretArn` あり、各経路 1 回。

| 経路 | 作成の呼び出しが返るまで | クラスタピアが available、認証 ok になるまで | SVM ピア: GCNV 側で承認してから、PEERED を確認するまで |
|---|---|---|---|
| AWS の API | 0.3 秒 | 約 10 分（GCNV 側が Available になった後） | 承認の後、16:43 は INITIATED、16:46 に PEERED（確認は分単位） |
| コンソール | 記録なし | 約 3 分 49 秒 | 47 秒 |
| CloudFormation | 記録なし | 70 秒以内（確認の開始が遅れた上限） | 約 5 分 |

- 到達時間のばらつき（クラスタピアの 3〜10 分、SVM ピアの 47 秒〜5 分）の原因は確認していません。`AllowedSvmMode` の 4 回の測定では、クラスタピアが available になるまで 10〜50 秒でした。GCNV 側を AWS 側の何秒後に作ったか、直前にピアを削除したかが影響する可能性はありますが、分けて測っていません。
- AWS の API の SVM ピア（日本時間 2026-12-18）は、作成が 16:40:17、GCNV 側の承認が 16:41:36 でした。AWS の API で State を確認したのは 16:43（INITIATED）と 16:46（PEERED）の 2 回だけで、PEERED になった時刻は 16:43 から 16:46 の間としか分かりません。作成からは 6 分以内、承認からは 5 分以内です。
- GCNV 側から ONTAP で作った SVM ピアは、約 7〜10 秒で peered になりました（`ALL` と、`SPECIFIED` で SVM を含む場合）。AWS の describe には、観察時間が記録にある 2 条件（`NONE` で約 5 分、`SPECIFIED` で SVM を含む場合に 2 分 45 秒）で現れませんでした。
- 認証なしのクラスタピアは、作成から AWS の API に現れるまで 1〜2 分でした。「認証必須への戻し方」の 4 段のうち、SVM ピアの削除は約 30 秒、クラスタピアの削除は 10 秒でした。

### 2 台のクロック

行 3 と行 6 は、2 台の VM の時刻を突き合わせた値です。両方とも chrony で NTP に同期しており、自分の NTP 源との差は 1 ms 未満と表示されました。NTP の誤差そのものは測っていないため、数 ms の誤差を見込んでください。クロックの列が違う行どうし（同一 VM の行と 2 台の行）を比べるときは、この誤差と、読み方の列の違いを確かめてください。

## 測定していないこと

<!-- spoke-checked: gcnv -->
<!-- spoke-checked: protocol -->

| 問い | 理由の分類 | 備考 |
|---|---|---|
| NFS の 1 回の読み取りが何回の往復で構成されるか | 時間 | クライアントから FSx for ONTAP の LIF までの往復時間は測りました。パケットを取っていません |
| GCNV の ONTAP のノードまでの往復時間 | 技術的に難しい | GCNV の NAS 用 LIF が ICMP に応答しません。TCP の接続時間は、ONTAP のノードまでの往復ではない可能性があります |
| 遠隔拠点やより高い遅延での値 | 範囲外 | AWS と Google Cloud がどちらも東京の組での、1 回の測定です |
| 並列度を上げたとき、大きなファイルのとき、スループット | 時間 | 並列度 1、64 B のファイルです。スループットは [Issue #252](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/252) で追跡しています |
| write-back での、大きなファイル、同じファイルへの繰り返しの書き込み、並列度、SMB | 時間 | write-back の測定は、64 B の新しいファイルを NFS で 1 つずつ書く条件だけです |
| write-back の Cache に障害が起きたときの未反映データ | 範囲外 | データを失う操作のため、実行していません |
| `actimeo` を既定値にした NFS、`actimeo=0` 以外のマウントオプションでの NFS | 範囲外 | NFS は `actimeo=0` だけです。[Issue #254](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/254) で追跡しています。SMB の約 1 秒の広がりは、`actimeo=0`、`noserverino`、`nosharesock` を試しても変わりませんでした |
| SMB の書き手の周期を変えた位相の確認、`closetimeo` などほかの SMB のマウントオプション | 時間 | 約 1 秒の広がりの形の説明は、周期を変えた確認をしていません |
| 約 1 秒の広がりに、ONTAP の CIFS サーバー側の寄与がないこと | 時間 | Origin も Cache も ONTAP の CIFS サーバーで、待ち受けの方法を変えた対照ではサーバー側を分離できません |
| 認証なしのクラスタピアを、`cluster peer modify -cluster <cluster-name> -auth-status-admin use-authentication` で認証ありに変える操作 | 時間 | 両側に同じパスフレーズを置く操作が要るため、実行していません |
| ONTAP から作った SVM ピアが、AWS の describe に現れる条件 | 時間 | 観察時間が記録にある 2 条件（約 5 分、2 分 45 秒）では現れませんでした |
| Cache 側の FPolicy・監査 | 範囲外 | [Issue #240](https://github.com/Yoshiki0705/S3-Burst-on-ONTAP-Files/issues/240) で追跡しています |
| Active Directory 参加の SMB | 範囲外 | workgroup のローカルユーザーの NTLM だけです |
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
