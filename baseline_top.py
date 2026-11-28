import numpy as np
import pandas as pd
from pathlib import Path

D = Path("dados")
MODELOS = ["persistencia", "logistica", "lightgbm", "mlp"]
CORTES = [0.005, 0.01, 0.02, 0.05, 0.10]

sc = pd.read_parquet(D / "scores_ro.parquet")
al = pd.read_parquet(
    D / "alvo_ro.parquet", columns=["celula_id", "mes_ref", "area_futura_km2"]
)
df = sc.merge(al, on=["celula_id", "mes_ref"], how="left", validate="one_to_one")
assert df["area_futura_km2"].notna().all(), "merge perdeu linhas do alvo"

diverg = ((df["area_futura_km2"] >= 0.10).astype("int8") != df["alvo"]).sum()
print("divergencia entre alvo e area_futura_km2 >= 0.10:", int(diverg))

df = df[df["particao"].isin(["val", "teste"])].copy()
df["ano"] = df["mes_ref"].dt.year


def metricas(score, y, area, frac=None, k=None):
    """Top-k com empates tratados por esperanca (deterministico)."""
    n = len(score)
    k = max(1, int(round(frac * n))) if k is None else max(1, min(int(k), n))
    thr = np.partition(score, n - k)[n - k]
    acima = score > thr
    empate = score == thr
    f = (k - int(acima.sum())) / int(empate.sum())
    hits = y[acima].sum() + f * y[empate].sum()
    km2 = area[acima].sum() + f * area[empate].sum()
    pos, tot = y.sum(), area.sum()
    return (
        hits / k,
        hits / pos if pos else np.nan,
        km2 / tot if tot else np.nan,
    )


# Tabela 1: cortes no total de cada particao (ranking global)
linhas = []
for part, g in df.groupby("particao"):
    y = g["alvo"].to_numpy(np.float64)
    a = g["area_futura_km2"].to_numpy(np.float64)
    n, pos = len(g), y.sum()
    for m in MODELOS:
        s = g[m].to_numpy(np.float64)
        for c in CORTES:
            p, r, ra = metricas(s, y, a, frac=c)
            linhas.append(
                dict(
                    particao=part, modelo=m, corte=f"{c * 100:g}%",
                    precisao=p * 100, recall=r * 100, recall_area=ra * 100,
                    teto_precisao=min(1, pos / max(1, round(c * n))) * 100,
                )
            )
t1 = pd.DataFrame(linhas)
print("\n== Cortes (ranking na particao inteira) ==")
print(t1.round(1).to_string(index=False))
t1.to_csv(D / "baseline_top_cortes.csv", index=False)

# Tabela 2: por ano (ranking dentro do ano) + R-precisao
linhas = []
for (part, ano), g in df.groupby(["particao", "ano"]):
    y = g["alvo"].to_numpy(np.float64)
    a = g["area_futura_km2"].to_numpy(np.float64)
    pos = int(y.sum())
    if pos == 0:
        continue
    for m in MODELOS:
        s = g[m].to_numpy(np.float64)
        p5, r5, ra5 = metricas(s, y, a, frac=0.05)
        pr, _, _ = metricas(s, y, a, k=pos)
        linhas.append(
            dict(
                particao=part, ano=ano, modelo=m, taxa_pos=100 * pos / len(g),
                prec_top5=p5 * 100, recall_top5=r5 * 100,
                recall_area_top5=ra5 * 100, r_precisao=pr * 100,
                teto_top5=min(1, (pos / len(g)) / 0.05) * 100,
            )
        )
t2 = pd.DataFrame(linhas)
print("\n== Por ano (top 5% dentro do ano; R-precisao) ==")
print(t2.round(1).to_string(index=False))
t2.to_csv(D / "baseline_top_ano.csv", index=False)


# Tabela 3: top 5% ranqueado dentro de cada mes
def por_mes(g, col, frac):
    h = k_tot = pos = km2 = tot = 0.0
    for _, x in g.groupby("mes_ref"):
        y = x["alvo"].to_numpy(np.float64)
        a = x["area_futura_km2"].to_numpy(np.float64)
        s = x[col].to_numpy(np.float64)
        k = max(1, int(round(frac * len(x))))
        p, _, ra = metricas(s, y, a, k=k)
        h += p * k
        k_tot += k
        pos += y.sum()
        tot += a.sum()
        if a.sum() > 0:
            km2 += ra * a.sum()
    return h / k_tot, h / pos, km2 / tot


print("\n== Top 5% ranqueado dentro de cada mes ==")
for part, g in df.groupby("particao"):
    for m in MODELOS:
        p, r, ra = por_mes(g, m, 0.05)
        print(
            f"{part:6s} {m:13s} precisao={p * 100:5.1f} "
            f"recall={r * 100:5.1f} recall_area={ra * 100:5.1f}"
        )