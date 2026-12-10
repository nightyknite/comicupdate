<div align="center">

<img src="site/assets/hero.webp" width="660" alt="漫画を読みながら笑顔を見せる読者と、猫や街並みを描いた漫画のコマ">

# コミック日報

**Web漫画の新着を、ひとまとめ。**

出版社や配信サイトの更新を横断して、気になる作品の最新話や新連載を探せます。

[**サイトを開く**](https://nightyknite.github.io/comicupdate/) · [使い方](#使い方) · [収集と公開のしくみ](#収集と公開のしくみ) · [ローカルで動かす](#ローカルで動かす)

[![Collect comics and publish Pages](https://github.com/nightyknite/comicupdate/actions/workflows/update-pages.yml/badge.svg?branch=main)](https://github.com/nightyknite/comicupdate/actions/workflows/update-pages.yml)

</div>

## 使い方

| やりたいこと | 操作 |
| --- | --- |
| 特定の作品を探す | 作品名、話数、配信サイト名を検索欄に入力 |
| 昨日や特定の日の更新を見る | 日付と配信サイトの絞り込みを組み合わせる |
| これから読む作品を見つける | **第1話・新連載** または **読み切り** を選ぶ |
| あとで読む | しおりを押して **保存** から開く |
| 公式サイトへ移動する | 更新項目のタイトルを選ぶ |

しおりは、保存したブラウザーに残ります。各話の閲覧条件や公開期限はリンク先で確認できます。

## 収集先

出版社直営の漫画サイトなど **56の配信元・公式チャンネル**を巡回します。

少年ジャンプ＋、カドコミ、コミックDAYS、サンデーうぇぶり、ファイアCROSS、コロナEX、ヤンマガWeb、Souffleなどを掲載しています。[収集先の設定](sources.json) · [配信サイト一覧と最終収集の状況](https://nightyknite.github.io/comicupdate/#sources)

- ニコニコ漫画は公式チャンネルのRSSを利用しています。COMIC FUZの掲載範囲は、芳文社の[ニコニコFUZ](https://manga.nicovideo.jp/official/nicofuz/)で配信される作品です。
- マンガワンは収集先の候補です。公開ページから収集できる形式の更新一覧を確認できていません。

## 収集と公開のしくみ

```mermaid
flowchart LR
    A["公式RSS・公開更新一覧"] --> B["GitHub Actionsで収集"]
    B --> C["直近30日分の更新データ"]
    C --> D["GitHub Pagesで公開"]
```

- **収集開始時刻**は毎日 **12:17（日本時間）** です。収集後にサイトへ反映されます。GitHub Actionsの混雑などで実行が遅れることがあります。
- **配信区分の確認候補**は毎週月曜 **14:27（日本時間）** に集計します。[GitHub Actionsの実行結果](https://github.com/nightyknite/comicupdate/actions/workflows/serialization-review.yml)の Summary に、複数の配信元に掲載された作品と確認用リンクが表示されます。公式情報を確認した区分は `serialization.json` に登録します。
- **掲載する情報**は作品名、話名、更新日、配信元、公式リンクです。サムネイルは配信元のRSSや公開更新一覧に画像URLがある場合に、配信元から直接読み込みます。画像がない場合や取得できない場合は配信元のアイコンを表示します。
- **一部の配信元が取得できない場合**も、過去に取得した直近30日分のデータを引き継いで公開します。全配信元が取得できない場合は、前回の公開データを保持します。
- **手動で更新する**場合は、Actionsの **Collect comics and publish Pages → Run workflow** から既定ブランチを選びます。[実行履歴](https://github.com/nightyknite/comicupdate/actions/workflows/update-pages.yml)

<details>
<summary>初回公開時の自動収集結果</summary>

2026年12月8日のGitHub Actionsからの収集では、55のうち32の配信元で新着を取得しました。残り23のうち21はHTTP 403を返し、2は想定する更新欄を確認できませんでした。これらの配信元は手元で取得したデータを引き継いで表示しています。直近の結果は配信サイト一覧で確認できます。[配信サイト一覧](https://nightyknite.github.io/comicupdate/#sources) · [初回公開の実行結果](https://github.com/nightyknite/comicupdate/actions/runs/48049446447)

</details>

## ローカルで動かす

Python 3.12を使用します。表示だけなら追加パッケージは不要です。

```sh
git clone https://github.com/nightyknite/comicupdate.git
cd comicupdate
python3 -m http.server 8765 --bind 127.0.0.1 --directory site
```

収集済みのデータを使って動作を確認できます。[ローカルプレビューを開く](http://127.0.0.1:8765/)

<details>
<summary>新着データを手元で取り直す</summary>

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/collect.py
```

取得したデータは [site/data/updates.json](site/data/updates.json) に保存されます。

</details>

<details>
<summary>収集先の追加・別リポジトリへの展開</summary>

収集先の名称、公開URL、使用するアダプターを [sources.json](sources.json) で設定します。独自形式の更新一覧には [scripts/collect.py](scripts/collect.py) にパーサーを追加できます。

別リポジトリに展開する場合は **Settings → Pages → Build and deployment → Source** で **GitHub Actions** を選び、[公開ワークフロー](.github/workflows/update-pages.yml) を既定ブランチで実行します。収集結果を保存できるよう、既定ブランチへのActionsからの書き込みを許可します。[GitHub Pagesの設定ガイド](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

</details>

<details>
<summary>ヘッダーイラストの制作</summary>

組み込みのImageGenで制作したオリジナルのイラストです。[hero.webp](site/assets/hero.webp)

> Use case illustration-story. Asset type Japanese web manga update dashboard hero banner, artwork only. Wide 3:2 original limited-palette manga illustration, full bleed. An expressive college-age manga reader with short windswept black hair, dark headphones around their neck and a pale teal jacket reads an open comic book, amused, dynamic three-quarter view. Surround them with tilted comic panels showing a little white cat and a city rooftop, black ink speed lines and carefully printed halftone textures. Bold ink hand-drawn pen outlines, clean graphic screen-print aesthetic, cool deep teal (#007b77), light mint, ink-black and white with a few acid-yellow accent marks, medium-high contrast. Concentrate the character and interesting framed panels around center-right because the left area will partly blend with a text background. Sharp simple silhouettes and substantial negative space framing. No manga characters from existing works, no text, no letters, no speech or branding, no watermark.

</details>
