"""Etapa 1c (checagem 3): o ganho do PRODES sobrevive a celulas NUNCA vistas no treino?
Blocos espaciais de 10x10 celulas (50 km) sorteados em 3 grupos; treino nos outros 2 grupos
(periodo treino), validacao no grupo retido (periodo val). O teste nao e lido nem usado.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from baselines import DATASET
from comparar_features import MODELOS, N_SEM, ajustar, ic_bloco, mensal, resumir
from comparar_prodes import PRODES, PRODES_PATH
from divisao import particionar
from rede_mlp import SEMENTES

NX = 1600
N_GRUPOS = 3
SAIDA = "dados/comparacao_prodes_blocos.csv"


def main():
    df = pd.read_parquet(DATASET)
    pr = pd.read_parquet(PRODES_PATH)
    pr["mes_ref"] = pr["mes_ref"].astype(df["mes_ref"].dtype)
    pr["prodes_rem_u"] = pr["prodes_floresta_rem"] * (1 - pr["prodes_floresta_rem"])
    n0 = len(df)
    df = df.merge(pr[["celula_id", "mes_ref"] + PRODES], on=["celula_id", "mes_ref"],
                  how="left", validate="one_to_one")
    assert len(df) == n0 and df[PRODES].notna().all().all(), "merge PRODES falhou"
    df["particao"] = particionar(df["mes_ref"])
    df = df[df["particao"].isin(["treino", "val"])].copy()  # descarta o teste

    bloco = (df["celula_id"] // NX // 10) * NX + (df["celula_id"] % NX) // 10
    ub = np.sort(bloco.unique())
    rng = np.random.default_rng(0)
    grupo_de = pd.Series(rng.permutation(len(ub)) % N_GRUPOS, index=ub)
    df["grupo"] = bloco.map(grupo_de).to_numpy()
    print("blocos:", len(ub), "| celulas por grupo:",
          df.groupby("grupo")["celula_id"].nunique().to_dict(), flush=True)

    res = {}
    for g in range(N_GRUPOS):
        tr = df[(df["particao"] == "treino") & (df["grupo"] != g)]
        va = df[(df["particao"] == "val") & (df["grupo"] == g)]
        assert set(tr["celula_id"]).isdisjoint(set(va["celula_id"])), "celula repetida entre treino e val"
        yva, meses = va["alvo"].to_numpy(), va["mes_ref"].to_numpy()
        print(f"\ngrupo {g}: treino {len(tr):,} | val {len(va):,} | positivos na val: "
              f"{100 * yva.mean():.2f}%", flush=True)
        for conjunto, extras in (("base", []), ("prodes", PRODES)):
            prob, por_semente = ajustar(tr, va, extras, SEMENTES[:N_SEM])
            for modelo, p in prob.items():
                h, k, pos = mensal(p, yva, meses)
                res[(g, conjunto, modelo)] = dict(
                    hits=h, k=k, pos=pos, prauc=average_precision_score(yva, p))
            sem = [100 * resumir(*mensal(ps, yva, meses))[0] for ps in por_semente]
            print(f"  {conjunto:<7} MLP por semente: " + " ".join(f"{x:.1f}" for x in sem), flush=True)

    linhas = []
    for modelo in MODELOS:
        agg = {}
        for conjunto in ("base", "prodes"):
            rs = [res[(g, conjunto, modelo)] for g in range(N_GRUPOS)]
            assert len({len(r["hits"]) for r in rs}) == 1, "meses diferentes entre grupos"
            agg[conjunto] = {c: sum(r[c] for r in rs) for c in ("hits", "k", "pos")}
        for g in list(range(N_GRUPOS)) + ["todos"]:
            b = agg["base"] if g == "todos" else res[(g, "base", modelo)]
            c = agg["prodes"] if g == "todos" else res[(g, "prodes", modelo)]
            pb, _ = resumir(b["hits"], b["k"], b["pos"])
            pc, _ = resumir(c["hits"], c["k"], c["pos"])
            lo, hi = ic_bloco(c["hits"] - b["hits"], b["k"])
            linhas.append(dict(grupo=g, modelo=modelo, prec_base=pb * 100, prec_prodes=pc * 100,
                               delta_prec=(pc - pb) * 100, ic95_inf=lo * 100, ic95_sup=hi * 100))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Baseline x +PRODES em celulas nao vistas (val; top 5% por mes; IC95 em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
