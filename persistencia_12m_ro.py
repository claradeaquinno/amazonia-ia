"""RO, teste (2024-01 a 2026-03): MLP x persistencia de 6 meses (a da etapa 1) x persistencia de 12 meses
(a usada nas queimadas, no garimpo e nos avisos por estado). So le arquivos existentes; ranking dentro de cada mes."""
import pandas as pd

from fechar_etapa1 import ic, metricas, por_mes

s = pd.read_parquet("dados/scores_ro.parquet")
a = pd.read_parquet("dados/alvo_ro.parquet", columns=["celula_id", "mes_ref", "area_futura_km2"])
d = pd.read_parquet("dados/dataset_ro.parquet", columns=["celula_id", "mes_ref", "area_12m"])
for x in (s, a, d):
    x["mes_ref"] = pd.to_datetime(x["mes_ref"])
te = (s[s["particao"] == "teste"]
      .merge(a, on=["celula_id", "mes_ref"], validate="one_to_one")
      .merge(d, on=["celula_id", "mes_ref"], validate="one_to_one"))
te["pers12"] = te["area_12m"]
nomes = {"mlp": "MLP", "persistencia": "persist. 6m", "pers12": "persist. 12m"}
linhas = []
for frac in (0.0025, 0.005, 0.01, 0.02, 0.05):
    for col, nome in nomes.items():
        m = por_mes(te, col, frac)
        r = metricas(m)
        lo, hi = ic(m, "prec")
        linhas.append(dict(nivel_pct=100 * frac, modelo=nome, prec=100 * r["prec"], ic95_inf=100 * lo,
                           ic95_sup=100 * hi, recall=100 * r["recall"], recall_area=100 * r["recall_area"]))
print(f"teste: {len(te):,} linhas, {te['mes_ref'].nunique()} meses")
print(pd.DataFrame(linhas).round(2).to_string(index=False))
