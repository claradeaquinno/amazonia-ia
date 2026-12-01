"""Alvo do garimpo no Para: reaproveita montar_alvo.main() trocando so os caminhos."""
import pandas as pd

import montar_alvo as m
from divisao import particionar

UF = "pa"
m.ROTULOS = m.DADOS / f"rotulos_garimpo_{UF}.csv"
m.CELULAS = m.DADOS / f"celulas_{UF}_albers-nacional-5km-v1.csv"
m.SAIDA = m.DADOS / f"alvo_garimpo_{UF}.parquet"

if __name__ == "__main__":
    m.main()
    df = pd.read_parquet(m.SAIDA)
    df["particao"] = particionar(df["mes_ref"])
    r = df.groupby("particao", observed=True).agg(
        linhas=("alvo", "size"), positivos=("alvo", "sum"), taxa_pct=("alvo", "mean"))
    r["taxa_pct"] = (100 * r["taxa_pct"]).round(3)
    print("\npositivos por particao (portao de dados):")
    print(r.loc[[p for p in ("treino", "val", "teste", "descartado") if p in r.index]].to_string())
