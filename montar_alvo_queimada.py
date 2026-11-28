"""Alvo de queimada: area de cicatriz de queimada (DETER) nos HORIZONTE meses
seguintes, por (celula, mes de referencia). Mesmas linhas e ordem do alvo de
desmatamento. Le dados/classes_ro.csv (grupo 'queimada'); so grava o parquet.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from features import CLASSES_CSV, para_matriz
from montar_alvo import CELULAS, EPS, HORIZONTE, LIMIAR, LIMIARES, PRIMEIRO_REF, ULTIMO_REF

GRUPO = "queimada"
JANELA = 12
ALVO_DESMAT = Path("dados/alvo_ro.parquet")
SAIDA = Path("dados/alvo_queimada_ro.parquet")


def main():
    ids = np.sort(pd.read_csv(CELULAS)["celula_id"].unique())
    cls = pd.read_csv(CLASSES_CSV)
    cls["mes"] = pd.to_datetime(cls["mes"])
    assert np.isin(cls["celula_id"], ids).all(), "celula_id das classes fora da grade"

    primeiro = PRIMEIRO_REF - (JANELA - 1)  # 2016-08, mesmo inicio da matriz do features.py
    n_mes = (ULTIMO_REF + HORIZONTE - primeiro).n + 1
    A = para_matriz(cls[cls["grupo"] == GRUPO], ids, primeiro, n_mes)
    C = np.cumsum(A, axis=1)

    refs = pd.period_range(PRIMEIRO_REF, ULTIMO_REF, freq="M")
    j = np.array([(r - primeiro).n for r in refs])
    futura = np.clip(C[:, j + HORIZONTE] - C[:, j], 0, None)   # meses j+1 .. j+6
    passada = np.clip(C[:, j] - C[:, j - HORIZONTE], 0, None)  # meses j-5 .. j
    n_ref = len(refs)

    print(f"referencias: {PRIMEIRO_REF} a {ULTIMO_REF} | {len(ids):,} celulas x {n_ref} meses")
    print("limiar_km2  positivos  taxa_%  persist_precisao_%  persist_recall_%")
    for lim in LIMIARES:
        y, p = futura >= lim - EPS, passada >= lim - EPS
        tp = int((p & y).sum())
        print(f"{lim:>10.2f} {int(y.sum()):>10} {100 * y.mean():>7.2f} "
              f"{100 * tp / max(int(p.sum()), 1):>19.1f} {100 * tp / max(int(y.sum()), 1):>17.1f}")

    df = pd.DataFrame({
        "celula_id": np.repeat(ids, n_ref).astype("int32"),
        "mes_ref": np.tile(refs.to_timestamp().values, len(ids)),
        "area_futura_km2": futura.ravel().astype("float32"),
        "alvo": (futura >= LIMIAR - EPS).ravel().astype("int8"),
    })
    ref = pd.read_parquet(ALVO_DESMAT, columns=["celula_id", "mes_ref"])
    assert np.array_equal(ref["celula_id"].to_numpy(), df["celula_id"].to_numpy()), "ordem das celulas"
    assert np.array_equal(ref["mes_ref"].to_numpy(), df["mes_ref"].to_numpy()), "ordem dos meses"

    print(f"\ntaxa de positivos por ano (limiar {LIMIAR} km2):")
    print((df.groupby(df["mes_ref"].dt.year)["alvo"].mean() * 100).round(2).to_string())
    print("taxa por mes de referencia (%):")
    print((df.groupby(df["mes_ref"].dt.month)["alvo"].mean() * 100).round(2).to_string())
    df.to_parquet(SAIDA, index=False)


if __name__ == "__main__":
    main()