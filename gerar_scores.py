"""Treina logistica, LightGBM e MLP (5 sementes); salva scores de val, descartado e teste."""
import json

import numpy as np
import pandas as pd
import torch
from lightgbm import LGBMClassifier, early_stopping
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import StandardScaler

from baselines import DATASET, preparar
from divisao import particionar
from features import FEATURES
from rede_mlp import SEMENTES, prever, treinar

SAIDA = "dados/scores_ro.parquet"


def main():
    df = pd.read_parquet(DATASET)
    df["particao"] = particionar(df["mes_ref"])
    tr = df[df["particao"] == "treino"]
    va = df[df["particao"] == "val"]
    fora = df[df["particao"] != "treino"]  # val, descartado e teste

    esc = StandardScaler().fit(preparar(tr))  # escala so do treino
    Xtr, Xva, Xfora = (esc.transform(preparar(b)) for b in (tr, va, fora))

    out = fora[["celula_id", "mes_ref", "alvo"]].copy()
    out["particao"] = fora["particao"].astype(str)
    out["persistencia"] = fora["area_6m"].to_numpy()

    lr = LogisticRegression(max_iter=1000).fit(Xtr, tr["alvo"])
    out["logistica"] = lr.predict_proba(Xfora)[:, 1].astype("float32")

    gbm = LGBMClassifier(
        n_estimators=1000, learning_rate=0.05, num_leaves=31, min_child_samples=100,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        metric="average_precision", random_state=0, n_jobs=-1, verbose=-1)
    gbm.fit(tr[FEATURES], tr["alvo"], eval_set=[(va[FEATURES], va["alvo"])],
            callbacks=[early_stopping(50, verbose=False)])
    out["lightgbm"] = gbm.predict_proba(fora[FEATURES])[:, 1].astype("float32")

    t = lambda M: torch.tensor(M, dtype=torch.float32)
    Xtr_t, Xva_t, Xfora_t = t(Xtr), t(Xva), t(Xfora)
    ytr_t = torch.tensor(tr["alvo"].to_numpy(), dtype=torch.float32)
    yva = va["alvo"].to_numpy()
    p_mlp = np.zeros(len(fora))
    for s in SEMENTES:
        modelo, _, ep = treinar(s, Xtr_t, ytr_t, Xva_t, yva)
        p_mlp += prever(modelo, Xfora_t) / len(SEMENTES)
        print(f"mlp semente {s}: melhor epoca {ep}")
    out["mlp"] = p_mlp.astype("float32")

    out.to_parquet(SAIDA, index=False)
    with open(SAIDA.replace(".parquet", ".meta.json"), "w") as f:
        json.dump({"features": FEATURES, "sementes": SEMENTES}, f, indent=2)

    te = (out["particao"] == "teste").to_numpy()
    print(f"linhas salvas: {len(out):,}")
    for m in ("persistencia", "logistica", "lightgbm", "mlp"):
        print(f"PR-AUC teste {m}: {average_precision_score(out.loc[te, 'alvo'], out.loc[te, m]):.3f}")


if __name__ == "__main__":
    main()