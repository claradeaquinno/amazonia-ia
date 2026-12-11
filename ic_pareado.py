"""Intervalo pareado (MLP x persistencia de 6 e 12 meses x LightGBM) no teste de RO,
com blocos de 3, 6 e 12 meses. A mesma reamostragem de meses vale para os dois modelos.
Uso: python ic_pareado.py   ->   dados/ic_pareado_ro.csv
"""
import numpy as np
import pandas as pd

SCORES = "dados/scores_ro.parquet"
DATASET = "dados/dataset_ro.parquet"
SAIDA = "dados/ic_pareado_ro.csv"
B = 2000
BLOCOS = (3, 6, 12)
NIVEIS = (0.01, 0.05)
COMPARACOES = [("mlp", "pers12"), ("mlp", "pers6"), ("mlp", "lightgbm")]


def topo(score, y, frac):
    """Top frac de um mes; empates repartidos por esperanca (regra do fechar_etapa1.py)."""
    n = len(score)
    k = max(1, int(round(frac * n)))
    thr = np.partition(score, n - k)[n - k]
    acima, emp = score > thr, score == thr
    f = (k - int(acima.sum())) / int(emp.sum())
    return y[acima].sum() + f * y[emp].sum(), k, y.sum()


def por_mes(df, col, frac):
    return np.array([topo(g[col].to_numpy(), g["alvo"].to_numpy(float), frac)
                     for _, g in df.groupby("mes_ref", sort=True)], dtype=float)


def metrica(m, chave):
    return m[:, 0].sum() / (m[:, 1].sum() if chave == "precisao" else m[:, 2].sum())


def main():
    s = pd.read_parquet(SCORES)
    s["mes_ref"] = pd.to_datetime(s["mes_ref"])
    d = pd.read_parquet(DATASET, columns=["celula_id", "mes_ref", "area_12m"])
    d["mes_ref"] = pd.to_datetime(d["mes_ref"])
    te = (s[s["particao"] == "teste"]
          .merge(d, on=["celula_id", "mes_ref"], how="left", validate="one_to_one")
          .rename(columns={"persistencia": "pers6", "area_12m": "pers12"}))
    assert te["pers12"].notna().all(), "faltou area_12m em alguma linha do teste"
    modelos = ["mlp", "lightgbm", "pers12", "pers6"]
    M = {(mod, f): por_mes(te, mod, f) for mod in modelos for f in NIVEIS}
    n = M[("mlp", 0.05)].shape[0]
    print(f"teste: {len(te):,} linhas | {n} meses")
    print("\nPonto (soma dos meses):")
    for (mod, f), m in M.items():
        print(f"  {mod:<9} top {100 * f:>4.1f}%: precisao {100 * metrica(m, 'precisao'):5.2f}% | "
              f"recall {100 * metrica(m, 'recall'):5.2f}%")

    rng = np.random.default_rng(0)
    linhas = []
    for L in BLOCOS:
        nb = int(np.ceil(n / L))
        idx = np.array([(rng.integers(0, n - L + 1, size=nb)[:, None] + np.arange(L)).ravel()[:n]
                        for _ in range(B)])  # (B, n): blocos moveis de L meses
        est = {}
        for (mod, f), m in M.items():
            h, k, p = m[idx, 0].sum(1), m[idx, 1].sum(1), m[idx, 2].sum(1)
            est[(mod, f, "precisao")], est[(mod, f, "recall")] = h / k, h / p
        for a, b in COMPARACOES:
            for f in NIVEIS:
                for chave in ("precisao", "recall"):
                    ponto = metrica(M[(a, f)], chave) - metrica(M[(b, f)], chave)
                    lo, hi = np.percentile(est[(a, f, chave)] - est[(b, f, chave)], [2.5, 97.5])
                    linhas.append(dict(bloco_meses=L, comparacao=f"{a} - {b}", top_pct=100 * f,
                                       metrica=chave, dif_pontos=100 * ponto,
                                       ic_inf=100 * lo, ic_sup=100 * hi, inclui_zero=bool(lo <= 0 <= hi)))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\nDiferenca A - B em pontos percentuais, IC 95% pareado:")
    print(tab.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
