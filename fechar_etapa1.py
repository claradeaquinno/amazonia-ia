"""Fechamento da etapa 1 (desmatamento em RO): resultado final no teste.
Config congelada: 13 features, alvo 0,10 km2 em 6 meses, treino estatico (scores_ro.parquet).
Apenas relatorio: nenhuma decisao de modelo, feature ou alvo pode voltar a usar o teste.
"""
import numpy as np
import pandas as pd

SCORES = "dados/scores_ro.parquet"
ALVO = "dados/alvo_ro.parquet"
SAIDA = "dados/resultado_final_etapa1.csv"
MODELOS = ["persistencia", "logistica", "lightgbm", "mlp"]
LIMIAR = 0.10
L, B = 3, 2000


def topo(score, y, area, frac):
    """Top frac de um grupo; empates repartidos por esperanca. -> hits, k, positivos, area_hit, area_tot."""
    n = len(score)
    k = max(1, int(round(frac * n)))
    thr = np.partition(score, n - k)[n - k]
    acima, emp = score > thr, score == thr
    f = (k - int(acima.sum())) / int(emp.sum())
    return (y[acima].sum() + f * y[emp].sum(), k, y.sum(),
            area[acima].sum() + f * area[emp].sum(), area.sum())


def por_mes(df, modelo, frac):
    return np.array([topo(g[modelo].to_numpy(), g["alvo"].to_numpy(float),
                          g["area_futura_km2"].to_numpy(), frac)
                     for _, g in df.groupby("mes_ref", sort=True)], dtype=float)


def metricas(m):
    return dict(prec=m[:, 0].sum() / m[:, 1].sum(), recall=m[:, 0].sum() / m[:, 2].sum(),
                recall_area=m[:, 3].sum() / m[:, 4].sum())


def ic(m, chave, seed=0):
    rng = np.random.default_rng(seed)
    n = len(m)
    nb = int(np.ceil(n / L))
    est = np.empty(B)
    for b in range(B):
        ini = rng.integers(0, n - L + 1, size=nb)
        idx = (ini[:, None] + np.arange(L)).ravel()[:n]
        est[b] = metricas(m[idx])[chave]
    return np.percentile(est, [2.5, 97.5])


def main():
    s = pd.read_parquet(SCORES)
    a = pd.read_parquet(ALVO)[["celula_id", "mes_ref", "area_futura_km2"]]
    for d in (s, a):
        d["mes_ref"] = pd.to_datetime(d["mes_ref"])
    te = s[s["particao"] == "teste"].merge(a, on=["celula_id", "mes_ref"], how="left", validate="one_to_one")
    assert te["area_futura_km2"].notna().all(), "faltou area_futura_km2 em alguma linha do teste"
    assert ((te["area_futura_km2"] >= LIMIAR) == (te["alvo"] == 1)).all(), "alvo diverge da area"
    base = te["alvo"].mean()
    print(f"teste: {len(te):,} linhas | {te['mes_ref'].nunique()} meses "
          f"({te['mes_ref'].min():%Y-%m} a {te['mes_ref'].max():%Y-%m}) | taxa de positivos {100 * base:.2f}%")

    linhas = []
    for frac in (0.01, 0.05):
        for modelo in MODELOS:
            m = por_mes(te, modelo, frac)
            r = metricas(m)
            g = metricas(np.array([topo(te[modelo].to_numpy(), te["alvo"].to_numpy(float),
                                        te["area_futura_km2"].to_numpy(), frac)]))
            lo, hi = ic(m, "prec")
            lo_a, hi_a = ic(m, "recall_area")
            linhas.append(dict(
                top=f"{int(frac * 100)}%", modelo=modelo,
                prec_mes=100 * r["prec"], ic95_inf=100 * lo, ic95_sup=100 * hi,
                lift=r["prec"] / base, recall_mes=100 * r["recall"],
                recall_area_mes=100 * r["recall_area"], rec_area_ic_inf=100 * lo_a, rec_area_ic_sup=100 * hi_a,
                prec_global=100 * g["prec"], recall_global=100 * g["recall"],
                recall_area_global=100 * g["recall_area"]))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Teste: ranking por mes (IC95 em blocos de 3 meses) e ranking global ==")
    print(tab.round(2).to_string(index=False))

    print("\n== Por ano, top 5% por mes (precisao %, recall % e taxa de positivos %) ==")
    te["ano"] = te["mes_ref"].dt.year
    for ano, d in te.groupby("ano"):
        cel = []
        for modelo in ("persistencia", "lightgbm", "mlp"):
            r = metricas(por_mes(d, modelo, 0.05))
            cel.append(f"{modelo} {100 * r['prec']:.1f}/{100 * r['recall']:.1f}")
        print(f"  {ano} (positivos {100 * d['alvo'].mean():.2f}%, {d['mes_ref'].nunique()} meses): " + " | ".join(cel))

    mlp5 = tab[(tab.top == "5%") & (tab.modelo == "mlp")].iloc[0]
    mlp1 = tab[(tab.top == "1%") & (tab.modelo == "mlp")].iloc[0]
    print("\ncriterio de 17/11 (MLP): top 1% >= 45% e top 5% >= 25% de precisao")
    print(f"  top 1%: por mes {mlp1.prec_mes:.1f}% | global {mlp1.prec_global:.1f}%")
    print(f"  top 5%: por mes {mlp5.prec_mes:.1f}% | global {mlp5.prec_global:.1f}%")


if __name__ == "__main__":
    main()
