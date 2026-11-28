"""Etapa 1d: treino estatico x walk-forward (expansivo e janela de 36 meses), 13 features.

Blocos semestrais de mes_ref de 2021-01 a 2023-06 (antes do teste, que comeca em 2024-01).
O bloco que comeca em s treina so com mes_ref < s - 6 meses (alvo completo antes de s).
O teste nao e lido nem usado. Criterio de aceite fixado antes de rodar.
"""
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from baselines import DATASET
from comparar_features import MODELOS, N_SEM, ajustar, ic_bloco
from comparar_features import mensal
from divisao import HORIZONTE, INICIO_TESTE
from rede_mlp import SEMENTES

JANELA = 36
PURGA = pd.DateOffset(months=HORIZONTE)
BLOCOS = [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in [
    ("2021-01-01", "2021-06-01"), ("2021-07-01", "2021-12-01"), ("2022-01-01", "2022-06-01"),
    ("2022-07-01", "2022-12-01"), ("2023-01-01", "2023-06-01")]]
SAIDA = "dados/comparacao_walk_forward.csv"
CACHE = Path("dados/wf_cache")  # apague se mudar dados ou codigo


def com_cache(chave, fn):
    """Guarda cada ajuste em disco: se o processo cair, a reexecucao retoma de onde parou."""
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{chave}.pkl"
    if f.exists():
        print(f"  [cache] {chave}", flush=True)
        return pickle.loads(f.read_bytes())
    r = fn()
    f.write_bytes(pickle.dumps(r))
    return r


def main():
    df = pd.read_parquet(DATASET)
    df = df[df["mes_ref"] < INICIO_TESTE - PURGA].copy()  # descarta teste e purga
    mes = df["mes_ref"]
    assert mes.max() <= pd.Timestamp("2023-06-01"), "dados alem de 2023-06 no experimento"
    ini_dados = mes.min()
    res = {}  # (estrategia, bloco, modelo) -> (hits, k, pos) por mes

    def registrar(estrategia, prob, va):
        yva, meses = va["alvo"].to_numpy(), va["mes_ref"].to_numpy()
        um = pd.to_datetime(np.unique(meses))
        for modelo, p in prob.items():
            h, k, pos = mensal(p, yva, meses)
            for i, (a, b) in enumerate(BLOCOS):
                m = (um >= a) & (um <= b)
                if m.any():
                    res[(estrategia, i, modelo)] = (h[m], k[m], pos[m])

    # estatico: treino unico, previsao de todos os blocos
    s0 = BLOCOS[0][0]
    tr, va = df[mes < s0 - PURGA], df[mes >= s0]
    print(f"estatico: treino {len(tr):,} ({tr['mes_ref'].min():%Y-%m} a {tr['mes_ref'].max():%Y-%m}) "
          f"| val {len(va):,}", flush=True)
    prob = com_cache("estatico", lambda: ajustar(tr, va, [], SEMENTES[:N_SEM])[0])
    registrar("estatico", prob, va)

    # expansivo e deslizante: um ajuste por bloco
    for i, (a, b) in enumerate(BLOCOS):
        va = df[(mes >= a) & (mes <= b)]
        corte = a - PURGA
        tr_exp = df[mes < corte]
        assert tr_exp["mes_ref"].max() + PURGA < a, "vazamento: alvo do treino alcanca o bloco"
        tr_des = df[(mes < corte) & (mes >= max(ini_dados, corte - pd.DateOffset(months=JANELA)))]
        print(f"\nbloco {i + 1} ({a:%Y-%m} a {b:%Y-%m}): val {len(va):,} | expansivo {len(tr_exp):,} "
              f"| deslizante {len(tr_des):,} | positivos na val {100 * va['alvo'].mean():.2f}%", flush=True)
        prob = com_cache(f"expansivo_b{i}", lambda: ajustar(tr_exp, va, [], SEMENTES[:N_SEM])[0])
        registrar("expansivo", prob, va)
        if len(tr_des) == len(tr_exp):  # mesmo treino: reaproveita
            for modelo in MODELOS:
                res[("deslizante", i, modelo)] = res[("expansivo", i, modelo)]
        else:
            prob = com_cache(f"deslizante_b{i}", lambda: ajustar(tr_des, va, [], SEMENTES[:N_SEM])[0])
            registrar("deslizante", prob, va)

    linhas = []
    for est in ("expansivo", "deslizante"):
        for modelo in MODELOS:
            negativos = 0
            for i in list(range(len(BLOCOS))) + ["todos"]:
                if i == "todos":
                    pick = lambda e: [np.concatenate([res[(e, j, modelo)][x] for j in range(len(BLOCOS))])
                                      for x in range(3)]
                    (hb, kb, _), (he, ke, _) = pick("estatico"), pick(est)
                else:
                    hb, kb, _ = res[("estatico", i, modelo)]
                    he, ke, _ = res[(est, i, modelo)]
                pb, pe = hb.sum() / kb.sum(), he.sum() / ke.sum()
                lo, hi = ic_bloco(he - hb, kb)
                if i != "todos" and pe < pb:
                    negativos += 1
                linhas.append(dict(estrategia=est, modelo=modelo,
                                   bloco=(i + 1 if i != "todos" else "todos"),
                                   prec_estatico=pb * 100, prec_estrategia=pe * 100,
                                   delta=(pe - pb) * 100, ic95_inf=lo * 100, ic95_sup=hi * 100))
    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA, index=False)
    print("\n== Estatico x walk-forward (top 5% por mes; IC95 por bootstrap em blocos de 3 meses) ==")
    print(tab.round(2).to_string(index=False))

    print("\ncriterio (delta agregado >= +0,7 e no maximo 1 bloco negativo; LightGBM e MLP):")
    for est in ("expansivo", "deslizante"):
        ok = True
        for modelo in ("lightgbm", "mlp"):
            t = tab[(tab.estrategia == est) & (tab.modelo == modelo)]
            agg = t[t.bloco == "todos"]["delta"].iloc[0]
            neg = int((t[t.bloco != "todos"]["delta"] < 0).sum())
            ok &= (agg >= 0.7) and (neg <= 1)
            print(f"  {est:<10} {modelo:<9} agregado {agg:+.2f} | blocos negativos {neg}")
        print(f"  -> {est}: {'ATENDE' if ok else 'NAO ATENDE'}")


if __name__ == "__main__":
    main()
