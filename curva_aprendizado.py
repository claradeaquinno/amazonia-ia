"""Etapa 1b: curva de aprendizado (25%, 50% e 100% do treino), avaliada SO na validacao.

Mesmo pipeline do script de treino: mesma escala (ajustada no treino usado),
mesmos hiperparametros, mesma funcao treinar/prever do MLP. Nao le o teste
e nao escreve em scores_ro.parquet.
"""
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

SAIDA = "dados/curva_aprendizado_val.csv"
SORTEIOS = {0.25: 3, 0.5: 3, 1.0: 1}  # fracao do treino -> numero de sorteios de celulas
N_SEM = 3  # sementes do MLP por ajuste (o treino final usa todas)


def top5_mensal(score, y, meses, frac=0.05):
    """Precisao e recall no top 5% rankeado dentro de cada mes (empates por esperanca)."""
    hits = k_tot = pos = 0.0
    for m in np.unique(meses):
        i = meses == m
        s, yy = score[i], y[i]
        n = len(s)
        k = max(1, int(round(frac * n)))
        thr = np.partition(s, n - k)[n - k]
        acima = s > thr
        empate = s == thr
        f = (k - int(acima.sum())) / int(empate.sum())
        hits += yy[acima].sum() + f * yy[empate].sum()
        k_tot += k
        pos += yy.sum()
    return hits / k_tot, hits / pos


def ajustar(tr_sub, va, sementes):
    """Treina logistica, LightGBM e MLP em tr_sub e devolve as probabilidades em va."""
    esc = StandardScaler().fit(preparar(tr_sub))
    Xtr, Xva = esc.transform(preparar(tr_sub)), esc.transform(preparar(va))
    ytr, yva = tr_sub["alvo"].to_numpy(), va["alvo"].to_numpy()
    prob = {}

    lr = LogisticRegression(max_iter=1000).fit(Xtr, ytr)
    prob["logistica"] = lr.predict_proba(Xva)[:, 1]

    gbm = LGBMClassifier(
        n_estimators=1000, learning_rate=0.05, num_leaves=31, min_child_samples=100,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        metric="average_precision", random_state=0, n_jobs=-1, verbose=-1)
    gbm.fit(tr_sub[FEATURES], ytr, eval_set=[(va[FEATURES], yva)],
            callbacks=[early_stopping(50, verbose=False)])
    prob["lightgbm"] = gbm.predict_proba(va[FEATURES])[:, 1]

    t = lambda M: torch.tensor(M, dtype=torch.float32)
    Xtr_t, Xva_t = t(Xtr), t(Xva)
    ytr_t = torch.tensor(ytr, dtype=torch.float32)
    p = np.zeros(len(va))
    for s in sementes:
        modelo, _, _ = treinar(s, Xtr_t, ytr_t, Xva_t, yva)
        p += prever(modelo, Xva_t) / len(sementes)
    prob["mlp"] = p
    return prob


def main():
    df = pd.read_parquet(DATASET)
    df["particao"] = particionar(df["mes_ref"])
    tr = df[df["particao"] == "treino"]
    va = df[df["particao"] == "val"]
    del df
    yva = va["alvo"].to_numpy()
    meses = va["mes_ref"].to_numpy()
    celulas = tr["celula_id"].unique()

    linhas = []
    for frac, n_sort in SORTEIOS.items():
        for sorteio in range(n_sort):
            if frac < 1.0:
                rng = np.random.default_rng(1000 * sorteio + int(frac * 100))
                ids = rng.choice(celulas, size=int(round(frac * len(celulas))), replace=False)
                sub = tr[tr["celula_id"].isin(ids)]
            else:
                sub = tr
            prob = ajustar(sub, va, SEMENTES[:N_SEM])
            for modelo, p in prob.items():
                prec, rec = top5_mensal(p, yva, meses)
                linhas.append(dict(
                    fracao=frac, sorteio=sorteio, linhas_treino=len(sub),
                    positivos_treino=int(sub["alvo"].sum()), modelo=modelo,
                    prec_top5_mes=prec * 100, recall_top5_mes=rec * 100,
                    pr_auc=average_precision_score(yva, p)))
                print(f"fracao={frac:<4} sorteio={sorteio} {modelo:<9} "
                      f"prec={prec * 100:5.1f} recall={rec * 100:5.1f} "
                      f"pr_auc={linhas[-1]['pr_auc']:.3f}", flush=True)

    res = pd.DataFrame(linhas)
    res.to_csv(SAIDA, index=False)
    resumo = (res.groupby(["modelo", "fracao"])[["prec_top5_mes", "recall_top5_mes", "pr_auc"]]
              .agg(["mean", "std"]).round(3))
    print("\n== Resumo (validacao; media e desvio entre sorteios) ==")
    print(resumo.to_string())


if __name__ == "__main__":
    main()