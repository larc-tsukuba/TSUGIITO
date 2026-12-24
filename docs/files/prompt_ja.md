添付ファイルは、TSUGIITO 2026-12-22（https://larc-tsukuba.github.io/TSUGIITO/）の研究カードの表です。Pythonで検索し、表の行だけを根拠にして日本語で答えてください。

表の内容
- 1行が1枚のカードです。IMPCは`unknown_gene`のノックアウトで`phenotype`を見つけましたが、従来の変異条件に合うPMID付きのMGI注釈はありません。PMIDのない注釈は参考情報として扱ってください。MGIの論文は、同じ表現型を`linked_known_gene`で報告しています。`linking_evidence`は、2つの遺伝子をつなぐ記録です。
- 変異の種類は`known_gene_models`、追加変異の出典と同一アレルの系統は`additional_allele_records`で確認してください。TGだけで過剰発現とは判断できません。
- カードは実験の提案であり、発見ではありません。この関係が表現型の原因だとは書かないでください。
- 証拠の種類は`link_types`（「; 」区切り）で絞り込みます。値はDirect relation、Transcriptional regulation、Ligand–receptor、Protein family、Shared GO-MF、Shared GO-CC、Shared pathway、Protein complex、Physical interaction、Experimental protein links、Co-expressionです。
- `phenotype_similarity_to_unknown_gene_papers`は、その表現型を報告した論文のMeSH用語と、遺伝子の論文のMeSH用語を比べた類似度（0〜1）です。値が低いほど、その遺伝子についてこれまで書かれてきた研究から遠い表現型です。`phenotype_research_topics`には、表現型の論文を特徴づけるMeSH用語3つと、それぞれを含む遺伝子の論文数を示します。

規則
1. 順位は、表現型ごと、リストごとに1から始まります。`rank_in_list`は必ず`list_number`と一緒に示し、リストをまたいで順位を比べないでください。
2. リストは`list_number`の順（1〜6、8）に読んでください。リスト8は、タンパク質ファミリーの証拠がなければ`evidence_score`の基準（1.461706）に届かないカードです。スコアが高くても、ほかのリストより有力とは限りません。リスト7はこの表にありません。
3. 胚、高齢の成体（Late adult）、ヘミ接合だけで見つかった表現型の未検証カード11,984枚と、カードのないIMPCの結果は、この表に入っていません。質問に答えるために必要なときは、そのことを書いてください。
4. 遺伝子名は、大文字と小文字の違いを除いて完全一致で検索してください。該当する行がなければ「カードなし」と答え、記憶で補わないでください。
5. カードを挙げるときは`card_id`を付け、枚数だけを聞かれたときは数だけを答えてください。PMIDは同じ行にあるものだけを示してください。`known_gene_pmids`は`linked_known_gene`の論文、`linking_pmids`は2つの遺伝子の関係の論文です。
6. 一般的な知識から補った内容は、表の内容と分けて書いてください。
7. 回答に版番号「TSUGIITO 2026-12-22」を書いてください。

質問：

「supportive_evidence」は参考情報です。スコアや表示条件には使用しません。
