"""Particao temporal treino/validacao/teste com purga.

Exemplo com mes de referencia m tem alvo nos meses m+1..m+HORIZONTE.
De cada bloco descartamos os exemplos cuja janela de alvo alcanca o
primeiro mes do bloco seguinte, para nao vazar o futuro.
"""
import numpy as np
import pandas as pd

HORIZONTE = 6
INICIO_VAL = pd.Timestamp("2022-07-01")
INICIO_TESTE = pd.Timestamp("2024-01-01")
ALVO_PARQUET = "dados/alvo_ro.parquet"


def particionar(mes_ref: pd.Series) -> pd.Series:
    """Rotula cada mes_ref: 'treino', 'val', 'teste' ou 'descartado'."""
    purga = pd.DateOffset(months=HORIZONTE)
    condicoes = [
        mes_ref < INICIO_VAL - purga,
        (mes_ref >= INICIO_VAL) & (mes_ref < INICIO_TESTE - purga),
        mes_ref >= INICIO_TESTE,
    ]
    rotulo = np.select(condicoes, ["treino", "val", "teste"], default="descartado")
    return pd.Series(rotulo, index=mes_ref.index).astype("category")


def main():
    df = pd.read_parquet(ALVO_PARQUET)
    df["particao"] = particionar(df["mes_ref"])

    resumo = df.groupby("particao", observed=True).agg(
        linhas=("alvo", "size"),
        positivos=("alvo", "sum"),
        taxa_pct=("alvo", "mean"),
        inicio=("mes_ref", "min"),
        fim=("mes_ref", "max"),
    )
    resumo["taxa_pct"] = (resumo["taxa_pct"] * 100).round(2)
    print(resumo.loc[["treino", "val", "teste", "descartado"]].to_string())

    lim = df.groupby("particao", observed=True)["mes_ref"].agg(["min", "max"])
    purga = pd.DateOffset(months=HORIZONTE)
    for a, b in [("treino", "val"), ("val", "teste")]:
        assert lim.loc[a, "max"] + purga < lim.loc[b, "min"], f"vazamento entre {a} e {b}"
    print("ok: nenhuma janela de alvo do treino/val alcanca o bloco seguinte")


if __name__ == "__main__":
    main()