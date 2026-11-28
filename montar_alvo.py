"""Monta o dataset do alvo: uma linha por (celula, mes de referencia).

alvo = 1 se a area alertada (DETER) nos HORIZONTE meses seguintes >= LIMIAR.
Celula-mes ausente em rotulos_ro.csv significa 0 km2 (o arquivo e esparso).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

DADOS = Path("dados")
ROTULOS = DADOS / "rotulos_ro.csv"
CELULAS = DADOS / "celulas_ro_albers-nacional-5km-v1.csv"
SAIDA = DADOS / "alvo_ro.parquet"

PRIMEIRO_REF = pd.Period("2017-07", "M")  # 12 meses de historico desde 2016-08
ULTIMO_REF = pd.Period("2026-03", "M")    # +6 meses = 2026-09, ultimo mes completo
HORIZONTE = 6
LIMIAR = 0.10
LIMIARES = [0.01, 0.05, 0.10, 0.25, 0.50, 1.00]
EPS = 1e-9  # ruido de ponto flutuante da soma acumulada


def main():
    cel = pd.read_csv(CELULAS)
    if "celula_id" not in cel.columns:
        raise SystemExit(f"{CELULAS.name} sem coluna celula_id: {list(cel.columns)}")
    ids = np.sort(cel["celula_id"].unique())

    rot = pd.read_csv(ROTULOS)
    rot["mes"] = pd.to_datetime(rot["mes"]).dt.to_period("M")
    fora = np.setdiff1d(rot["celula_id"].unique(), ids)
    if fora.size:
        raise SystemExit(f"{fora.size} celula_id do rotulos fora da grade (ids de outra versao?)")

    primeiro = rot["mes"].min()
    n_mes = (ULTIMO_REF + HORIZONTE - primeiro).n + 1
    pos_cel = np.searchsorted(ids, rot["celula_id"].to_numpy())
    pos_mes = ((rot["mes"].dt.year - primeiro.year) * 12
               + (rot["mes"].dt.month - primeiro.month)).to_numpy()
    ok = pos_mes < n_mes  # descarta meses apos a janela (ex.: outubro/2026, incompleto)

    A = np.zeros((len(ids), n_mes))  # celulas x meses, km2
    np.add.at(A, (pos_cel[ok], pos_mes[ok]), rot["area_km2"].to_numpy()[ok])
    C = np.cumsum(A, axis=1)

    refs = pd.period_range(PRIMEIRO_REF, ULTIMO_REF, freq="M")
    j = np.array([(r - primeiro).n for r in refs])
    # area dos meses j+1 .. j+HORIZONTE
    futura = np.clip(C[:, j + HORIZONTE] - C[:, j], 0, None)  # (celulas, refs)

    df = pd.DataFrame({
        "celula_id": np.repeat(ids, len(refs)).astype("int32"),
        "mes_ref": np.tile(refs.to_timestamp().values, len(ids)),
        "area_futura_km2": futura.ravel().astype("float32"),
        "alvo": (futura.ravel() >= LIMIAR - EPS).astype("int8"),
    })

    print(f"linhas: {len(df):,} ({len(ids):,} celulas x {len(refs)} meses)")
    print("limiar_km2  positivos  taxa_%")
    for lim in LIMIARES:
        pos = int((futura >= lim - EPS).sum())
        print(f"{lim:>10.2f} {pos:>10} {100 * pos / futura.size:>7.2f}")
    print("taxa por ano (limiar principal):")
    print((df.groupby(df["mes_ref"].dt.year)["alvo"].mean() * 100).round(2).to_string())

    df.to_parquet(SAIDA, index=False)
    SAIDA.with_suffix(".meta.json").write_text(json.dumps({
        "grade_versao": "albers-nacional-5km-v1",
        "horizonte_meses": HORIZONTE,
        "limiar_km2": LIMIAR,
        "primeiro_ref": str(PRIMEIRO_REF),
        "ultimo_ref": str(ULTIMO_REF),
        "linhas": len(df),
    }, indent=2))


if __name__ == "__main__":
    main()