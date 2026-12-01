"""Garimpo (MINERACAO) no PA: resultado final no TESTE com a configuracao congelada
(13 features, treino estatico, MLP ate 25 epocas, 5 sementes). Parada antecipada so na validacao.
Criterios fixados antes (ranking global; fatia 'todos' = teste inteiro):
 (1) recall no top 5% do MLP >= 70% e >= 15 pontos acima da persistencia;
 (2) lift no top 0,5% do MLP >= 40x;
 (3) em 2024 e em 2025, recall no top 5% do MLP >= o da persistencia (2026 so reportado);
 (4) resultados por ano sempre reportados; vale so para o PA.
O teste (2024-01 a 2026-03) so e lido aqui; nenhuma decisao depende dele.
"""
import numpy as np
import pandas as pd

import rede_mlp
from baseline_queimada import global_meses
from divisao import particionar
from fechar_etapa1 import ic, metricas
from fechar_queimada import MODELOS, pontuar

DATASET = "dados/dataset_garimpo_pa.parquet"
SAIDA = "dados/resultado_final_garimpo.csv"
SCORES = "dados/scores_garimpo_teste.parquet"
NIVEIS = [0.001, 0.005, 0.01, 0.05]


def main():
    rede_mlp.EPOCAS = 25
    df = pd.read_parquet(DATASET)
    df["particao"] = particionar(df["mes_ref"])
    tr, va, te = (df[df["particao"] == n] for n in ("treino", "val", "teste"))
    del df
    te = te.reset_index(drop=True)
    print(f"treino {len(tr):,} | val {len(va):,} | teste {len(te):,} linhas, {te['mes_ref'].nunique()} meses "
          f"({te['mes_ref'].min():%Y-%m} a {te['mes_ref'].max():%Y-%m}) | positivos no teste "
          f"{100 * te['alvo'].mean():.3f}% ({int(te['alvo'].sum())} linhas)", flush=True)

    p = pontuar(tr, va, te)
    pd.DataFrame({"celula_id": te["celula_id"], "mes_ref": te["mes_ref"], "alvo": te["alvo"],
                  "area_futura_km2": te["area_futura_km2"], **p}).to_parquet(SCORES, index=False)

    ano = te["mes_ref"].dt.year.to_numpy()
    fatias = {"todos": np.ones(len(te), bool), "2024": ano == 2024, "2025": ano == 2025, "2026": ano == 2026}
    linhas = []
    for nome_f, mask in fatias.items():
        d = te[mask]
        y, area = d["alvo"].to_numpy(float), d["area_futura_km2"].to_numpy(float)
        um, idx = np.unique(d["mes_ref"].to_numpy(), return_inverse=True)
        base = y.mean()
        for modelo in MODELOS:
            for frac in NIVEIS:
                m = global_meses(p[modelo][mask], y, area, idx, len(um), frac)
                r = metricas(m)
                if nome_f == "todos":
                    lo, hi = ic(m, "prec")
                    rlo, rhi = ic(m, "recall")
                else:
                    lo = hi = rlo = rhi = np.nan
                linhas.append(dict(fatia=nome_f, linhas_pos=int(y.sum()), positivos_pct=100 * base,
                                   modelo=modelo, nivel_pct=round(100 * frac, 2), prec=100 * r["prec"],
                                   prec_ic_inf=100 * lo, prec_ic_sup=100 * hi, lift=r["prec"] / base,
                                   recall=100 * r["recall"], rec_ic_inf=100 * rlo, rec_ic_sup=100 * rhi,
                                   recall_area=100 * r["recall_area"]))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Garimpo PA, TESTE (ranking global dentro de cada fatia; IC95 em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))

    def g(fatia, modelo, nivel, col):
        return float(tab[(tab.fatia == fatia) & (tab.modelo == modelo) & (tab.nivel_pct == nivel)][col].iloc[0])

    rec_m, rec_p = g("todos", "mlp", 5.0, "recall"), g("todos", "persistencia", 5.0, "recall")
    c1 = rec_m >= 70 and rec_m - rec_p >= 15
    lift05 = g("todos", "mlp", 0.5, "lift")
    c2 = lift05 >= 40
    print("\ncriterios fixados antes:")
    print(f"  (1) recall top 5% MLP {rec_m:.1f}% (>= 70) | persistencia {rec_p:.1f}% | diferenca {rec_m - rec_p:.1f} "
          f"(>= 15) -> {'ok' if c1 else 'falha'}")
    print(f"  (2) lift top 0,5% MLP {lift05:.1f}x (>= 40) -> {'ok' if c2 else 'falha'}")
    c3 = True
    for f in ("2024", "2025"):
        a, b = g(f, "mlp", 5.0, "recall"), g(f, "persistencia", 5.0, "recall")
        c3 &= a >= b
        print(f"  (3) {f}: recall top 5% MLP {a:.1f}% x persistencia {b:.1f}% -> {'ok' if a >= b else 'falha'}")
    print(f"  2026 (so reportado): MLP {g('2026', 'mlp', 5.0, 'recall'):.1f}% | "
          f"persistencia {g('2026', 'persistencia', 5.0, 'recall'):.1f}%")
    print(f"  -> garimpo PA: {'ATENDE os criterios' if (c1 and c2 and c3) else 'NAO ATENDE'}")


if __name__ == "__main__":
    main()
