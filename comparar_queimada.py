"""Queimadas, candidato 1: baseline (13 features q_*) x + desmatamento recente (d_*), duas dobras.
So treino e validacao; o teste nao e lido. Metrica principal: PR-AUC; secundarias (ranking global):
recall no top 5% e precisao no top 1%. Criterio fixado antes: delta PR-AUC >= +0,01 nas DUAS dobras,
em LightGBM e MLP.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from baseline_queimada import DATASET, MAPA, global_meses
from comparar_features import MODELOS, N_SEM, ajustar
from divisao import particionar
from fechar_etapa1 import metricas
from rede_mlp import SEMENTES

EXTRAS = ["d_area_12m", "d_viz1_area_12m"]
SAIDA = "dados/comparacao_queimada_desmat.csv"
LIMIAR_DELTA = 0.01


def nivel(p, y, idx, n_m, frac):
    r = metricas(global_meses(p, y, y, idx, n_m, frac))  # area = y (so para preencher o formato)
    return 100 * r["prec"], 100 * r["recall"]


def main():
    df = pd.read_parquet(DATASET).rename(columns=MAPA)
    df["particao"] = particionar(df["mes_ref"])
    mes = df["mes_ref"]
    tr_a = mes <= pd.Timestamp("2020-06-01")
    va_a = (mes >= pd.Timestamp("2021-01-01")) & (mes <= pd.Timestamp("2021-12-01"))
    assert (df.loc[tr_a | va_a, "particao"] == "treino").all(), "dobra A saiu da particao treino"
    dobras = {"A": (df[tr_a], df[va_a]),
              "B": (df[df["particao"] == "treino"], df[df["particao"] == "val"])}
    del df

    linhas = []
    for dobra, (tr, va) in dobras.items():
        y = va["alvo"].to_numpy(float)
        um, idx = np.unique(va["mes_ref"].to_numpy(), return_inverse=True)
        print(f"\ndobra {dobra}: treino {len(tr):,} ({100 * tr['alvo'].mean():.2f}% positivos) | "
              f"val {len(va):,} ({100 * y.mean():.2f}% positivos)", flush=True)
        res = {}
        for conj, extras in (("base", []), ("desmat", EXTRAS)):
            prob, por_semente = ajustar(tr, va, extras, SEMENTES[:N_SEM])
            res[conj] = prob
            print(f"  {conj:<7} PR-AUC do MLP por semente: "
                  + " ".join(f"{average_precision_score(y, p):.3f}" for p in por_semente), flush=True)
        for modelo in MODELOS:
            b, c = res["base"][modelo], res["desmat"][modelo]
            pb, pc = average_precision_score(y, b), average_precision_score(y, c)
            p1b, _ = nivel(b, y, idx, len(um), 0.01)
            p1c, _ = nivel(c, y, idx, len(um), 0.01)
            _, r5b = nivel(b, y, idx, len(um), 0.05)
            _, r5c = nivel(c, y, idx, len(um), 0.05)
            linhas.append(dict(dobra=dobra, modelo=modelo, prauc_base=pb, prauc_desmat=pc,
                               delta_prauc=pc - pb, prec_top1_base=p1b, prec_top1_desmat=p1c,
                               recall_top5_base=r5b, recall_top5_desmat=r5c))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Queimadas: baseline x +desmatamento recente (validacao; ranking global) ==")
    print(tab.round(3).to_string(index=False))

    print(f"\ncriterio (delta PR-AUC >= +{LIMIAR_DELTA:.2f} nas duas dobras; LightGBM e MLP):")
    ok = True
    for modelo in ("lightgbm", "mlp"):
        d = tab[tab["modelo"] == modelo].set_index("dobra")["delta_prauc"]
        passa = bool((d >= LIMIAR_DELTA).all())
        ok &= passa
        print(f"  {modelo:<9} dobra A {d['A']:+.3f} | dobra B {d['B']:+.3f} -> {'ok' if passa else 'falha'}")
    print(f"  -> desmatamento recente: {'ATENDE' if ok else 'NAO ATENDE'}")


if __name__ == "__main__":
    main()
