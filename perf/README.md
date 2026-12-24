# 検索結果の速度と一致検査

開発ブランチ用。配信ファイルの再生成と検査はルートで `node pipeline/build-search.mjs`、`node pipeline/build-search.mjs --check` を実行する。従来の索引とmanifestは入力として残す。結果画面に埋め込む版の識別子も同時に更新する。新しいファイルの配布は別途公開検査が必要。

## 再現方法

WindowsでPython、Playwright、ChromeとNode.jsを使う。いずれもリポジトリのルートで実行する。基準版の作業フォルダと、各段階の作業フォルダは別に用意する。下記は最終版の計測ツールを使う例。フォルダ名は手元に合わせる。生ログの上書きを避けるため新しい作業フォルダで始める。

```powershell
$base="E:/TSUGIITO-builds/disease-20261220"
$trial="."
python -B perf/bench.py base $base --freeze
python -B perf/bench.py isolated0 $base --cases Maf --jobs 1
python -B perf/audit.py $base golden
python -B perf/audit.py $base repeat
python -B perf/ui.py $base baseui-ordered
python -B perf/ui.py $base baseui-ordered2
python -B perf/options.py $base base
python -B perf/profile.py $base base
# 各段階で $trial と $s を替える。比較対象を先に $base に固定する。
$s="s2"
python -B perf/bench.py $s $base $trial
python -B perf/bench.py "${s}solo" $base $trial --cases Maf --jobs 1
python -B perf/summary.py $s "${s}solo"
python -B perf/compare.py $s
# compare.py の repeat 行に出た条件を --cases にカンマ区切りで渡す。
python -B perf/audit.py $trial $s
python -B perf/ui.py $trial $s
python -B perf/options.py $trial $s
python -B perf/race.py $trial $s
python -B perf/switch.py $s $base $trial
python -B perf/profile.py $trial $s
```

## 絞り込み後の並び順を検査する場合

上の手順は高速化時点の旧仕様との比較用。絞り込み後の順序を検査する場合は、上の `ui.py` の実行を次の2行に置き換える。

```powershell
python -B perf/ui.py $base baseui-filtered --filtered
python -B perf/ui.py $trial filtered --filtered
```

基準版のブラウザ内で、絞り込み後のカードに基準版の並べ替え関数を適用し、ページ分割前の順序を決める。元のファイルと旧仕様の比較記録は保存する。開発版は配信コードをそのまま実行する。23画面の照合に加え、計測時のデータで代謝疾患の先頭5組、各タブ、フィルター解除と履歴復元を確認する。`audit.py` の疾患・複合検索は旧仕様と同じ順に入力した索引の照合用。画面の並び順は `ui.py` で確認する。

## 判定範囲

- `bench.py`の9条件はナビゲーション開始から表が表示され、連続した描画フレームで件数と行IDが変わらなくなるまで。トップ経由はフォーム確定時を起点にする。カード直リンクでは詳細が開くことも必要。詳細の先読み後にも同じ列を再照合する。主要判定は並列実行なしのMaf。9条件は最大8並列で交互に測るので、時間は各試験内で比較する。
- `audit.py`は実データをChrome内の検索関数に一括で通す。行IDの順序、重複、両側のタブ、2種のMGI順、比較対象なしの行、スコアを含む全カードの値、階層、件数を照合する。単独検索の全件をブラウザ操作で開く試験ではない。未検査OFFでは非表示の索引を除外、ONでは全件を照合する。複合条件は固定例とシード20261220の120例。提供されていない任意の昇降順や全条件の直積は検査対象外。
- `ui.py`は旧版のRank列だけを比較対象から外し、新版にその列が残っていないことを検査する。描画の分割が終わってから表示文字列、リンク、フォームを比較する。病名の絞り込み、タブ、戻る・進む、表現型と疾患の相互絞り込みと解除、カード2種類、詳細検索を含む。`options.py`は全候補の順序と件数、グリッド、モデル別の件数、疾患表示とリンク、未検査だけで該当する遺伝子などを調べる。
- `race.py`は通信失敗、再試行、解除と再選択、検索の切り替え、通信順の入れ替え、旧版の混入を調べる。`switch.py`は未検査を有効にしたときの待ち時間を4並列で測る。
- `profile.py`は別試験でJSON解析と主な同期関数を計測する。通信と並行する部分や入れ子の区間があり、合計値は出さない。計器の負荷も含む。JSヒープはChromeがその時点で報告する値でありピークや回収後の常駐量を表さない。
- `.cache/perf/` の *.config.json に環境、SHA、manifest、入力ハッシュ、*.jsonl に各回の時間、メモリ、通信明細、失敗を保存する。*.csv が端末別、キャッシュ別の集計。*-diff.json が不一致。圧縮済みの期待値と試験出力は同じ場所にある。基準版の作業フォルダとSHAが変わった場合は停止する。試作版で期待値を更新しない。

## 検索結果のページ分割とスクロール

開発版を起動し、`python -B perf/pages.py http://localhost:8702/results.html`で確認する。Chromeを使う。別のChromium実行ファイルを使う場合は環境変数`CHROMIUM_PATH`に指定する。疾患と表現型で絞り込んだ同じ検索で、ページをまたぐカードIDと順序、履歴、絞り込み、一覧内外のホイール操作を検査する。上記の`ui.py`の旧版との比較には、ページ分割や順位の表示による差も含まれる。
