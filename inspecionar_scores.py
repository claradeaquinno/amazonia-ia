import json
from pathlib import Path

import pandas as pd

D = Path("dados")

scores = pd.read_parquet(D / "scores_ro.parquet")
print("shape:", scores.shape)
print(scores.dtypes.to_string())
print(scores.head(3).to_string())

meta_path = D / "scores_ro.meta.json"
if not meta_path.exists():
    cand = sorted(D.glob("scores_ro*.json"))
    meta_path = cand[0] if cand else None
print("meta:", meta_path)
if meta_path:
    print(json.dumps(json.load(open(meta_path)), indent=2, ensure_ascii=False)[:2500])

for col in ("mes_ref", "particao", "split", "bloco"):
    if col in scores.columns:
        print(f"\n{col}:")
        print(scores[col].value_counts().sort_index().head(12).to_string())