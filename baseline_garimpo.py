"""Baseline do garimpo no PA na VALIDACAO (o teste nao e lido): persistencia, logistica, LightGBM, MLP.
Ranking global; niveis fixados antes. 3 sementes e MLP limitado a 25 epocas (5,2M linhas)."""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

import rede_mlp
from baseline_queimada import global_meses
from comparar_features import ajustar
from divisao import particionar
from fechar_etapa1 import ic, metricas

DATASET = "dados/dataset_garimpo_pa.parquet"
SAIDA = "dados/baseline_garimpo_val.csv"
SCORES = "dados/scores_garimpo_val.parquet"
NIVEIS = [0.001, 0.005, 0.01, 0.05]
MODELOS = ["persistencia", "logistica", "lightgbm", "mlp"]
N_SEM, EPOCAS_MAX = 3, 25


def main():
    rede_mlp.EPOCAS = EPOCAS_MAX
    df = pd.read_parquet(DATASET)
    df["particao"] = particionar(df["mes_ref"])
    tr, va = df[df["particao"] == "treino"], df[df["particao"] == "val"]
    del df
    y = va["alvo"].to_numpy(float)
    area = va["area_futura_km2"].to_numpy(float)
    um, idx = np.unique(va["mes_ref"].to_numpy(), return_inverse=True)
    print(f"treino {len(tr):,} linhas ({100 * tr['alvo'].mean():.3f}% positivos) | val {len(va):,} linhas, "
          f"{len(um)} meses ({100 * y.mean():.3f}% positivos, {int(y.sum())} linhas positivas)", flush=True)

    prob, por_semente = ajustar(tr, va, [], rede_mlp.SEMENTES[:N_SEM])
    prob["persistencia"] = va["area_12m"].to_numpy(float)
    print("\nPR-AUC na validacao:", {n: round(average_precision_score(y, prob[n]), 3) for n in MODELOS})
    print("PR-AUC do MLP por semente:", [round(average_precision_score(y, p), 3) for p in por_semente])

    base, linhas = y.mean(), []
    for frac in NIVEIS:
        for nome in MODELOS:
            m = global_meses(prob[nome], y, area, idx, len(um), frac)
            r = metricas(m)
            lo, hi = ic(m, "prec")
            linhas.append(dict(nivel_pct=100 * frac, modelo=nome, prec=100 * r["prec"], ic95_inf=100 * lo,
                               ic95_sup=100 * hi, lift=r["prec"] / base, recall=100 * r["recall"],
                               recall_area=100 * r["recall_area"]))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Garimpo PA, validacao (ranking global; IC95 em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))
    pd.DataFrame({"celula_id": va["celula_id"].to_numpy(), "mes_ref": va["mes_ref"].to_numpy(),
                  "alvo": va["alvo"].to_numpy(), "area_futura_km2": area,
                  **{n: prob[n] for n in MODELOS}}).to_parquet(SCORES, index=False)


if __name__ == "__main__":
    main()
