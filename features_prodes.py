import numpy as np
import pandas as pd
import pyarrow.parquet as pq

# --- chaves do dataset (sem alterar o arquivo) ---
cols = pq.read_schema("dados/dataset_ro.parquet").names
assert {"celula_id", "mes_ref"} <= set(cols), f"colunas do dataset_ro: {cols}"
d = pd.read_parquet("dados/dataset_ro.parquet", columns=["celula_id", "mes_ref"])
d["mes_ref"] = pd.to_datetime(d["mes_ref"])

# --- regra anti-vazamento: ano PRODES permitido por mes_ref ---
A, M = d["mes_ref"].dt.year, d["mes_ref"].dt.month
d["ano_prodes"] = np.where(M >= 8, A - 1, A - 2)
assert d["ano_prodes"].between(2008, 2025).all(), d["ano_prodes"].describe()

# --- camadas por célula ---
p = pd.read_parquet("dados/prodes_celulas_ro.parquet")
ab = pd.read_parquet("dados/area_brasil_celulas_ro.parquet").set_index("celula_id")["area_brasil_km2"]
ids = ab.index

def soma(camada):
    return (p[p.camada == camada].groupby("celula_id")["area_km2"].sum()
            .reindex(ids, fill_value=0.0))

hidro, nf, a07 = soma("hidrografia"), soma("nao_floresta"), soma("acumulado_2007")
anos = list(range(2008, 2026))
anual = (p[p.camada == "anual"].pivot_table(index="celula_id", columns="year",
                                            values="area_km2", aggfunc="sum")
         .reindex(index=ids, columns=anos).fillna(0.0))

den = ab.to_numpy()[:, None]
acum = a07.to_numpy()[:, None] + anual.cumsum(axis=1).to_numpy()          # desmat. acumulado até Y
rem = np.clip(den - hidro.to_numpy()[:, None] - nf.to_numpy()[:, None] - acum, 0, None)
a1 = anual.to_numpy()
a3 = anual.T.rolling(3, min_periods=1).sum().T.to_numpy()                  # soma Y-2..Y

n, k = len(ids), len(anos)
tab = pd.DataFrame({
    "celula_id": np.repeat(ids.to_numpy(), k),
    "ano_prodes": np.tile(anos, n),
    "prodes_floresta_rem": np.clip(rem / den, 0, 1).ravel(),
    "prodes_desm_acum": np.clip(acum / den, 0, 1).ravel(),
    "prodes_desm_1a": np.clip(a1 / den, 0, 1).ravel(),
    "prodes_desm_3a": np.clip(a3 / den, 0, 1).ravel(),
    "prodes_nao_floresta": np.repeat(np.clip(nf.to_numpy() / ab.to_numpy(), 0, 1), k),
    "prodes_hidro": np.repeat(np.clip(hidro.to_numpy() / ab.to_numpy(), 0, 1), k),
})

out = d.merge(tab, on=["celula_id", "ano_prodes"], how="left", validate="m:1")
assert len(out) == len(d) and out.filter(like="prodes_").notna().all().all()
out.drop(columns="ano_prodes").to_parquet("dados/prodes_features_ro.parquet")
print(out.filter(like="prodes_").describe().round(3).T.to_string())

# --- checagem descritiva SÓ no período de treino (não olha val/teste) ---
alvo = pd.read_parquet("dados/alvo_ro.parquet", columns=["celula_id", "mes_ref", "alvo"])
alvo["mes_ref"] = pd.to_datetime(alvo["mes_ref"])
tr = out.merge(alvo, on=["celula_id", "mes_ref"])
tr = tr[tr["mes_ref"] <= "2021-12-01"]
q = pd.qcut(tr["prodes_floresta_rem"], 4, duplicates="drop")
print("\ntaxa de positivos por quartil de floresta remanescente (treino):")
print(tr.groupby(q, observed=True)["alvo"].agg(["mean", "size"]).round(4).to_string())
