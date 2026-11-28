"""Avaliacao sobre dados/scores_ro.parquet: IC por bootstrap em blocos de mes e calibracao."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import expit, logit
from sklearn.metrics import average_precision_score, roc_auc_score

from features import FEATURES

SCORES = Path("dados/scores_ro.parquet")
MODELOS = ["persistencia", "logistica", "lightgbm", "mlp"]
PROB = ["logistica", "lightgbm", "mlp"]
METRICAS = [("pr_auc", "PR-AUC"), ("roc_auc", "ROC-AUC"), ("rec_top5", "recall top5%")]
TOPO = 0.05
BLOCO = 6       # alvos de meses vizinhos se sobrepoem em 5/6: meses nao sao independentes
N_BOOT = 300
JANELA_RECAL = 12
ATRASO = 6      # rotulo da referencia r so e conhecido em r + 6


def main():
    meta = json.loads(SCORES.with_suffix(".meta.json").read_text())
    assert meta["features"] == FEATURES, "scores gerados com outras features: rode gerar_scores.py"
    s = pd.read_parquet(SCORES).sort_values("mes_ref").reset_index(drop=True)
    todos = np.sort(s["mes_ref"].drop_duplicates().to_numpy())
    assert (np.diff(todos.astype("datetime64[M]")).astype(int) == 1).all(), "meses nao contiguos"
    s["_m"] = np.searchsorted(todos, s["mes_ref"].to_numpy())
    s["ano"] = s["mes_ref"].dt.year

    # ---------- 1) IC 95% por bootstrap circular em blocos de meses (so teste) ----------
    te = s[s["particao"] == "teste"].reset_index(drop=True)
    y = te["alvo"].to_numpy()
    meses = np.sort(te["mes_ref"].drop_duplicates().to_numpy())
    idx_mes = np.searchsorted(meses, te["mes_ref"].to_numpy())
    n_m = len(meses)
    k = int(TOPO * te["celula_id"].nunique())
    sc = {m: te[m].to_numpy() for m in MODELOS}
    TP = {}
    for m in MODELOS:
        rank = te.groupby("mes_ref")[m].rank(method="first", ascending=False)
        sel = (rank <= k).to_numpy() & (y == 1)
        TP[m] = np.bincount(idx_mes, weights=sel.astype(float), minlength=n_m)
    P = np.bincount(idx_mes, weights=y.astype(float), minlength=n_m)

    def pontual(m, met):
        if met == "pr_auc":
            return average_precision_score(y, sc[m])
        if met == "roc_auc":
            return roc_auc_score(y, sc[m])
        return TP[m].sum() / P.sum()

    rng = np.random.default_rng(0)
    n_blocos = int(np.ceil(n_m / BLOCO))
    res = {(m, met): np.empty(N_BOOT) for m in MODELOS for met, _ in METRICAS}
    for rep in range(N_BOOT):
        inicios = rng.integers(0, n_m, n_blocos)
        sorteio = ((inicios[:, None] + np.arange(BLOCO)) % n_m).ravel()
        cont = np.bincount(sorteio, minlength=n_m).astype(float)
        w = cont[idx_mes]
        mk = w > 0
        for m in MODELOS:
            res[(m, "pr_auc")][rep] = average_precision_score(y[mk], sc[m][mk], sample_weight=w[mk])
            res[(m, "roc_auc")][rep] = roc_auc_score(y[mk], sc[m][mk], sample_weight=w[mk])
            res[(m, "rec_top5")][rep] = (cont @ TP[m]) / (cont @ P)

    print(f"TESTE: estimativa e IC 95% (bootstrap em blocos de {BLOCO} meses, {N_BOOT} reamostragens)")
    for m in MODELOS:
        partes = []
        for met, nome in METRICAS:
            lo, hi = np.percentile(res[(m, met)], [2.5, 97.5])
            partes.append(f"{nome} {pontual(m, met):.3f} [{lo:.3f}, {hi:.3f}]")
        print(f"{m:<13}" + " | ".join(partes))

    print("\nDiferencas pareadas A - B (IC 95%; * = IC nao inclui 0)")
    for a, b in [("mlp", "lightgbm"), ("mlp", "logistica"), ("lightgbm", "logistica"), ("mlp", "persistencia")]:
        partes = []
        for met, nome in METRICAS:
            lo, hi = np.percentile(res[(a, met)] - res[(b, met)], [2.5, 97.5])
            marca = "" if lo <= 0 <= hi else " *"
            partes.append(f"{nome} {pontual(a, met) - pontual(b, met):+.3f} [{lo:+.3f}, {hi:+.3f}]{marca}")
        print(f"{a} - {b}: " + " | ".join(partes))

    # ---------- 2) calibracao por ano (val + descartado + teste: todos fora do treino) ----------
        print("\nPR-AUC por ano no teste (taxa real %)")
    linhas = []
    for ano, g in te.groupby(te["mes_ref"].dt.year):
        linha = {"ano": ano, "taxa_%": round(100 * g["alvo"].mean(), 2)}
        for m in MODELOS:
            linha[m] = round(average_precision_score(g["alvo"], g[m]), 3)
        linhas.append(linha)
    print(pd.DataFrame(linhas).to_string(index=False))
    por_ano = s.groupby("ano")[["alvo"] + PROB].mean() * 100
    por_ano.insert(0, "linhas", s.groupby("ano").size())
    print("\nProb. media prevista x taxa real por ano (%)")
    print(por_ano.rename(columns={"alvo": "taxa_real"}).round(2).to_string())

    # ---------- 3) recalibracao rolante: so rotulos conhecidos no momento da previsao ----------
    mcol = s["_m"].to_numpy()
    ya = s["alvo"].to_numpy()
    lim = np.searchsorted(mcol, np.arange(len(todos) + 1))

    def fatia(i0, i1):  # meses i0..i1 inclusive
        return slice(lim[i0], lim[i1 + 1])

    teste_m = np.unique(mcol[(s["particao"] == "teste").to_numpy()])
    assert teste_m.min() - (JANELA_RECAL + ATRASO - 1) >= 0, "faltam meses antes do teste"
    for m in PROB:
        lg = logit(np.clip(s[m].to_numpy(), 1e-6, 1 - 1e-6))
        rec = lg.copy()
        for i in teste_m:
            jan = fatia(i - (JANELA_RECAL + ATRASO - 1), i - ATRASO)
            taxa = ya[jan].mean()
            d = brentq(lambda x: expit(lg[jan] + x).mean() - taxa, -10, 10)
            rec[fatia(i, i)] = lg[fatia(i, i)] + d
        s[m + "_rec"] = expit(rec)

    tt = s[s["particao"] == "teste"]
    yt = tt["alvo"].to_numpy()
    print("\nCALIBRACAO no teste (recalibracao: deslocamento do logit com os ultimos 12 meses de rotulos conhecidos)")
    print(f"{'modelo':<10} {'Brier':>8} {'Brier_rec':>10} {'prev/real':>10} {'prev/real_rec':>14}")
    for m in PROB:
        p, pr = tt[m].to_numpy(), tt[m + "_rec"].to_numpy()
        print(f"{m:<10} {((p - yt) ** 2).mean():8.4f} {((pr - yt) ** 2).mean():10.4f} "
              f"{p.mean() / yt.mean():10.2f} {pr.mean() / yt.mean():14.2f}")
    print(f"referencia: Brier de prever sempre a taxa real do teste = {yt.mean() * (1 - yt.mean()):.4f}")
    print("\nMLP por ano no teste (%): taxa real x prevista bruta x prevista recalibrada")
    print((tt.groupby("ano")[["alvo", "mlp", "mlp_rec"]].mean() * 100).round(2).to_string())

    # ---------- 4) confiabilidade do MLP, com resolucao na cauda de maior risco ----------
    pb, pr = tt["mlp"].to_numpy(), tt["mlp_rec"].to_numpy()
    cortes = np.quantile(pb, [0.5, 0.8, 0.9, 0.95, 0.98, 0.99])
    nomes = ["0-50%", "50-80%", "80-90%", "90-95%", "95-98%", "98-99%", "99-100%"]
    faixa = pd.Categorical.from_codes(np.digitize(pb, cortes), nomes)
    conf = (pd.DataFrame({"faixa": faixa, "real": yt, "bruta": pb, "recalib": pr})
            .groupby("faixa", observed=True)
            .agg(linhas=("real", "size"), real=("real", "mean"),
                 bruta=("bruta", "mean"), recalib=("recalib", "mean")))
    conf[["real", "bruta", "recalib"]] *= 100
    print("\nMLP no teste: faixas do score (percentis) x taxa real x prevista (%)")
    print(conf.round(2).to_string())


if __name__ == "__main__":
    main()