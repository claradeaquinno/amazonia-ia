"""Garimpo (MINERACAO no DETER): viabilidade no Para. Contagens por ano, celulas de 5 km com alerta
e quanto dos alertas de 2024+ caem em celulas que ja tinham alerta ate 2021 (teto da persistencia)."""
import geopandas as gpd
import pandas as pd

from grade import ALBERS_BR, EXTENSAO_M, TAM_M, X_ORIGEM, Y_ORIGEM

SHP = "dados/deter/deter-amz-deter-public.shp"
NX = EXTENSAO_M // TAM_M

g = gpd.read_file(SHP, where="CLASSNAME = 'MINERACAO'", engine="pyogrio")
g["ano"] = pd.to_datetime(g["VIEW_DATE"]).dt.year
print("alertas de MINERACAO por UF:", g["UF"].value_counts().to_dict())
print("\nalertas por UF e ano:")
print(g.groupby(["UF", "ano"]).size().unstack(fill_value=0).to_string())

pa = g[g["UF"] == "PA"].copy()
c = pa.to_crs(ALBERS_BR).geometry.centroid
pa["celula"] = ((c.y - Y_ORIGEM) // TAM_M).astype(int) * NX + ((c.x - X_ORIGEM) // TAM_M).astype(int)
print(f"\nPA: {len(pa)} alertas | {pa['celula'].nunique()} celulas com alerta | "
      f"area total {pa['AREAMUNKM'].sum():.0f} km2 | alertas >= 0,10 km2: {(pa['AREAMUNKM'] >= 0.10).mean():.0%}")
print(pa.groupby("ano").agg(alertas=("celula", "size"), celulas=("celula", "nunique"),
                            area_km2=("AREAMUNKM", "sum")).round(1).to_string())
antes = set(pa.loc[pa["ano"] <= 2021, "celula"])
depois = pa[pa["ano"] >= 2024]
print(f"\nalertas de 2024+ em celulas que ja tinham alerta ate 2021: {depois['celula'].isin(antes).mean():.1%} "
      f"| celulas distintas em 2024+: {depois['celula'].nunique()}")
