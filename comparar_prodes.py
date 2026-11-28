"""Etapa 1c (candidato 2): baseline (13 features) x 13 + PRODES, nas mesmas 2 dobras.

Usa SO treino e validacao; o teste nao e lido. Conjunto PRODES e criterio de aceite
fixados antes de rodar. Rode antes: python features_prodes.py
"""
import pandas as pd
from sklearn.metrics import average_precision_score

from baselines import DATASET
from comparar_features import MODELOS, N_SEM, ajustar, ic_bloco, mensal, resumir
from divisao import particionar
from rede_mlp import SEMENTES

PRODES_PATH = "dados/prodes_features_ro.parquet"
SAIDA = "dados/comparacao_features_prodes.csv"
PRODES = ["prodes_floresta_rem", "prodes_desm_3a", "prodes_nao_floresta", "prodes_rem_u"]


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

    mes = df["mes_ref"]
    tr_a = mes <= pd.Timestamp("2020-06-01")
    va_a = (mes >= pd.Timestamp("2021-01-01")) & (mes <= pd.Timestamp("2021-12-01"))
    assert (df.loc[tr_a | va_a, "particao"] == "treino").all(), "dobra A saiu da particao treino"
    dobras = {
        "A": (df[tr_a], df[va_a]),
        "B": (df[df["particao"] == "treino"], df[df["particao"] == "val"]),
    }
    del df

    res = {}
    for dobra, (tr, va) in dobras.items():
        yva, meses = va["alvo"].to_numpy(), va["mes_ref"].to_numpy()
        print(f"\ndobra {dobra}: treino {len(tr):,} linhas | val {len(va):,} linhas | "
              f"positivos na val: {100 * yva.mean():.2f}%", flush=True)
        for conjunto, extras in (("base", []), ("prodes", PRODES)):
            prob, por_semente = ajustar(tr, va, extras, SEMENTES[:N_SEM])
            for modelo, p in prob.items():
                h, k, pos = mensal(p, yva, meses)
                res[(dobra, conjunto, modelo)] = dict(
                    hits=h, k=k, pos=pos, prauc=average_precision_score(yva, p))
            sem = [100 * resumir(*mensal(ps, yva, meses))[0] for ps in por_semente]
            print(f"  {conjunto:<7} MLP por semente (precisao top 5%): "
                  + " ".join(f"{x:.1f}" for x in sem), flush=True)

    linhas = []
    for dobra in dobras:
        for modelo in MODELOS:
            b, c = res[(dobra, "base", modelo)], res[(dobra, "prodes", modelo)]
            pb, rb = resumir(b["hits"], b["k"], b["pos"])
            pc, rc = resumir(c["hits"], c["k"], c["pos"])
            lo, hi = ic_bloco(c["hits"] - b["hits"], b["k"])
            linhas.append(dict(
                dobra=dobra, modelo=modelo,
                prec_base=pb * 100, prec_prodes=pc * 100, delta_prec=(pc - pb) * 100,
                ic95_inf=lo * 100, ic95_sup=hi * 100,
                recall_base=rb * 100, recall_prodes=rc * 100,
                prauc_base=b["prauc"], prauc_prodes=c["prauc"],
                delta_prauc=c["prauc"] - b["prauc"]))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Baseline x +PRODES (validacao; top 5% por mes; IC95 por bootstrap em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
