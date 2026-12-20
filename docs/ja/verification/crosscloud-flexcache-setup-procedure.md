# 手順書 — Amazon FSx for NetApp ONTAP と Google Cloud NetApp Volumes の間に FlexCache を組む（スクリーンショット付き）

Amazon FSx for NetApp ONTAP（以降 FSx for ONTAP）を Origin、Google Cloud NetApp Volumes の ONTAP モードを Cache とする FlexCache を、AWS と Google Cloud の間の HA VPN 越しに組むときの、ピアリングと構築の手順です。Google Cloud のプロジェクトの作成から、VPN、クラスタピアと SVM ピア、FlexCache の作成、NFS での確認、撤去までを、画面を見ながら順に追えるようにしました。AWS と Google Cloud をまたぐ FlexCache を、自分の環境で組んでみたい人に向けています。

この文書は手順だけを扱います。Origin への書き込みが Cache で読めるまでの時間、SMB の値の広がり、Active Directory 参加、小さいファイルの読み取りなどの測定値は、[検証記録](flexcache-gcnv-data-path.md)にあります。測定値はここに写していません。FlexCache は、既存のボリューム（Origin）の遠隔キャッシュとなるボリューム（Cache）を作る ONTAP の機能です。Cache が持つのは、実際にアクセスされたデータ（ホットデータ）だけです。Cache にまだないデータは、最初のアクセスで Origin から取得して保存し、2 回目以降の読み取りは Cache が応答します。同じデータを繰り返し読む処理を速くし、WAN の遅延と帯域のコストを減らします。Cache は、別のクラスター、別のリージョン、別のクラウドにも、同じクラスターにも置けます（[ONTAP の FlexCache の説明](https://docs.netapp.com/us-en/ontap/flexcache/index.html)、[FSx for ONTAP の FlexCache の説明](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/using-flexcache.html)）。クラスタピアと SVM ピアは、2 つの ONTAP クラスタと 2 つの SVM の間の接続関係です。AWS のドキュメントが挙げる FlexCache の対応構成に、この組み合わせは含まれません。

## 前提と環境

この手順は、2026-12-17 に 1 つの環境で実際に行った操作の記録です。「検証済み」と言えるのは、その環境でその操作が通ったところまでです。別のリージョン、別のサービスレベル、別の ONTAP のバージョンでの動作は確かめていません。手順の途中に「この実施と後の観測の差」と書いた枠は、2026-12-18 と 12-19 の別の実施で分かったことで、2026-12-17 の記録を直した箇所です。日付はすべて日本時間です。

| 項目 | 内容 |
|---|---|
| 段階 | 検証済み（1 つの環境、1 回の実施の記録。枠の中の補足は別の実施で各 1 回観測） |
| Origin 側 | AWS ap-northeast-1。FSx for ONTAP（SINGLE_AZ_1）。ONTAP のバージョンは 2026-12-17 が 9.18.1P6、2026-12-18 と 12-19 が 9.19.1P4D3 |
| Cache 側 | Google Cloud asia-northeast1。Google Cloud NetApp Volumes のストレージ プール（Flex サービスレベル、Unified、ゾーナル、ONTAP モード、1,024 GiB）。ONTAP のバージョンは 2026-12-17 が記録なし、2026-12-18 と 12-19 が 9.19.1P5 |
| 接続 | Google Cloud の HA VPN と、AWS の仮想プライベートゲートウェイ。トンネル 4 本（AWS の VPN 接続 2 本 × 2）、BGP。Cloud Router の ASN は 65010、AWS 側は 64526 |
| クライアント | Google Compute Engine の e2-small（Debian 12）。Google Cloud の default VPC |
| 測定条件の詳細 | [検証記録の「測定条件」](flexcache-gcnv-data-path.md#測定条件)の表 |
| 作業する人の権限 | Google Cloud は新しいプロジェクトのオーナー。AWS は VPN、Secrets Manager、FSx for ONTAP のピアリングを操作できる権限 |
| 費用 | ストレージ プールを作ると課金が始まります。作成の前に Google Cloud の公式の料金表で確認してください。API の有効化に費用はかかりません |

次の値は、環境ごとに置き換えます。文書内の `<…>` は、この表の値です。

| 置き換える値 | 意味 |
|---|---|
| `<project-id>` | 検証用に新しく作る Google Cloud プロジェクトの ID |
| `<psa-range>` | プライベート サービス アクセスに割り当てる /20 の範囲。AWS 側の VPC と重ならない範囲にします |
| `<zone>` / `<region>` | `asia-northeast1-b` / `asia-northeast1` |
| `<pool-name>` | ストレージ プールの名前 |
| `<fsx-fs-id>` | FSx for ONTAP のファイルシステム ID |
| `<fsx-svm-id>` / `<fsx-svm-name>` | Origin 側の SVM の ID と名前 |
| `<origin-volume>` | Origin のボリューム名 |
| `<peer-cluster-name>` | AWS 側に付ける、Google Cloud NetApp Volumes のクラスタの名前 |
| `<google-svm>` | Google Cloud NetApp Volumes 側の SVM の名前 |
| `<vm-cidr>` | クライアント VM のサブネットの範囲 |

## 全体の流れの表

順序には理由があります。プライベート サービス アクセスを先に作らないと、ストレージ プールを作れません。VPN と範囲の広告を済ませてから、ピアリングを作ります。ピアリングは最後です。

| 段階 | 作業 | 場所 | 画面の例 |
|---|---|---|---|
| A | プロジェクト、API、プライベート サービス アクセス、ストレージ プール | Google Cloud コンソール | 図 1 〜 5 |
| B | HA VPN ゲートウェイ、AWS の VPN 接続、ピア VPN ゲートウェイ、トンネル、BGP、範囲の広告 | Google Cloud コンソールと AWS CLI | 図 6 〜 10 |
| C | LIF の確認、パスフレーズの保存、クラスタピア、SVM ピア | Cloud Shell、AWS API、AWS コンソール | 図 11 〜 16 |
| D | FlexCache の作成、NFS のマウントと確認 | Cloud Shell と VM | 図 17 〜 20 |
| E | 撤去 | 両方 | 図 21 〜 30 |

## 手順 A: Google Cloud の土台

### A-1. 検証用プロジェクトの作成

**操作**

1. Google Cloud コンソールで「プロジェクトの作成」を開き、プロジェクト名を入力して作成します。
2. 作成後、通知の「プロジェクトを選択」で切り替えます。

**確認**

- 組織の配下にプロジェクトができます。課金アカウントは、API の有効化の時点で使える状態になっている必要があります。
- 検証が終われば、プロジェクトごとシャットダウンできます。既存のプロジェクトとは分けておくと、撤去が 1 操作で済みます。

![Google Cloud の「新しいプロジェクト」画面。プロジェクト名の入力欄、プロジェクト ID、組織、親リソース、「作成」ボタンが並ぶ。ID と組織名は伏せてある](../../_assets/images/crosscloud-flexcache-setup-15-create-test-project.png)

*図 1. 「新しいプロジェクト」の画面（英語表示）。名前を入力して「作成」を押します。プロジェクト ID は作成後に変えられないと画面に書いてあります。画面の名前は既定値で、この手順の名前ではありません。*

### A-2. NetApp Volumes API の有効化

**操作**

1. Marketplace の NetApp Volumes のページで「有効にする」を押します。
2. 左のナビゲーションで「ストレージ プール」を開きます。

**確認**

- ストレージ プールの一覧が 0 件で表示されます。

![NetApp Volumes のストレージ プール一覧。表の見出し（ステータス、名前、ロケーション、サービスレベル、モード、容量）だけがあり、行は空](../../_assets/images/crosscloud-flexcache-setup-16-enable-netapp-volumes-api.png)

*図 2. API を有効にした直後の「ストレージ プール」一覧（英語表示）。プールは 0 件です。*

### A-3. プライベート サービス アクセスの設定

**操作**

1. 「ストレージ プールを作成」の画面で、ネットワークに `default` を選びます。「プライベート サービス アクセスの接続が必要」と表示されたら、「接続を設定」を押します。
2. IP 範囲は「自動的に割り振られた IP 範囲を使用」（/20）を選んで続行します。
3. 「接続を作成」を押します。

**確認**

- 割り当てられた範囲が、AWS 側の VPC と重ならないことを確かめます。この範囲を `<psa-range>` として、後の手順で Cloud Router から AWS に広告します。

![「プライベート サービス アクセスの接続を作成」のパネル。「Service Networking API の有効化」が済み、「IP 範囲の割り当て」で自動割り振りが選ばれ、「続行」ボタンがある](../../_assets/images/crosscloud-flexcache-setup-18-configure-private-service-access.png)

*図 3. ストレージ プールの作成画面から開く、プライベート サービス アクセスの設定パネル（英語表示）。手順 2 の「Allocate an IP range」で自動割り振りを選んだ状態です。*

> **この実施と後の観測の差（プライベート サービス アクセス）**: この手順はコンソールで行いました。コンソールで作った接続では、カスタムルートのインポートとエクスポートが最初から有効でした。コマンドラインで作る場合は、サービスに `netapp.servicenetworking.goog` を指定します。2026-12-18 の実施で `servicenetworking.googleapis.com` だけで作った接続は、プールの作成が「Setup/Configure Private Service Access (PSA) Peering」で 2 回失敗しました。同じ実施では、ピアリング `sn-netapp-prod` のカスタムルートのインポートとエクスポートを、次のコマンドで有効にしました。
>
> ```bash
> gcloud compute addresses create <psa-range-name> --global --purpose=VPC_PEERING \
>   --addresses=<psa-range-start> --prefix-length=20 --network=default
> gcloud services vpc-peerings connect --service=netapp.servicenetworking.goog \
>   --ranges=<psa-range-name> --network=default
> gcloud compute networks peerings update sn-netapp-prod --network=default \
>   --import-custom-routes --export-custom-routes
> ```
>
> コンソールの「接続を作成」が内部で何を作るかは確認していません。

### A-4. ストレージ プールの作成（ONTAP モード）

**操作**

1. 「ストレージ プールを作成」で、名前、リージョン `asia-northeast1`（東京）、サービスレベル Flex を選びます。
2. 「ONTAP モードを有効にする」をオンにします。
3. ゾーン `asia-northeast1-b`、容量 1,024 GiB を入力します。
4. ネットワークに `default` を選びます。作成を押します。

**確認**

- ONTAP モードでは、Active Directory ポリシーの欄が消えます。
- 作成時のスループットと IOPS は、画面の既定値（64 MiB/秒、1,024 IOPS）のままにしました。

ONTAP モードのプールは、コンソールからボリュームを操作できません。ボリュームの操作は、手順 C 以降の Cloud Shell で ONTAP のコマンドとして行います。

![ストレージ プールの作成画面の下半分。スループット 64 MiB/秒、IOPS 1024、ネットワーク default。緑の枠に、プライベート サービス アクセスの接続が作成されたと表示されている。右に、サービスレベルがフレキシブル、ロケーションが asia-northeast1 のサマリー](../../_assets/images/crosscloud-flexcache-setup-17-create-storage-pool-ontap-mode.png)

*図 4. ストレージ プール作成画面の下半分（日本語表示）。手順 A-3 の接続ができた状態で、スループットと IOPS が既定値になっています。ONTAP モードのトグルと容量の欄は、この画面の上にあり、写っていません。*

> **この実施と後の観測の差（プールの作成時間）**: この実施では、プールの作成に「数分かかる」と見込んでいました。2026-12-19 の実施では、作成の開始から READY まで約 20 分でした（1 回の観測）。IOPS とスループットを同時に大きく上げるプールの変更は失敗することがあります。値は[検証記録の「つまずきと回避」](flexcache-gcnv-data-path.md#つまずきと回避)にあります。

### A-5. ストレージ プールの完成の確認

**操作**

1. ストレージ プールの一覧で、ステータスを見ます。

**確認**

- ステータスが Ready で、モードが ONTAP、サービスレベルが Flex、容量が 1024 GiB になります。

![ストレージ プールの一覧。1 行が表示され、ステータス Ready、ロケーション asia-northeast1-b、サービスレベル Flex、モード ONTAP、容量 1024 GiB、ボリューム数 0](../../_assets/images/crosscloud-flexcache-setup-19-confirm-storage-pool-ready.png)

*図 5. 作成が終わったストレージ プール（日本語表示）。ボリューム数は 0 です。*

## 手順 B: HA VPN による AWS との接続

### B-1. HA VPN ゲートウェイの作成

**操作**

1. 「ネットワーク接続」の VPN で、HA VPN を選びます。
2. 名前、ネットワーク `default`、リージョン `asia-northeast1` で作成します。

**確認**

- インターフェース 0 と 1 に、外部 IP が 1 つずつ割り当てられます。この 2 つの IP を、AWS 側のカスタマー ゲートウェイに登録します（インターフェースごとに 1 つ）。

![VPN の作成ウィザードの「VPN トンネルの追加」ステップ。HA VPN ゲートウェイの作成が完了済みで、ゲートウェイ名、VPC ネットワーク default、リージョン asia-northeast1 が表示され、インターフェースの IP は伏せてある。下に、ピア VPN ゲートウェイの選択欄。画面下に「VPN ゲートウェイを作成しました」の通知](../../_assets/images/crosscloud-flexcache-setup-20-create-ha-vpn-gateway.png)

*図 6. HA VPN ゲートウェイの作成直後（日本語表示）。ウィザードは「VPN トンネルの追加」に進んでいて、下端の通知がゲートウェイの作成完了を示します。*

### B-2. AWS の Site-to-Site VPN の作成（AWS CLI）

この手順には画面の写真がありません。AWS CLI で作ります。

**操作**

1. カスタマー ゲートウェイを 2 つ作ります。IP は Google 側のインターフェース 0 と 1 の外部 IP、BGP の ASN は 65010 です。
2. VPN 接続を 2 本作ります。BGP（静的ルートを使わない）、IKEv2、既存の仮想プライベートゲートウェイに接続します。
3. 各接続に、トンネルが 2 本ずつできます（合計 4 本）。外部 IP と、内側の `169.254.x.x/30` が決まります。

```bash
aws ec2 create-customer-gateway --type ipsec.1 --bgp-asn 65010 --ip-address <gcp-interface0-ip>  # allow:neutrality AWS CLI のサブコマンド名

aws ec2 create-vpn-connection --type ipsec.1 --customer-gateway-id <cgw-id> --vpn-gateway-id <vgw-id> --options '{"StaticRoutesOnly":false,"TunnelOptions":[{"IKEVersions":[{"Value":"ikev2"}]},{"IKEVersions":[{"Value":"ikev2"}]}]}'  # allow:neutrality AWS CLI のオプション名
# インターフェース 1 についても、カスタマー ゲートウェイと VPN 接続を同じ形で作る
```

**確認**

- `aws ec2 describe-vpn-connections` で、2 本の接続の状態が `available` になります。トンネルの外部 IP と内側の IP の組は、次の手順 B-3 から B-5 で使います。
- 事前共有キーは AWS が生成し、VPN 接続の設定情報（`CustomerGatewayConfiguration`）に含まれます。画面やチャットに出さず、Google 側のトンネル作成にクリップボードから貼り付けます。設定情報をファイルに保存するときは、他のユーザーが読めない権限にします。

> **この実施と後の観測の差（VPN 接続の作成時間）**: 2026-12-19 の実施では、VPN 接続を作ってから `available` になるまで、1 本あたり約 3〜6 分でした（1 回の観測）。

### B-3. ピア VPN ゲートウェイの作成

**操作**

1. 「ピア VPN ゲートウェイの追加」で、名前を付け、「4 つのインターフェース」を選びます。
2. インターフェース 0〜3 に、AWS の 4 本のトンネルの外部 IP を入れます。

**確認**

- ピア VPN ゲートウェイが作成されます。

Cloud Router（ASN 65010）は、トンネルの作成画面から作ります。

![「ピア VPN ゲートウェイの追加」のパネル。名前の欄、IP バージョン IPv4、インターフェース数の選択で「4 つのインターフェース」が選ばれ、インターフェース 0〜3 の IP アドレス欄がある。IP は伏せてある](../../_assets/images/crosscloud-flexcache-setup-22-create-peer-vpn-gateway.png)

*図 7. 4 つのインターフェースを持つピア VPN ゲートウェイの入力画面（日本語表示）。4 つの IP は、AWS 側の 4 本のトンネルの外部 IP です。*

### B-4. トンネルの作成（4 本）

**操作**

1. トンネルごとに、ピア側のインターフェースを選びます。
2. 事前共有キーを、クリップボードから貼り付けます。

**確認**

- 「4 個の VPN トンネルを作成しました」と表示されます。次の画面は BGP の構成です。

Google 側のインターフェース 0 の 2 本は、AWS の同じ VPN 接続（インターフェース 0 用）の 2 本に対応させます。インターフェース 1 も同じです。取り違えると、トンネルが上がりません。

![BGP セッションの構成ステップ。トンネル aws-tunnel-1 と aws-tunnel-2 の一覧があり、それぞれの下に「BGP セッションを構成」ボタンがある。画面下に「4 個の VPN トンネルを作成しました」の通知](../../_assets/images/crosscloud-flexcache-setup-23-create-four-tunnels.png)

*図 8. トンネル作成直後の画面（日本語表示）。下端の通知が、4 本の作成完了を示します。各トンネルの下に、BGP セッションの構成ボタンがあります。*

### B-5. BGP セッションの構成

**操作**

1. 各トンネルで、BGP セッションを手動の IP で作ります。
2. Cloud Router 側の IP は、AWS の設定情報の `customer_gateway` 側の内側アドレス、ピア側は `vpn_gateway` 側の内側アドレスを入れます。ピア ASN は 64526 です。
3. 「BGP 構成を保存」を押します。

**確認**

- AWS 側の読み取り（`describe-vpn-connections` のトンネルの状態）で、4 本とも UP になります。

IP の組はトンネルごとに違います。取り違えやすいので、1 本ずつ AWS の設定情報と照らします。

![BGP セッションの構成ステップ。aws-tunnel-1 の下に BGP セッションの表があり、名前 bgp-aws-tunnel-1、ピア ASN 64526、種類 IPv4、Cloud Router の BGP IP が並ぶ。IP は伏せてある](../../_assets/images/crosscloud-flexcache-setup-24-configure-bgp-sessions.png)

*図 9. 1 本目のトンネルの BGP セッションを保存した状態（日本語表示）。ピア ASN は 64526 です。*

> **この実施と後の観測の差（事前共有キーの取り違え）**: 2026-12-18 の実施では、クリップボードの貼り付け順を誤り、4 本のうち 2 本のトンネルを 1 回ずつ作り直しました。トンネルとキーの対応は、作成のたびに確認してください。

### B-6. NetApp Volumes の範囲の広告

**操作**

1. Cloud Router の編集で、「カスタムルートの作成」を選びます。
2. 既定のサブネットの広告はそのままにして、`<psa-range>` を追加し、保存します。

**確認**

- AWS 側で、各トンネルが BGP ルートを 2 件受信します。FSx for ONTAP の VPC のルートテーブルに `<psa-range>` が入ります。

![Cloud Router「ルーターの詳細」の編集画面。「アドバタイズされたルート」で「カスタムルートの作成」が選ばれ、「すべてのサブネットのアドバタイズ」にチェックがある。カスタム範囲の表に 1 行あり、説明は「NetApp Volumes PSA range」。範囲は伏せてある](../../_assets/images/crosscloud-flexcache-setup-25-advertise-netapp-volumes-range.png)

*図 10. Cloud Router のカスタム アドバタイズ（日本語表示）。サブネットの広告を残したまま、プライベート サービス アクセスの範囲を 1 行追加した状態です。*

## 手順 C: ピアリング

### C-1. Cloud Shell での LIF の確認

**操作**

1. コンソール右上の Cloud Shell を開き、「承認」を押します。パスワードの再入力が求められる場合があります。
2. 次のコマンドを実行します。

```bash
gcloud netapp storage-pools execute <pool-name> --location=<zone> "network interface show ..."
```

**確認**

- インターコネクト LIF の IP が 2 つ表示されます。AWS 側のクラスタピアの宛先に使います。

`--location` には、リージョンではなくゾーンを指定します。リージョンを指定すると 0 件になります。Cloud Shell は、しばらく操作しないと切れます。再接続のたびに承認が要り、シェルの変数は消えます。

![Cloud Shell の出力。LIF の一覧で、vserver Gcnv の intercluster-1 と intercluster-2（サービスポリシー default-intercluster）と、データ用のポリシーを持つ LIF が並び、5 entries were displayed と表示される。アドレスとノードは伏せてある](../../_assets/images/crosscloud-flexcache-setup-26-cloud-shell-ontap-lifs.png)

*図 11. Cloud Shell で LIF を一覧した画面（日本語表示のコンソールの下部パネル）。vserver が Gcnv の intercluster の 2 本が、クラスタピアの宛先です。*

### C-2. パスフレーズの保存

クラスタピアには、両側で同じパスフレーズを使います。パスフレーズは AWS が発行する値ではありません。自分で決め、AWS には Secrets Manager のシークレットの ARN を渡します。同じ値を、Google の Secret Manager にも保存します。

この画面には、シークレットの名前が写るため、スクリーンショットを載せていません。

**操作**

1. AWS: ランダムなパスフレーズを Secrets Manager に保存します。この実施ではカスタマー マネージド キーの KMS キーで暗号化し、FSx for ONTAP のサービスが読めるリソース ポリシーを付けました。
2. Google: 同じ値を、貼り付けで Secret Manager に保存します。

```bash
# AWS 側（値は表示しない。read -rs で受ける）
read -rs P
aws secretsmanager create-secret --name <secret-name> --kms-key-id <kms-key-id> \
  --secret-string "$P" --query ARN --output text
```

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "fsx.amazonaws.com"},
    "Action": "secretsmanager:GetSecretValue",
    "Resource": "*",
    "Condition": {"StringEquals": {"aws:SourceAccount": "<aws-account-id>"}}
  }]
}
```

```bash
# Google 側（Cloud Shell。同じ値を read -rs で受ける）
read -rs P
printf %s "$P" | gcloud secrets create <google-secret-name> \
  --replication-policy=user-managed --locations=asia-northeast1 --data-file=-
unset P
```

**確認**

- Google 側の読み戻しで、文字数が一致します（この実施では 24 文字）。値そのものは表示しません。
- 貼り付けに使ったクリップボードは、貼り付け後に空にします。

> **この実施と後の観測の差（シークレットのポリシー）**: 上のリソース ポリシーは、測定時のシークレットに付いていたものと同じ形です。コンソールの作成画面にも、同じ趣旨のポリシーの追加を求める文言が出ます。ポリシーが無いときに、API や CloudFormation の作成が失敗するか、どのエラーになるかは試していません。

### C-3. クラスタピアの作成（両側）

**操作**

1. AWS: `CreateClusterPeer` を、Google Cloud NetApp Volumes のインターコネクト LIF 2 つを宛先にして実行します。
2. Google Cloud NetApp Volumes: ONTAP REST（Google のプロキシ API）の `POST /api/cluster/peers` で、同じパスフレーズを使って作ります。

```python
import boto3
fsx = boto3.client("fsx", region_name="ap-northeast-1")
fsx.create_cluster_peer(
    FileSystemId="<fsx-fs-id>",
    PeerAddresses=["<intercluster-ip-1>", "<intercluster-ip-2>"],
    PassphraseSecretArn="<secret-arn>",
    PeerClusterName="<peer-cluster-name>",
    AllowedSvmMode="ALL",
)
```

```bash
# Cloud Shell。ont は REST プロキシを呼ぶ小さなシェル関数
ont() {
  local b=""; [ -n "$3" ] && b="{\"body\":$3}"
  curl -s -X "$1" -H "Authorization: Bearer $(gcloud auth print-access-token)" \
    -H "Content-Type: application/json" \
    "https://netapp.googleapis.com/v1beta1/projects/<project-id>/locations/<zone>/storagePools/<pool-name>/ontap/api/$2" \
    ${b:+-d "$b"}
}
ont POST cluster/peers "{\"name\":\"<fsx-cluster-name>\",\"ipspace\":{\"name\":\"Gcnv\"},\"remote\":{\"ip_addresses\":[\"<fsx-intercluster-ip-1>\",\"<fsx-intercluster-ip-2>\"]},\"authentication\":{\"passphrase\":\"$P\"}}"
```

**確認**

- AWS の `describe-cluster-peers` で、Status が `available`、AuthenticationStatus が `ok` になります。
- Google 側の REST の応答に `authentication.expiry_time` が出ます。

CLI プロキシの `cluster peer create` は、パスフレーズの対話入力が要るため使えません。REST の本文は `{"body": {...}}` で包み、応答も `body` で包まれて返ります。`fields=` に ONTAP のパスを渡すと 400 になります。

![Cloud Shell の JSON 出力。body の records に 1 件のクラスタピアがあり、authentication の expiry_time が表示される。href と uuid は伏せてある](../../_assets/images/crosscloud-flexcache-setup-28-create-cluster-peers-both-sides.png)

*図 12. Google Cloud NetApp Volumes 側で、REST によるクラスタピアの作成が通った応答（日本語表示のコンソールの下部パネル）。num_records が 1 で、認証の有効期限が出ています。*

> **この実施と後の観測の差（クラスタピア）**: 2026-12-17 の記録では、AWS 側と Google 側の作成を同じ手順に書きました。2026-12-18 と 12-19 の実施で、次の点が分かりました。いずれも各 1 回の観測です。
>
> - Google 側の REST で `ipspace` に `Gcnv` を指定しないと、ONTAP のエラー 4656095 になりました。
> - AWS の API が `available` を返すまでは、4 分 22 秒、9 分 37 秒（コンソール）、12 分 19 秒と幅がありました。ONTAP 側（Google 側の `cluster peer show`）は、Google 側の作成の 8〜12 秒後の確認で、3 回とも Available / ok でした。待ち時間は、AWS の API の状態で見積もります。
> - 1 つのファイルシステムは、同じ相手クラスターに対してクラスタピアを 1 本しか持てません。2 本目は 4 秒で CREATE_FAILED になりました。
>
> 作成経路の比較（API、コンソール、CloudFormation）は、[検証記録の「ピアの作成経路の比較」](flexcache-gcnv-data-path.md#ピアの作成経路の比較)と[「認証ありのクラスタピアの作成」](flexcache-gcnv-data-path.md#認証ありのクラスタピアの作成)にあります。

#### AWS コンソールでクラスタピアを作る経路

AWS 側のクラスタピアは、API の代わりに FSx for ONTAP のコンソールからも作れます。Google Cloud NetApp Volumes 側の作成（上の `POST /api/cluster/peers`）は、どちらの経路でも同じです。次の画面は、2026-12-19 の実施で撮影した日本語表示のコンソールです。

**操作**

1. FSx for ONTAP のコンソールで、「ONTAP」の「クラスターピア」を開き、「クラスターピアを作成」を押します。
2. 「ローカルファイルシステム」で、Origin 側のファイルシステムを選びます。
3. 「ピアロケーション」で、「別の AWS アカウントまたはリージョン、またはオンプレミス内」を選びます。
4. 「ピアクラスターのクラスタ間 IP アドレス」に、Google Cloud NetApp Volumes のインターコネクト LIF の IP アドレスをカンマ区切りで入力します（C-1 で確認した値）。
5. 「ピアクラスターエイリアス」に、`<peer-cluster-name>` を入力します。この欄の値が、AWS 側のピアクラスター名になります。
6. 「パスフレーズシークレット ARN」で、C-2 で保存したシークレットを選び、「クラスターピアを作成」を押します。

![FSx for ONTAP の「クラスターピアを作成」画面（日本語表示）。ローカルファイルシステム、ピアロケーション、ピア・ファイルシステム、パスフレーズシークレット ARN の入力欄が空の状態で並ぶ。ピアロケーションの既定は「この AWS アカウントとリージョン内」。右上のアカウント表示は伏せてある](../../_assets/images/crosscloud-flexcache-setup-c3-01-create-form.png)
*図 13. 「クラスターピアを作成」画面の上半分（日本語表示。2026-12-19 の実施）。ピアロケーションの既定は同じアカウントとリージョン内なので、別のクラスターとピアにするときは「別の AWS アカウントまたはリージョン、またはオンプレミス内」に切り替えます。*

![「クラスターピアを作成」画面の下半分（日本語表示）。ピアクラスターのクラスタ間 IP アドレスとピアクラスターエイリアスの入力値、パスフレーズシークレット ARN の選択欄、「クラスターピアを作成」ボタンが見える。IP アドレスとエイリアスの値は伏せてある](../../_assets/images/crosscloud-flexcache-setup-c3-02-form-filled.png)
*図 14. 入力済みのフォームの下半分（日本語表示）。入力するのは、ピアロケーション、ピアクラスターのクラスタ間 IP アドレス、エイリアス（任意）、パスフレーズのシークレット ARN の 4 項目です。IP アドレスとエイリアスの値は伏せてあります。*

**確認**

- クラスターピアの詳細画面で、「ライフサイクルの状態」が「作成済み」、「接続ステータス」が `available`、「認証状態」が `ok` になります。
- 「ピアクラスター名」が、エイリアス欄に入力した値になっています。

![クラスターピアの詳細画面（日本語表示）。ライフサイクルの状態が作成済み、接続ステータスが available、認証状態と使用中の認証が ok、許可された SVM モードが ALL。ID、名前、IP アドレス、UUID、ARN は伏せてある。下部の SVM ピアの一覧は 0 件](../../_assets/images/crosscloud-flexcache-setup-c3-04-detail-available.png)
*図 15. 作成後のクラスターピアの詳細画面（日本語表示）。接続ステータスが available、認証状態が ok です。ピアクラスター名はエイリアス欄の値で、伏せてあります。*

`available` になるまでの時間は、実施ごとに違いました。AWS の API で 4 分 22 秒と 12 分 19 秒、コンソールで 9 分 37 秒です（各 1 回）。ONTAP 側（Google 側の `cluster peer show`）は、3 回とも Google 側の作成の 8〜12 秒後の確認で Available / ok でした。待ち時間は、AWS 側の状態で見積もります。

### C-4. SVM ピアの作成と承認

**操作**

1. AWS: `CreateStorageVirtualMachinePeer` を、Applications に `SNAPMIRROR` と `FLEXCACHE` を指定して実行します。
2. Google Cloud NetApp Volumes: `vserver peer accept` を実行します。

```python
fsx.create_storage_virtual_machine_peer(
    StorageVirtualMachineId="<fsx-svm-id>",
    PeerSvmName="<google-svm>",
    PeerClusterName="<peer-cluster-name>",
    Applications=["SNAPMIRROR", "FLEXCACHE"],
)
```

```bash
gcloud netapp storage-pools execute <pool-name> --location=<zone> \
  "vserver peer accept -vserver <google-svm> -peer-vserver <fsx-svm-name>"
gcloud netapp storage-pools execute <pool-name> --location=<zone> "vserver peer show"
```

**確認**

- Google 側の `vserver peer show` と、FSx for ONTAP 側の ONTAP REST の両方で、SVM ピアが `peered` になります。

AWS の API の State は、`INITIATED` のまま残ることがあります。ONTAP の実態は `peered` です。

![Cloud Shell の vserver peer show の出力。Peer Vserver、State peered、Peering Applications が snapmirror と flexcache、Remote Vserver の列。一部の名前は伏せてある](../../_assets/images/crosscloud-flexcache-setup-29-create-and-accept-svm-peer.png)

*図 16. Google Cloud NetApp Volumes 側で SVM ピアを承認した後の `vserver peer show`（日本語表示のコンソールの下部パネル）。State が peered、アプリケーションが snapmirror と flexcache です。*

> **この実施と後の観測の差（SVM ピアの State）**: 2026-12-17 の記録では、AWS の API の State が `INITIATED` のまま残る原因と時間を確認していませんでした。2026-12-19 の実施では、承認から ONTAP 側が `peered` になるまで約 6 秒、AWS の API が `PEERED` を返すまで約 13 分 40 秒と約 10 分 54 秒でした（各 1 回、10 秒間隔の確認）。FSx for ONTAP のコンソールでは、作成の後に `PEERED` と表示されました。FSx for ONTAP 側から作った SVM ピアは、どの経路でも Google Cloud NetApp Volumes 側の承認が要りました。

## 手順 D: FlexCache の作成と NFS での確認

### D-1. FlexCache ボリュームの作成

**操作**

1. Cloud Shell で、`volume flexcache create` を実行します。
2. `-origin-vserver` に FSx for ONTAP 側の SVM、`-origin-volume` に Origin のボリューム、`-size 100GB`、`-junction-path` を指定します。
3. `volume flexcache show` で確認します。

```bash
gcloud netapp storage-pools execute <pool-name> --location=<zone> \
  "volume flexcache create -vserver <google-svm> -volume <cache-name> -size 100GB -origin-vserver <fsx-svm-name> -origin-volume <origin-volume> -junction-path /<cache-name>"
gcloud netapp storage-pools execute <pool-name> --location=<zone> "volume flexcache show"
```

**確認**

- Cache が、Origin の SVM とボリュームを指して表示されます（100GB、`/<cache-name>`）。

最小サイズは 100GB です。20GB はジョブが失敗し、エラー文に最小値が出ます。失敗した名前は 180 秒間は再利用できないので、名前を変えて再実行します。Cache が残っている間は、ピアを削除できません。後片付けは、Cache、SVM ピア、クラスタピアの順です。

![Cloud Shell の volume flexcache show の出力。volume が cache02、size が 100GB、origin-vserver と origin-volume、junction-path が /cache02 の 1 行。vserver 名は伏せてある](../../_assets/images/crosscloud-flexcache-setup-30-create-flexcache-volume.png)

*図 17. 作成した Cache の `volume flexcache show`（日本語表示のコンソールの下部パネル）。Origin の SVM とボリュームを指す 1 行が出ています。*

> **この実施と後の観測の差（write-back）**: この手順の Cache は、既定の write-around（書き込みを Origin に転送して確定）で動きます。write-back の Cache を作るときは、CLI プロキシでコマンドの先頭に `set -privilege advanced;` と空白 1 つを付け、`-is-writeback-enabled true` を足します（2026-12-18、作成は約 17 秒）。削除するときは、write-back を無効にしてから unmount、offline、delete の順に実行します。要件と測定値は、[検証記録の「write-back の要件と作り方」](flexcache-gcnv-data-path.md#write-back-の要件と作り方)にあります。

### D-2. クライアント VM からの NFS マウント

**操作**

1. default VPC に、e2-small の VM を作ります（`asia-northeast1-b`、Debian 12、`nfs-common` を導入）。
2. FSx for ONTAP のセキュリティグループに、`<vm-cidr>` からの NFS（TCP と UDP の 111、635、2049、4045-4046）を追加します。
3. Google Cloud NetApp Volumes の SVM の `default` エクスポート ポリシーには、既定でルールがありません。`<vm-cidr>` を許可するルールを追加します。
4. Origin は FSx for ONTAP の NFS 用 LIF、Cache は Google Cloud NetApp Volumes の NAS 用 LIF を、`vers=3,actimeo=0` でマウントします。

```bash
gcloud netapp storage-pools execute <pool-name> --location=<zone> \
  "vserver export-policy rule create -vserver <google-svm> -policyname default -clientmatch <vm-cidr> -protocol any -rorule any -rwrule any -superuser any"

sudo mount -t nfs -o vers=3,actimeo=0 <fsx-nfs-lif>:/<origin-junction> /mnt/origin
sudo mount -t nfs -o vers=3,actimeo=0 <google-nas-lif>:/<cache-name> /mnt/cache
```

**確認**

- `df` に、2 つのマウントが同じ容量で出ます。Cache の `ls` に、Origin 上の既存ファイルが出ます。

LIF の名前が `san` のものにマウントすると、応答が返らずに止まります。NFS には、名前が `ilbnas` の LIF を使います。FSx for ONTAP 側の Origin のエクスポート ポリシーは元から全許可で、atime の更新は元から無効でした。Google Cloud NetApp Volumes のドキュメントは、Origin 側の atime 更新を無効にすることを要求しています。

AWS 側のセキュリティグループには、ピアリングのために、`<psa-range>` からの TCP 11104-11105 と ICMP も許可しました。ping の結果と往復時間は、[検証記録の「往復時間」](flexcache-gcnv-data-path.md#往復時間)にあります。

![VM の端末（Cloud Shell のパネルに表示）。df の出力に /mnt/origin と /mnt/cache が同じサイズ（95G）で並び、ls -l の出力に既存のファイルとディレクトリが出る。デバイス名は伏せてある](../../_assets/images/crosscloud-flexcache-setup-32-mount-origin-and-cache-nfs.png)

*図 18. VM に 2 つの NFS をマウントした状態（日本語表示のコンソールの下部パネル）。同じ容量の 2 つのマウントと、Cache の一覧に Origin 上のファイルが出ています。*

### D-3. NFS での書き込みと読み取りの確認

**操作**

1. 同じ VM、同じクロックで、Origin に 64 B のファイルを書き（fsync して close）、直後から Cache 側を読み続けます。
2. 次に、Cache のマウントに書き、直後から Origin のマウントで読みます。
3. 30 回、並列度 1、間隔 0.5 秒です。

<details>
<summary>測定スクリプト（v.py）</summary>

```python
import os, sys, time
w, r, n = sys.argv[1], sys.argv[2], int(sys.argv[3]); R = []; K = []
for i in range(n):
    k = "t%d_%d" % (os.getpid(), i); K.append(k); d = os.urandom(16).hex().encode()
    f = os.open(w + "/" + k, os.O_WRONLY | os.O_CREAT); os.write(f, d); os.fsync(f); os.close(f)
    t = time.perf_counter()
    while time.perf_counter() - t < 30:
        try:
            if open(r + "/" + k, "rb").read() == d: break
        except OSError: pass
    else:
        R.append(None); continue
    R.append(round((time.perf_counter() - t) * 1000, 1)); time.sleep(.5)
v = sorted(x for x in R if x is not None)
print("n", len(v), "timeout", len(R) - len(v), "min", v[0], "p50", v[len(v) // 2], "max", v[-1]); print(R)
for k in K: os.remove(w + "/" + k)
```

</details>

```bash
sudo python3 v.py /mnt/origin /mnt/cache 30   # Origin に書き、Cache で読む
sudo python3 v.py /mnt/cache /mnt/origin 30   # Cache に書き、Origin で読む
```

**確認**

- 30 回ともタイムアウト 0 で、min、p50、max が出力されます。

画面の数値は、2026-12-17 の 1 回の実施の値です。読み方、クロック、対照の値は、[検証記録の「測定の値」](flexcache-gcnv-data-path.md#測定の値)の行 1、1c、2 にあります。この文書では数値を引用しません。

![端末の出力。v.py を作るコマンドと、Origin から Cache へ 30 回実行した結果。n、timeout、min、p50、max の 1 行と、30 個の測定値の配列が出る](../../_assets/images/crosscloud-flexcache-setup-33-measure-origin-write-cache-read.png)

*図 19. Origin に書いて Cache で読むまでの測定の出力（日本語表示のコンソールの下部パネル）。上半分は v.py を作成して VM へコピーし、実行したコマンドです。*

![端末の出力。Cache に書いて Origin で読む 30 回の結果。n、timeout、min、p50、max の 1 行と、30 個の測定値の配列が出る](../../_assets/images/crosscloud-flexcache-setup-34-measure-cache-write-origin-read.png)

*図 20. Cache に書いて Origin で読むまでの測定の出力（日本語表示のコンソールの下部パネル）。*

## 撤去の順序

撤去は、依存の浅い側から順に行います。順序を誤ると、拒否されるか、後から消せない部品が残ります。

| 順 | 対象 | 場所 | 順序の理由 |
|---|---|---|---|
| 1 | Cache（unmount、offline、delete） | Google Cloud NetApp Volumes | Cache が残っている間は、FSx for ONTAP 側の SVM ピアを削除できません。ONTAP がエラー 9896084 で拒否します |
| 2 | SVM ピア | AWS | クラスタピアを使っている間は、クラスタピアを削除できません |
| 3 | クラスタピア | AWS（と、Google 側は REST） | AWS 側で SVM ピアを消すと Google 側の SVM ピアも消えますが、Google 側のクラスタピアは残ります |
| 4 | VPN 接続 2 本、カスタマー ゲートウェイ 2 つ | AWS | VPN 接続が deleted になってから、カスタマー ゲートウェイを削除します |
| 5 | 検証で足したセキュリティ グループのルール、シークレット、KMS キー | AWS | ルール ID を指定して外します。シークレットは復旧期間 7 日、KMS キーは待機 7 日で削除を予約します |
| 6 | ストレージ プール | Google Cloud | Cache を先に削除してあることが前提です |
| 7 | トンネル、Cloud Router、VPN ゲートウェイ、ピア VPN ゲートウェイ、シークレット | Google Cloud | トンネルを先に消さないと、ゲートウェイを削除できません |
| 8 | プロジェクトの課金の無効化 | Google Cloud | シャットダウンの確認画面が、シャットダウンの前に課金を無効にするよう案内します |
| 9 | プロジェクトのシャットダウン | Google Cloud | 30 日後に完全に削除されます |

### 撤去 1. Cache の削除

**操作**

1. Cloud Shell で、Cache ごとに `volume unmount`、`volume offline`、`volume flexcache delete` の順に実行します。
2. `volume flexcache show` が「entry doesn't exist」を返すことを確かめます。

```bash
gcloud netapp storage-pools execute <pool-name> --location=<zone> "volume unmount -vserver <google-svm> -volume <cache-name>"
gcloud netapp storage-pools execute <pool-name> --location=<zone> "volume offline -vserver <google-svm> -volume <cache-name>"
gcloud netapp storage-pools execute <pool-name> --location=<zone> "volume flexcache delete -vserver <google-svm> -volume <cache-name>"
gcloud netapp storage-pools execute <pool-name> --location=<zone> "volume flexcache show"
```

**確認**

- unmount を省くと、offline が「must be unmounted」で失敗します。offline を省くと、delete が「must be offline」で失敗します。

![Cloud Shell の出力。Cache ごとの volume unmount、volume offline、volume flexcache delete の実行と、それぞれの output が空であること、最後の volume flexcache show が「entry doesn't exist」のエラーを返すこと](../../_assets/images/crosscloud-flexcache-setup-36-teardown-delete-flexcache.png)

*図 21. 2 つの Cache を削除し、一覧が空になったことを確認した画面（日本語表示のコンソールの下部パネル）。最後の行の ERROR は、Cache が 0 件のときの応答です。*

### 撤去 2. SVM ピアの選択

**操作**

1. FSx for ONTAP のコンソールで、「ONTAP」の「SVM ピア」を開きます。
2. 対象のピアの行（ピアクラスター名で見分けます）だけにチェックを入れます。
3. 「アクション」の「SVM ピアを削除」を選びます。

**確認**

- 右上のアカウントが、CLI で作業したものと同じです。
- 他のピアにチェックが入っていません。

![FSx for ONTAP の「SVM ピア」の一覧（日本語表示）。5 行のうち、ピアクラスター名が付いた SVM ピアの 1 行だけにチェックが入っている。状態は PEERED、アプリケーションは SNAPMIRROR と FLEXCACHE。ID は伏せてある](../../_assets/images/crosscloud-flexcache-setup-37-teardown-select-svm-peer-fsx.png)

*図 22. 削除する SVM ピアを 1 行だけ選んだ状態。この一覧の他のピアは、この手順とは無関係のものです。*

### 撤去 3. 削除の対象 ID の確認と確定

**操作**

1. ダイアログの `svmpeer-` の ID が、作業中に控えた ID と一致することを確かめます。
2. 「削除」を押します。

**確認**

- `describe-storage-virtual-machine-peers` から、その SVM ピアが消えます（約 30 秒）。

コンソールの通知だけでは、成否が分かりません。API で読み戻して判定します。この実施の AWS CLI v2（2.38）には、このサブコマンドがなかったので、boto3 で読みました。

![「SVM ピアを完全に削除しますか？この操作は元に戻せません」の確認ダイアログ。対象の ID が 1 件だけ、チェック付きで表示される。ID は伏せてある](../../_assets/images/crosscloud-flexcache-setup-38-teardown-confirm-delete-target-id.png)

*図 23. SVM ピアの削除の確認ダイアログ（日本語表示）。対象が 1 件だけであることを確認してから「削除」を押します。*

> **この実施と後の観測の差（削除の拒否）**: Cache が残ったまま SVM ピアを削除すると、AWS の API は要求を受理し、非同期に ONTAP のエラー 9896084 で拒否します。SnapMirror の関係が残っている場合は、エラー 9895986（ピア関係が SnapMirror で使用中）で拒否されます。この場合は、送信元側の ONTAP REST で宛先の登録を解除してから、削除をやり直します（`DELETE /api/snapmirror/relationships/<uuid>?source_info_only=true`。関係の情報だけを外し、スナップショットは残ります）。SVM ピアが残ったままクラスタピアを削除すると、BadRequest が同期で返ります。

### 撤去 4. クラスタピアの削除

**操作**

1. FSx for ONTAP のコンソールで、「クラスターピア」を開き、対象の行だけにチェックを入れます。
2. 「アクション」の「クラスターピアを削除」を選び、ダイアログの `clusterpeer-` の ID を確かめて「削除」を押します。

**確認**

- `describe-cluster-peers` から対象のピアが消え、他のピアが残ります。

![FSx for ONTAP の「クラスターピア」の一覧（日本語表示）。4 行のうち、ピアクラスター名が gcnv2-cluster の行だけにチェックが入っている。ステータスは作成済み。上部に、SVM ピアの削除を示す青い通知バナー](../../_assets/images/crosscloud-flexcache-setup-39-teardown-delete-cluster-peer.png)

*図 24. 削除するクラスタピアを 1 行だけ選んだ状態。上部の通知バナーは、直前の SVM ピアの削除です。*

![クラスターピアの削除の確認ダイアログ（日本語表示）。「以下のクラスターピアを完全に削除しますか？この操作は元に戻せません。」の文言と、チェック付きの対象 1 件、「キャンセル」と「削除」のボタン。対象の ID は伏せてある](../../_assets/images/crosscloud-flexcache-setup-c3-05-delete-confirm.png)
*図 25. クラスターピアの削除の確認ダイアログ（日本語表示）。対象が 1 件であることを確認してから「削除」を押します。*

![削除後のクラスターピアの一覧（日本語表示）。3 行が残り、ステータスはすべて作成済み。ピアクラスター名以外の列は伏せてある](../../_assets/images/crosscloud-flexcache-setup-c3-07-cluster-peers-after-delete.png)
*図 26. クラスタピアの削除後の一覧（日本語表示）。対象のピアが消え、他の 3 本が残っています。*

> **認証なしのクラスタピアが残っているとき**: 認証なしのクラスタピアを作るには、`cluster peer policy` の `is-unauthenticated-access-permitted` を true にする必要があります。この設定は、認証なしのクラスタピアが 1 つでも残っている間は、false に戻せません（ONTAP が拒否します）。AWS の API とコンソールには、この設定を変える操作がありません。認証なしのピアを削除してから、FSx for ONTAP 側の ONTAP REST で戻します。
>
> ```text
> PATCH /api/private/cli/cluster/peer/policy
> {"is_unauthenticated_access_permitted": false}
> ```
>
> 戻す順序と、Google Cloud NetApp Volumes 側の扱いは、[検証記録の「認証なしのクラスタピアと認証必須への戻し方」](flexcache-gcnv-data-path.md#認証なしのクラスタピアと認証必須への戻し方)にあります。この文書の手順は、パスフレーズ付きのクラスタピアだけを作るので、この設定を変えません。

### 撤去 5. VPN 接続の削除

**操作**

1. VPC の「VPN 接続」で、対象の接続の行を選び、「アクション」の「VPN 接続を削除する」を選びます。
2. ダイアログの VPN 接続 ID を確かめ、「削除」と入力して、削除を押します。もう 1 本の接続でも同じことをします。

**確認**

- `describe-vpn-connections` が 2 本とも `deleted` を返します（数十秒）。

同じ一覧に、別の用途の VPN 接続が残っていることがあります。名前が似ているので、ダイアログの ID で必ず確かめます。この画面は iframe の中にあり、メニューが分割パネルに隠れることがあります。

![VPN 接続の一覧と、削除の確認ダイアログ。一覧に 5 本の接続があり、名前が conn-if0 の 1 本が選ばれている。ダイアログに名前、VPN 接続 ID（伏せてある）、状態「利用可能」、「削除」と入力する欄がある](../../_assets/images/crosscloud-flexcache-setup-40-teardown-delete-vpn-connections.png)

*図 27. VPN 接続の削除の確認ダイアログ（日本語表示）。確認の欄に「削除」と入力した状態です。同じ一覧の他の接続は、別の用途のものです。*

![VPN 接続の一覧（日本語表示）。5 本のうち 2 本の状態が削除済み、3 本が利用可能。名前、VPN ID、仮想プライベートゲートウェイの ID は伏せてある](../../_assets/images/crosscloud-flexcache-setup-c3-08-vpn-connections-after-delete.png)
*図 28. VPN 接続 2 本の削除後の一覧（日本語表示）。削除した 2 本の状態が「削除済み」で、一覧に残ります。他の 3 本は別の用途で、「利用可能」のままです。*

### 撤去 6. AWS 側のその他の部品

コンソールを使わず、CLI で削除しました。

```bash
aws ec2 delete-customer-gateway --customer-gateway-id <cgw-id>  # VPN 接続が deleted になってから。2 つ。allow:neutrality AWS CLI のサブコマンド名
aws ec2 revoke-security-group-ingress --group-id <sg-id> --security-group-rule-ids <rule-id> ...
aws secretsmanager delete-secret --secret-id <secret-name> --recovery-window-in-days 7
aws kms schedule-key-deletion --key-id <kms-key-id> --pending-window-in-days 7
```

セキュリティ グループは、検証で足した NFS、SMB、ICMP、ピアリングのルールだけを、ルール ID を指定して外します。シークレットと KMS キーの削除は、予約です。復旧期間と待機期間の間は、元に戻せます。

### 撤去 7. ストレージ プールの削除

**操作**

1. Cloud Shell で、ストレージ プールを削除します。
2. 操作の完了を待ち（数分）、`storage-pools list` が 0 件になることを確かめます。

```bash
gcloud netapp storage-pools delete <pool-name> --location=<zone> --quiet
gcloud netapp storage-pools list --location=<zone>
```

**確認**

- `Listed 0 items` が出ます。VM は、同じ Cloud Shell から `gcloud compute instances delete` で削除します。

![Cloud Shell の出力。gcloud netapp storage-pools delete の実行、Waiting for ... to finish の行、done、続いて storage-pools list が Listed 0 items を返し、最後に POOL_DONE が出る](../../_assets/images/crosscloud-flexcache-setup-42-teardown-delete-storage-pool.png)

*図 29. ストレージ プールの削除が終わり、一覧が 0 件になった画面（日本語表示のコンソールの下部パネル）。POOL_DONE は、コマンドの最後に付けた目印の出力です。*

### 撤去 8. VPN の部品、シークレット、課金の無効化（Google Cloud）

画面に Google の Secret Manager のシークレット名が写るため、スクリーンショットを載せていません。コマンドと確認の方法だけを書きます。

**操作**

1. トンネル（4 本）、Cloud Router、HA VPN ゲートウェイ、ピア VPN ゲートウェイの順に削除します。
2. Secret Manager のシークレットを削除します。
3. プロジェクトの請求先アカウントとの紐付けを外し、`billingEnabled` が false になることを確かめます。

```bash
R=--region=asia-northeast1
gcloud compute vpn-tunnels delete <tunnel-1> <tunnel-2> <tunnel-3> <tunnel-4> $R --quiet
gcloud compute routers delete <router-name> $R --quiet
gcloud compute vpn-gateways delete <ha-vpn-gateway-name> $R --quiet
gcloud compute external-vpn-gateways delete <peer-vpn-gateway-name> --quiet
gcloud secrets delete <google-secret-name> --quiet
gcloud billing projects unlink <project-id>
gcloud billing projects describe <project-id> --format="value(billingEnabled)"
```

**確認**

- 各コマンドが `done` を返します。BGP のセッションとインターフェースは、Cloud Router を消すと一緒に消えます。トンネルを先に消さないと、ゲートウェイは削除できません。
- 課金の確認は `False` を返します。

### 撤去 9. プロジェクトのシャットダウン

**操作**

1. 「IAM と管理」の「設定」で、「シャットダウン」を押します。
2. プロジェクト ID を入力して、「このままシャットダウン」を押します。

**確認**

- 「プロジェクトは削除保留中です」と表示されます。削除予定日は、シャットダウンの 30 日後です。30 日以内であれば、オーナーが削除を取り消せます。

![「プロジェクトのシャットダウン」のダイアログ。シャットダウンすると課金が 1 日程度表示されること、事前に課金を無効にすること、30 日後に完全に削除されること、オーナーが 30 日以内なら取り消せることが箇条書きで書かれ、プロジェクト ID の入力欄と「キャンセル」「このままシャットダウン」のボタンがある。名前と ID は伏せてある](../../_assets/images/crosscloud-flexcache-setup-45-teardown-shutdown-project.png)

*図 30. プロジェクトのシャットダウンの確認ダイアログ（日本語表示）。プロジェクト ID を入力すると、「このままシャットダウン」が押せます。*

## IaC に置き換えるときの対応表

この文書の手順は、コンソールと CLI で行った記録です。IaC への置き換えは試していません。Terraform で組むときのリソースの対応を、次に書きます。AWS 側のピアリングのリソース（`aws_fsx_ontap_*` のうちピア関連）に対応するものがあるかは、確認していません。

| 手順 | 対応する Terraform のリソース |
|---|---|
| A-1、A-2 | `google_project`、`google_project_service`（netapp、compute、secretmanager） |
| A-3、A-4 | `google_service_networking_connection`、`google_netapp_storage_pool`（ONTAP モード） |
| B-1、B-3 から B-6 | `google_compute_ha_vpn_gateway`、`google_compute_router`（カスタム アドバタイズ）、`google_compute_external_vpn_gateway`、`google_compute_vpn_tunnel`、`google_compute_router_interface`、`google_compute_router_peer` |
| B-2 | `aws_customer_gateway`、`aws_vpn_connection` |
| C-2 | `aws_secretsmanager_secret`、`aws_kms_key` |
| C-3、C-4 | 未確認 |

値の依存関係は次のとおりです。事前共有キーとパスフレーズは、シークレットから渡し、state に入れない設計にします。コンソールの操作で分かった値（範囲、ASN、トンネルごとの IP の組）は、パラメータ表にまとめておきます。

```text
Google の HA VPN ゲートウェイのインターフェース i の IP
  -> aws_customer_gateway[i] の ip_address
aws_vpn_connection[i] のトンネル 2 本
  -> ピア VPN ゲートウェイのインターフェース（合計 4）
  -> トンネル 4 本と BGP セッション 4 本
<psa-range>
  -> Cloud Router のカスタム アドバタイズ
  -> AWS のセキュリティ グループ（TCP 11104-11105、ICMP）
```

## 画面の言語についての注記

スクリーンショットは、撮影したときのコンソールの表示言語のままです。図 1、図 2、図 3 の Google Cloud の画面は英語で、図 4 以降の Google Cloud の画面は日本語です。AWS のコンソールの画面（図 13 から図 15、図 22 から図 28）は日本語です。同じ操作でも、表示言語で項目名が変わります。画面に出る項目名は、本文では日本語表示のものを書き、英語表示の画面には、図の説明に「英語表示」と書きました。

Google Cloud の表示言語は、ユーザー設定の「言語とリージョン」で変更できます。AWS のコンソールの言語は、コンソール下部の言語の設定で変更できます。

この文書は日本語だけです。英語版はありません。

## 参考リンク

| 文書 | 内容 |
|---|---|
| [検証記録 — Google Cloud NetApp Volumes を Cache とする FlexCache のデータ経路](flexcache-gcnv-data-path.md) | この手順で組んだ構成の測定値、ピアの作成経路の比較、つまずきと回避、測定していないこと |
| [他クラウドとの接続経路](../multi-cloud-connectivity.md) | AWS と他クラウドの間の経路の選択肢 |
| [検証状況](../verification-status.md) | 主張ごとの段階 |
| [Amazon FSx for NetApp ONTAP ユーザーガイド](https://docs.aws.amazon.com/fsx/latest/ONTAPGuide/) | FSx for ONTAP のクラスタピアと SVM ピア、FlexCache の公式の記述 |
| [Google Cloud NetApp Volumes のドキュメント](https://cloud.google.com/netapp/volumes/docs) | ストレージ プール、ONTAP モード、プライベート サービス アクセスの公式の記述 |
