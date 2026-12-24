# 一般疾患と希少疾患の索引

2026年12月20日に確認。Python 3.11以上の標準ライブラリとNode.js 22以上を使用する。乱数は使わない。

## 再生成

既存のhuman_disease.pyとdisease_classes.pyの手順でOrphanetとMGIのファイルを作成し、以下を開発版のルートで実行する。

```sh
python -B pipeline/disease_extension.py --fetch
python -B pipeline/disease_extension.py --check
node --test tests/disease.test.mjs tests/disease_browse.test.mjs tests/disease_extension.test.mjs
```

入力は.cache/clinicalのclingen.csv、gwas.zip、hgnc.tsv、.cache/mondo/mondo.obo、docs/data/disease.json。出力はdocs/data/disease_extension.json。初回取得後に提供元が更新された場合は、当時のファイルを手元の保管先から指定する。入力版はSHA-256で固定した。別の版を使う前に、配布条件、列定義とID対応、件数および個別の検索結果を再確認する。生のカタログを配布物に加えない。

## 根拠と再利用

- [MONDO](https://mondo.monarchinitiative.org/pages/download/)の2026年12月1日版からヒト疾患、英語表記、分類経路、両方向で一意な完全一致IDを抽出した。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。詳細はmondo_index.md。既存のORPHA IDを優先し、完全一致のない項目は統合しない。連続量や近似する疾患名を文字列で対応付けない。
- [ClinGen](https://search.clinicalgenome.org/kb/gene-validity/download)は2026年12月19日生成。疾患ごとにModerate、Strong、Definitiveと評価された遺伝子と、遺伝形式、評価日、原資料へのリンクを追加した。[利用条件](https://www.clinicalgenome.org/docs/terms-of-use/)はCC0。
- [HGNC](https://www.genenames.org/about/license/)の2026年12月18日版はCC0。Approvedのうち、単一のEnsembl遺伝子IDに一意に対応するHGNC IDを使う。マウスとの対応は既存のMGIによる。
- [NHGRI–EBI GWAS Catalog](https://www.ebi.ac.uk/gwas/docs/citation/)（[Cerezoら、2025年](https://doi.org/10.1093/nar/gkae1070)）の12月8日付の関連表から、発表済みの研究の事実項目を12月20日に取得した。原著PMID、研究ID、rs番号、収載P値、変異注釈を残した。[EMBL-EBI利用条件](https://www.ebi.ac.uk/about/terms-of-use/)および提供者の権利が適用される。カタログ全体、原文、要約統計は同梱しない。Webに使う派生索引とアーカイブへの収録には同じ出典と条件を明記し、公開・Zenodo登録前に最新版と個別制限を再確認する。
- [GWAS列定義](https://www.ebi.ac.uk/gwas/docs/fileheaders/)のSNP_GENE_IDSには、この版ではENSG識別子が入っていた。単一疾患ID、単一rs番号、単一遺伝子内、収載P値が正で5×10⁻⁸未満、著者記載・マッピング・HGNCの遺伝子記号が全て一致する行を対象にした。CONTEXTはmissense_variant、stop_gained、stop_lost、start_lost、frameshift_variant、inframe_deletion、inframe_insertionに限った。完全に重複する表示項目は1件とし、同一の疾患と遺伝子の複数の独立した根拠は保持する。機能への効果、原因関係、リスクの増減は推定しない。非コード領域の関連は対象外。
- 糖尿病の入口はMONDO:0005015とORPHA:101952の検索対象の和集合。メンバーの重複は除く。両分類の意味を等置せず、元の分類と個別疾患を別途選べる。一般的な語順や略称は検索語として追加した。hypertensionは高血圧性疾患の検索語であり、本態性高血圧に限定した検索とは区別する。検索ボタンの数は重複を除いたカード数。スコアや順位、マウス解析には使用しない。
