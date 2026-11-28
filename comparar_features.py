"""Etapa 1c: baseline (13 features) x candidato (13 + dinamica) em 2 dobras temporais.

Usa SO treino e validacao: a dobra A fica inteira dentro da particao 'treino'
(treino ate 2020-06, purga de 6 meses, validacao em 2021) e a dobra B e a oficial
(treino -> val). O teste nao e lido nem usado em nenhuma conta.
Rode antes: python features_dinamica.py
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
from features_dinamica import DINAMICA, SAIDA as DINAMICA_PATH
from rede_mlp import SEMENTES, prever, treinar

SAIDA = "dados/comparacao_features_dinamica.csv"
N_SEM = 3  # sementes do MLP por ajuste
MODELOS = ("logistica", "lightgbm", "mlp")


def mensal(score, y, meses, frac=0.05):
    """Por mes: acertos esperados no top 5%, tamanho do corte e positivos (empates por esperanca)."""
    hits, ks, pos = [], [], []
    for m in np.unique(meses):
        i = meses == m
        s, yy = score[i], y[i]
        n = len(s)
        k = max(1, int(round(frac * n)))
        thr = np.partition(s, n - k)[n - k]
        acima = s > thr
        empate = s == thr
        f = (k - int(acima.sum())) / int(empate.sum())
        hits.append(yy[acima].sum() + f * yy[empate].sum())
        ks.append(k)
        pos.append(yy.sum())
    return np.array(hits), np.array(ks, dtype=float), np.array(pos)


def resumir(hits, ks, pos):
    return hits.sum() / ks.sum(), hits.sum() / pos.sum()  # precisao, recall (agregados)


def ic_bloco(d, k, L=3, B=2000, seed=0):
    """IC 95% da diferenca de precisao: bootstrap em blocos de L meses consecutivos."""
    rng = np.random.default_rng(seed)
    n = len(d)
    nb = int(np.ceil(n / L))
    est = np.empty(B)
    for b in range(B):
        ini = rng.integers(0, n - L + 1, size=nb)
        idx = (ini[:, None] + np.arange(L)).ravel()[:n]
        est[b] = d[idx].sum() / k[idx].sum()
    return np.percentile(est, [2.5, 97.5])


def matriz(df, extras):
    """Entrada de logistica/MLP: as 13 features como no treino original + as novas (log1p nas areas)."""
    base = preparar(df)
    assert base.shape[1] == len(FEATURES), "preparar() nao devolve as 13 features esperadas"
    if not extras:
        return base
    ex = df[extras].to_numpy(dtype="float64").copy()
    for c, col in enumerate(extras):
        if "area" in col:
            ex[:, c] = np.log1p(ex[:, c])
    return np.hstack([base, ex])


def ajustar(tr, va, extras, sementes):
    cols = FEATURES + extras
    Xtr_raw, Xva_raw = matriz(tr, extras), matriz(va, extras)
    esc = StandardScaler().fit(Xtr_raw)  # escala so do treino da dobra
    Xtr, Xva = esc.transform(Xtr_raw), esc.transform(Xva_raw)
    ytr, yva = tr["alvo"].to_numpy(), va["alvo"].to_numpy()
    prob = {}

    lr = LogisticRegression(max_iter=1000).fit(Xtr, ytr)
    prob["logistica"] = lr.predict_proba(Xva)[:, 1]

    gbm = LGBMClassifier(
        n_estimators=1000, learning_rate=0.05, num_leaves=31, min_child_samples=100,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        metric="average_precision", random_state=0, n_jobs=-1, verbose=-1)
    gbm.fit(tr[cols], ytr, eval_set=[(va[cols], yva)],
            callbacks=[early_stopping(50, verbose=False)])
    prob["lightgbm"] = gbm.predict_proba(va[cols])[:, 1]

    t = lambda M: torch.tensor(M, dtype=torch.float32)
    Xtr_t, Xva_t = t(Xtr), t(Xva)
    ytr_t = torch.tensor(ytr, dtype=torch.float32)
    por_semente = []
    for s in sementes:
        modelo, _, _ = treinar(s, Xtr_t, ytr_t, Xva_t, yva)
        por_semente.append(np.asarray(prever(modelo, Xva_t), dtype=np.float64))
    prob["mlp"] = np.mean(por_semente, axis=0)
    return prob, por_semente


def main():
    df = pd.read_parquet(DATASET)
    dina = pd.read_parquet(DINAMICA_PATH)
    dina["mes_ref"] = dina["mes_ref"].astype(df["mes_ref"].dtype)
    n0 = len(df)
    df = df.merge(dina, on=["celula_id", "mes_ref"], how="left", validate="one_to_one")
    assert len(df) == n0 and df[DINAMICA].notna().all().all(), "merge das features dinamicas falhou"
    df["particao"] = particionar(df["mes_ref"])

    mes = df["mes_ref"]
    tr_a = mes <= pd.Timestamp("2020-06-01")
    va_a = (mes >= pd.Timestamp("2021-01-01")) & (mes <= pd.Timestamp("2021-12-01"))
    assert (df.loc[tr_a | va_a, "particao"] == "treino").all(), "dobra A saiu da particao treino"
    dobras = {
        "A": (df[tr_a], df[va_a]),
        "B": (df[df["particao"] == "treino"], df[df["particao"] == "val"]),
    }
    del df

    res = {}
    for dobra, (tr, va) in dobras.items():
        yva, meses = va["alvo"].to_numpy(), va["mes_ref"].to_numpy()
        print(f"\ndobra {dobra}: treino {len(tr):,} linhas ({tr['mes_ref'].min():%Y-%m} a "
              f"{tr['mes_ref'].max():%Y-%m}) | val {len(va):,} linhas ({va['mes_ref'].min():%Y-%m} a "
              f"{va['mes_ref'].max():%Y-%m}) | positivos na val: {100 * yva.mean():.2f}%", flush=True)
        for conjunto, extras in (("base", []), ("dinamica", DINAMICA)):
            prob, por_semente = ajustar(tr, va, extras, SEMENTES[:N_SEM])
            for modelo, p in prob.items():
                h, k, pos = mensal(p, yva, meses)
                res[(dobra, conjunto, modelo)] = dict(
                    hits=h, k=k, pos=pos, prauc=average_precision_score(yva, p))
            sem = [100 * resumir(*mensal(ps, yva, meses))[0] for ps in por_semente]
            print(f"  {conjunto:<8} MLP por semente (precisao top 5%): "
                  + " ".join(f"{x:.1f}" for x in sem), flush=True)

    linhas = []
    for dobra in dobras:
        for modelo in MODELOS:
            b, c = res[(dobra, "base", modelo)], res[(dobra, "dinamica", modelo)]
            pb, rb = resumir(b["hits"], b["k"], b["pos"])
            pc, rc = resumir(c["hits"], c["k"], c["pos"])
            lo, hi = ic_bloco(c["hits"] - b["hits"], b["k"])
            linhas.append(dict(
                dobra=dobra, modelo=modelo,
                prec_base=pb * 100, prec_dinamica=pc * 100, delta_prec=(pc - pb) * 100,
                ic95_inf=lo * 100, ic95_sup=hi * 100,
                recall_base=rb * 100, recall_dinamica=rc * 100,
                prauc_base=b["prauc"], prauc_dinamica=c["prauc"],
                delta_prauc=c["prauc"] - b["prauc"]))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Baseline x +dinamica (validacao; top 5% por mes; IC95 por bootstrap em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))


if __name__ == "__main__":
    main()