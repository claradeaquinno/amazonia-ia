"""Features de queimada por (celula, mes de referencia), RO.

Historico de cicatrizes de queimada (propria e vizinhanca), sazonalidade e, como candidato,
historico de desmatamento. Cada feature do mes j usa so meses <= j. Mesmas linhas e ordem de
alvo_queimada_ro.parquet. Grava dados/dataset_queimada_ro.parquet; nao altera dataset_ro.parquet.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from divisao import particionar
from features import (ANEL1, ANEL2, CLASSES_CSV, JANELA, f32, montar_matrizes,
                      soma_vizinhos, verificar_grade)
from montar_alvo import PRIMEIRO_REF, ULTIMO_REF

ALVO = Path("dados/alvo_queimada_ro.parquet")
SAIDA = Path("dados/dataset_queimada_ro.parquet")
FEATURES_Q = [
    "q_area_1m", "q_area_3m", "q_area_6m", "q_area_12m",
    "q_meses_com_alerta_12m", "q_meses_desde_ultimo", "mes_sen", "mes_cos",
    "q_viz1_area_6m", "q_viz1_area_12m", "q_viz1_celulas_ativas_12m", "q_viz2_area_12m",
    "n_vizinhos",
]
EXTRAS_DESMAT = ["d_area_12m", "d_viz1_area_12m"]  # candidato: historico de desmatamento


def main():
    ids, primeiro, A, rot, cel, M = montar_matrizes()
    verificar_grade(cel)
    Q = M["queimada"]
    refs = pd.period_range(PRIMEIRO_REF, ULTIMO_REF, freq="M")
    j = np.array([(r - primeiro).n for r in refs])
    assert j.min() >= JANELA - 1, "historico insuficiente para a janela de 12 meses"
    n_cel, n_ref = len(ids), len(refs)

    B = Q > 0
    Cz_area = np.concatenate([np.zeros((n_cel, 1)), np.cumsum(Q, axis=1)], axis=1)
    Cz_cnt = np.concatenate(
        [np.zeros((n_cel, 1), dtype=np.int16), np.cumsum(B, axis=1, dtype=np.int16)], axis=1)

    def janela(Cz, w):  # soma dos meses j-w+1 .. j
        return np.clip(Cz[:, j + 1] - Cz[:, j + 1 - w], 0, None)

    desde = np.full((n_cel, n_ref), JANELA, dtype=np.int8)
    for k in range(JANELA - 1, -1, -1):
        desde[B[:, j - k]] = k

    W3, W6, W12 = (janela(Cz_area, w) for w in (3, 6, 12))
    ativa12 = (W12 > 0).astype(np.int8)
    nviz = soma_vizinhos(ids, np.ones((n_cel, 1), dtype=np.int8), ANEL1)
    V6 = soma_vizinhos(ids, W6, ANEL1)
    dif = abs(V6.sum() - (W6 * nviz).sum())
    assert dif < 1e-6, f"vizinhanca assimetrica: {dif}"

    # historico de desmatamento (candidato), mesma janela de 12 meses
    Cz_d = np.concatenate([np.zeros((n_cel, 1)), np.cumsum(A, axis=1)], axis=1)
    W12d = janela(Cz_d, 12)

    mes = refs.month.to_numpy()
    cols = {
        "q_area_1m": f32(Q[:, j]),
        "q_area_3m": f32(W3),
        "q_area_6m": f32(W6),
        "q_area_12m": f32(W12),
        "q_meses_com_alerta_12m": janela(Cz_cnt, 12).astype("int8").ravel(),
        "q_meses_desde_ultimo": desde.ravel(),
        "mes_sen": np.tile(np.sin(2 * np.pi * mes / 12), n_cel).astype("float32"),
        "mes_cos": np.tile(np.cos(2 * np.pi * mes / 12), n_cel).astype("float32"),
        "q_viz1_area_6m": f32(V6),
        "q_viz1_area_12m": f32(soma_vizinhos(ids, W12, ANEL1)),
        "q_viz1_celulas_ativas_12m": soma_vizinhos(ids, ativa12, ANEL1).ravel(),
        "q_viz2_area_12m": f32(soma_vizinhos(ids, W12, ANEL2)),
        "n_vizinhos": np.repeat(nviz, n_ref, axis=1).ravel(),
        "d_area_12m": f32(W12d),
        "d_viz1_area_12m": f32(soma_vizinhos(ids, W12d, ANEL1)),
    }

    alvo = pd.read_parquet(ALVO, columns=["celula_id", "mes_ref", "alvo"])
    assert np.array_equal(alvo["celula_id"].to_numpy(), np.repeat(ids, n_ref)), "ordem das celulas"
    assert np.array_equal(alvo["mes_ref"].to_numpy(),
                          np.tile(refs.to_timestamp().values, n_cel)), "ordem dos meses"
    df = pd.concat([alvo, pd.DataFrame(cols)[FEATURES_Q + EXTRAS_DESMAT]], axis=1)
    df.to_parquet(SAIDA, index=False)

    print(f"linhas: {len(df):,} | features de queimada: {len(FEATURES_Q)} | extras: {len(EXTRAS_DESMAT)}")
    cls = pd.read_csv(CLASSES_CSV)
    cls["mes"] = pd.to_datetime(cls["mes"]).dt.to_period("M")
    tot = cls.loc[(cls["grupo"] == "queimada") & (cls["mes"] >= PRIMEIRO_REF)
                  & (cls["mes"] <= ULTIMO_REF), "area_km2"].sum()
    print(f"q_area_1m somada: {df['q_area_1m'].to_numpy().sum(dtype=np.float64):.1f} km2 "
          f"| classes_ro (queimada, mesmo periodo): {tot:.1f} km2")

    # descritivo SO no treino: nada de val/teste
    tr = df[particionar(df["mes_ref"]) == "treino"].copy()
    tr["mes"] = tr["mes_ref"].dt.month
    print("\ntreino: taxa de positivos (%) por mes de referencia:")
    print((tr.groupby("mes")["alvo"].mean() * 100).round(2).to_string())
    print("\ntreino: taxa de positivos (%) por q_meses_desde_ultimo (12 = sem queimada em 12m):")
    print((tr.groupby("q_meses_desde_ultimo")["alvo"].agg(["mean", "size"])
           .assign(mean=lambda d: (d["mean"] * 100).round(2))).to_string())


if __name__ == "__main__":
    main()
