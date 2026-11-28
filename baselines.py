"""Baselines sobre df[FEATURES] com a divisao temporal de divisao.py."""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, early_stopping
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

from divisao import particionar
from features import FEATURES

DATASET = "dados/dataset_ro.parquet"
TOPO = 0.05  # fracao de celulas sinalizadas por mes
LOG_COLS = [c for c in FEATURES if "area" in c]


def avaliar(modelo, nome, bloco, score, linhas):
    y = bloco["alvo"].to_numpy()
    k = int(TOPO * bloco["celula_id"].nunique())
    rank = (pd.Series(score, index=bloco.index)
            .groupby(bloco["mes_ref"]).rank(method="first", ascending=False))
    sel = (rank <= k).to_numpy()
    ap = average_precision_score(y, score)
    linhas.append({
        "modelo": modelo, "bloco": nome, "taxa_base_pct": round(100 * y.mean(), 2),
        "pr_auc": round(ap, 3), "lift": round(ap / y.mean(), 1),
        "roc_auc": round(roc_auc_score(y, score), 3),
        "prec_top5_pct": round(100 * y[sel].mean(), 1),
        "rec_top5_pct": round(100 * y[sel].sum() / y.sum(), 1),
    })


def preparar(b):
    X = b[FEATURES].copy()
    X[LOG_COLS] = np.log1p(X[LOG_COLS])
    return X


def main():
    df = pd.read_parquet(DATASET)
    df["particao"] = particionar(df["mes_ref"])
    tr, va, te = (df[df["particao"] == n] for n in ("treino", "val", "teste"))
    linhas = []

    # 1) persistencia: ranking pela area alertada nos ultimos 6 meses
    for nome, b in (("val", va), ("teste", te)):
        avaliar("persistencia", nome, b, b["area_6m"].to_numpy(), linhas)
        pred = b["area_6m"] >= 0.10
        print(f"persistencia binaria (area_6m>=0,10) {nome}: "
              f"precisao {100 * b['alvo'][pred].mean():.1f}%, "
              f"recall {100 * b['alvo'][pred].sum() / b['alvo'].sum():.1f}%")

    # 2) regressao logistica (log1p nas areas; escala ajustada so no treino)
    esc = StandardScaler().fit(preparar(tr))
    lr = LogisticRegression(max_iter=1000).fit(esc.transform(preparar(tr)), tr["alvo"])
    for nome, b in (("val", va), ("teste", te)):
        avaliar("logistica", nome, b, lr.predict_proba(esc.transform(preparar(b)))[:, 1], linhas)

    # 3) LightGBM (early stopping na validacao; o teste e a medida honesta)
    gbm = LGBMClassifier(
        n_estimators=1000, learning_rate=0.05, num_leaves=31, min_child_samples=100,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        metric="average_precision", random_state=0, n_jobs=-1, verbose=-1)
    gbm.fit(tr[FEATURES], tr["alvo"], eval_set=[(va[FEATURES], va["alvo"])],
            callbacks=[early_stopping(50, verbose=False)])
    print(f"lightgbm: melhor iteracao = {gbm.best_iteration_}")
    for nome, b in (("val", va), ("teste", te)):
        avaliar("lightgbm", nome, b, gbm.predict_proba(b[FEATURES])[:, 1], linhas)

    print(pd.DataFrame(linhas).to_string(index=False))
    ganho = pd.Series(gbm.booster_.feature_importance(importance_type="gain"), index=FEATURES)
    print("importancia (ganho, %) no lightgbm:")
    print((100 * ganho / ganho.sum()).sort_values(ascending=False).round(1).to_string())


if __name__ == "__main__":
    main()