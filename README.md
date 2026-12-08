# コミック日報

Web漫画の新着を配信サイト横断でチェックする静的サイトです。作品名・話数・配信サイトで検索できます。日付、配信サイト、第1話・新連載、読み切りで絞り込めます。しおりはこのブラウザーに保存されます。

## ローカルで見る

初回収集済みのデータが入っているので、表示だけならPythonの追加ライブラリは不要です。

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory site
```

ブラウザーで [http://127.0.0.1:8765/](http://127.0.0.1:8765/) を開きます。

データを取り直すにはPython 3.12で次を実行します。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/collect.py
```

## GitHub Pages で公開する

1. このフォルダ一式を公開先のGitHubリポジトリに置きます。初回公開にはリポジトリの管理権限が必要です。
2. GitHubの **Settings → Pages → Build and deployment → Source** で **GitHub Actions** を選びます。
3. **Actions → Collect comics and publish Pages → Run workflow** を既定ブランチで実行します。

設定後は毎日20:17（日本時間）に更新します。予定時刻が遅れる場合があります。収集結果は `site/data/updates.json` に保存し、直近30日分を表示します。配信元の取得が一時的に失敗しても、以前に取得した30日以内の更新を引き継ぎます。ワークフローがデータを書き戻すため、既定ブランチにはActionsからの更新を許可してください。

[GitHub Pages の設定](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site) · [GitHub Actions のスケジュール](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## 収集する情報

- 収集先は [sources.json](sources.json) で管理します。公式RSSの形式や、公開されている新着一覧の形式ごとに収集処理を共通化しています。
- 話数や個別話リンクが一覧にある場合はそれを表示します。作品単位の更新欄から取得した場合は作品ページに案内します。日時の扱いは日本時間です。
- ニコニコ漫画は公式チャンネルのRSSを利用します。COMIC FUZの収集範囲は、芳文社のニコニコFUZチャンネルに掲載された作品です。
- 漫画の本文や各作品の画像は保存していません。配信元ごとに閲覧条件が異なります。
- マンガワンは収集元の候補です。公開ページから収集できる形で更新一覧を確認できていません。

<details>
<summary>ヘッダーイラスト</summary>

組み込みの ImageGen で制作し、[site/assets/hero.webp](site/assets/hero.webp) に収録しています。

> Use case illustration-story. Asset type Japanese web manga update dashboard hero banner, artwork only. Wide 3:2 original limited-palette manga illustration, full bleed. An expressive college-age manga reader with short windswept black hair, dark headphones around their neck and a pale teal jacket reads an open comic book, amused, dynamic three-quarter view. Surround them with tilted comic panels showing a little white cat and a city rooftop, black ink speed lines and carefully printed halftone textures. Bold ink hand-drawn pen outlines, clean graphic screen-print aesthetic, cool deep teal (#007b77), light mint, ink-black and white with a few acid-yellow accent marks, medium-high contrast. Concentrate the character and interesting framed panels around center-right because the left area will partly blend with a text background. Sharp simple silhouettes and substantial negative space framing. No manga characters from existing works, no text, no letters, no speech or branding, no watermark.

</details>
