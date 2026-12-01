"""Queimadas em RO: resultado final no TESTE com a configuracao congelada (13 features q_*,
treino estatico, 5 sementes). Parada antecipada so na validacao. Criterios fixados antes:
 (1) recall no top 5% global do MLP >= 35% e >= 10 pontos acima da persistencia;
 (2) ganho sobre o acaso (lift) no top 1% global do MLP >= 10x;
 (3) resultado sempre separado por ano (2024 x 2025-26), sem limiar numerico.
O teste (2024-01 a 2026-03) so e lido aqui; nenhuma decisao de modelo depende dele.
"""
import numpy as np
import pandas as pd
import torch
from lightgbm import LGBMClassifier, early_stopping
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import StandardScaler

from baseline_queimada import ALVO, DATASET, MAPA, global_meses
from comparar_features import matriz
from divisao import particionar
from features import FEATURES
from fechar_etapa1 import ic, metricas
from rede_mlp import SEMENTES, prever, treinar

MODELOS = ["persistencia", "logistica", "lightgbm", "mlp"]
NIVEIS = [0.005, 0.01, 0.02, 0.05]
SAIDA = "dados/resultado_final_queimada.csv"
SCORES = "dados/scores_queimada_teste.parquet"


def pontuar(tr, va, te):
    Xtr_r, Xva_r, Xte_r = (matriz(d, []) for d in (tr, va, te))
    esc = StandardScaler().fit(Xtr_r)  # escala so do treino
    Xtr, Xva, Xte = (esc.transform(x) for x in (Xtr_r, Xva_r, Xte_r))
    ytr, yva = tr["alvo"].to_numpy(), va["alvo"].to_numpy()
    p = {"persistencia": te["area_12m"].to_numpy(float)}
    p["logistica"] = LogisticRegression(max_iter=1000).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    gbm = LGBMClassifier(n_estimators=1000, learning_rate=0.05, num_leaves=31, min_child_samples=100,
                         subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                         metric="average_precision", random_state=0, n_jobs=-1, verbose=-1)
    gbm.fit(tr[FEATURES], ytr, eval_set=[(va[FEATURES], yva)],
            callbacks=[early_stopping(50, verbose=False)])
    p["lightgbm"] = gbm.predict_proba(te[FEATURES])[:, 1]
    t = lambda M: torch.tensor(M, dtype=torch.float32)
    Xtr_t, Xva_t, Xte_t = t(Xtr), t(Xva), t(Xte)
    ytr_t = torch.tensor(ytr, dtype=torch.float32)
    preds = []
    for s in SEMENTES:
        modelo, ap, ep = treinar(s, Xtr_t, ytr_t, Xva_t, yva)
        preds.append(np.asarray(prever(modelo, Xte_t), dtype=np.float64))
        print(f"  mlp semente {s}: melhor epoca {ep}, PR-AUC val {ap:.3f}", flush=True)
    p["mlp"] = np.mean(preds, axis=0)
    return p


def main():
    df = pd.read_parquet(DATASET)
    a = pd.read_parquet(ALVO, columns=["celula_id", "mes_ref", "area_futura_km2"])
    assert np.array_equal(df["celula_id"].to_numpy(), a["celula_id"].to_numpy()), "ordem das celulas"
    assert np.array_equal(df["mes_ref"].to_numpy(), a["mes_ref"].to_numpy()), "ordem dos meses"
    df["area_futura_km2"] = a["area_futura_km2"].to_numpy()
    df = df.rename(columns=MAPA)
    df["particao"] = particionar(df["mes_ref"])
    tr, va, te = (df[df["particao"] == n] for n in ("treino", "val", "teste"))
    te = te.reset_index(drop=True)
    print(f"treino {len(tr):,} | val {len(va):,} | teste {len(te):,} linhas, "
          f"{te['mes_ref'].nunique()} meses ({te['mes_ref'].min():%Y-%m} a {te['mes_ref'].max():%Y-%m}) "
          f"| positivos no teste {100 * te['alvo'].mean():.2f}%", flush=True)

    p = pontuar(tr, va, te)
    pd.DataFrame({"celula_id": te["celula_id"], "mes_ref": te["mes_ref"], "alvo": te["alvo"],
                  "area_futura_km2": te["area_futura_km2"], **p}).to_parquet(SCORES, index=False)

    ano = te["mes_ref"].dt.year.to_numpy()
    fatias = {"todos": np.ones(len(te), bool), "2024": ano == 2024, "2025-26": ano >= 2025}
    linhas = []
    for nome_f, mask in fatias.items():
        d = te[mask]
        y, area = d["alvo"].to_numpy(float), d["area_futura_km2"].to_numpy(float)
        um, idx = np.unique(d["mes_ref"].to_numpy(), return_inverse=True)
        base = y.mean()
        for modelo in MODELOS:
            pr = average_precision_score(y, p[modelo][mask])
            for frac in NIVEIS:
                m = global_meses(p[modelo][mask], y, area, idx, len(um), frac)
                r = metricas(m)
                lo, hi = ic(m, "prec") if nome_f == "todos" else (np.nan, np.nan)
                linhas.append(dict(fatia=nome_f, positivos_pct=100 * base, modelo=modelo, pr_auc=pr,
                                   nivel_pct=100 * frac, prec=100 * r["prec"], ic95_inf=100 * lo,
                                   ic95_sup=100 * hi, lift=r["prec"] / base, recall=100 * r["recall"],
                                   recall_area=100 * r["recall_area"]))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Queimadas RO, TESTE (ranking global dentro de cada fatia; IC95 em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))

    t5 = tab[(tab["fatia"] == "todos") & (tab["nivel_pct"] == 5)].set_index("modelo")
    t1 = tab[(tab["fatia"] == "todos") & (tab["nivel_pct"] == 1)].set_index("modelo")
    rec_m, rec_p, lift1 = t5.loc["mlp", "recall"], t5.loc["persistencia", "recall"], t1.loc["mlp", "lift"]
    c1 = rec_m >= 35 and rec_m - rec_p >= 10
    c2 = lift1 >= 10
    print("\ncriterios fixados antes (fatia 'todos', ranking global):")
    print(f"  (1) recall top 5% MLP {rec_m:.1f}% (>= 35) | persistencia {rec_p:.1f}% | diferenca {rec_m - rec_p:.1f} (>= 10) -> {'ok' if c1 else 'falha'}")
    print(f"  (2) lift top 1% MLP {lift1:.1f}x (>= 10) -> {'ok' if c2 else 'falha'}")
    print("  (3) por ano: veja as fatias 2024 e 2025-26 na tabela")


if __name__ == "__main__":
    main()
