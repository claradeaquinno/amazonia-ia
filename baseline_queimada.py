"""Baseline de queimadas em RO na VALIDACAO (o teste nao e lido): persistencia, logistica,
LightGBM e MLP. Ranking global no bloco (queimada e sazonal); niveis fixados antes.
Reaproveita ajustar() de comparar_features.py: as colunas q_* sao renomeadas para os nomes
das 13 features de desmatamento (mesma ordem e mesmas transformacoes).
"""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from comparar_features import N_SEM, ajustar
from divisao import particionar
from fechar_etapa1 import ic, metricas
from rede_mlp import SEMENTES

DATASET = "dados/dataset_queimada_ro.parquet"
ALVO = "dados/alvo_queimada_ro.parquet"
SAIDA = "dados/baseline_queimada_val.csv"
SCORES = "dados/scores_queimada_val.parquet"
NIVEIS = [0.005, 0.01, 0.02, 0.05]
MODELOS = ["persistencia", "logistica", "lightgbm", "mlp"]
MAPA = {"q_area_1m": "area_1m", "q_area_3m": "area_3m", "q_area_6m": "area_6m",
        "q_area_12m": "area_12m", "q_meses_com_alerta_12m": "meses_com_alerta_12m",
        "q_meses_desde_ultimo": "meses_desde_ultimo", "q_viz1_area_6m": "viz1_area_6m",
        "q_viz1_area_12m": "viz1_area_12m", "q_viz1_celulas_ativas_12m": "viz1_celulas_ativas_12m",
        "q_viz2_area_12m": "viz2_area_12m"}


def global_meses(score, y, area, idx, n_m, frac):
    """Top frac GLOBAL do bloco; empates repartidos por esperanca. Devolve, por mes,
    [hits, k, positivos, area_hit, area_total] (formato de fechar_etapa1.metricas)."""
    n = len(score)
    k = max(1, int(round(frac * n)))
    thr = np.partition(score, n - k)[n - k]
    acima, emp = score > thr, score == thr
    f = (k - int(acima.sum())) / int(emp.sum())
    w = acima + f * emp
    bc = lambda v: np.bincount(idx, weights=v, minlength=n_m)
    return np.column_stack([bc(w * y), bc(w), bc(y), bc(w * area), bc(area)])


def main():
    df = pd.read_parquet(DATASET)
    a = pd.read_parquet(ALVO, columns=["celula_id", "mes_ref", "area_futura_km2"])
    assert np.array_equal(df["celula_id"].to_numpy(), a["celula_id"].to_numpy()), "ordem das celulas"
    assert np.array_equal(df["mes_ref"].to_numpy(), a["mes_ref"].to_numpy()), "ordem dos meses"
    df["area_futura_km2"] = a["area_futura_km2"].to_numpy()
    df = df.rename(columns=MAPA)
    df["particao"] = particionar(df["mes_ref"])
    tr, va = df[df["particao"] == "treino"], df[df["particao"] == "val"]
    yva = va["alvo"].to_numpy(float)
    area = va["area_futura_km2"].to_numpy(float)
    um, idx = np.unique(va["mes_ref"].to_numpy(), return_inverse=True)
    print(f"treino {len(tr):,} linhas ({100 * tr['alvo'].mean():.2f}% positivos) | "
          f"val {len(va):,} linhas, {len(um)} meses ({100 * yva.mean():.2f}% positivos)", flush=True)

    prob, por_semente = ajustar(tr, va, [], SEMENTES[:N_SEM])
    prob["persistencia"] = va["area_12m"].to_numpy(float)

    print("\nPR-AUC na validacao:", {n: round(average_precision_score(yva, prob[n]), 3) for n in MODELOS})
    print("PR-AUC do MLP por semente:", [round(average_precision_score(yva, p), 3) for p in por_semente])

    base, linhas = yva.mean(), []
    for frac in NIVEIS:
        for nome in MODELOS:
            m = global_meses(prob[nome], yva, area, idx, len(um), frac)
            r = metricas(m)
            lo, hi = ic(m, "prec")
            linhas.append(dict(nivel_pct=100 * frac, modelo=nome, prec=100 * r["prec"],
                               ic95_inf=100 * lo, ic95_sup=100 * hi, lift=r["prec"] / base,
                               recall=100 * r["recall"], recall_area=100 * r["recall_area"]))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Queimadas, validacao (ranking global; IC95 em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))

    pd.DataFrame({"celula_id": va["celula_id"].to_numpy(), "mes_ref": va["mes_ref"].to_numpy(),
                  "alvo": va["alvo"].to_numpy(), "area_futura_km2": area,
                  **{n: prob[n] for n in MODELOS}}).to_parquet(SCORES, index=False)


if __name__ == "__main__":
    main()
