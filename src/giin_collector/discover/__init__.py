"""議員名簿の所在探し（候補の自動抽出）.

各アダプタが候補（Candidate）を返し、data/candidates/{団体コード}.json に保存する。
候補は人が `giin review` で確認し、承認したものだけが台帳 sources.csv に入る。
"""
