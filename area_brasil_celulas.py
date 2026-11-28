import geobr
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box
from grade import ALBERS_BR, EXTENSAO_M, TAM_M, X_ORIGEM, Y_ORIGEM

NX = EXTENSAO_M // TAM_M
ids = pd.read_csv("dados/celulas_ro_albers-nacional-5km-v1.csv")["celula_id"].to_numpy()
x0 = X_ORIGEM + (ids % NX) * TAM_M
y0 = Y_ORIGEM + (ids // NX) * TAM_M
cel = gpd.GeoDataFrame(
    {"celula_id": ids},
    geometry=[box(x, y, x + TAM_M, y + TAM_M) for x, y in zip(x0, y0)],
    crs=ALBERS_BR,
)

# contorno do Brasil (IBGE), mesmo ano usado no filtrar_estado
br = geobr.read_country(year=2020).to_crs(ALBERS_BR)
br = gpd.GeoDataFrame(geometry=[br.geometry.union_all()], crs=ALBERS_BR)
br["geometry"] = br.geometry.make_valid()

inter = gpd.overlay(cel, br, how="intersection", keep_geom_type=True)
inter["area_brasil_km2"] = inter.area / 1e6
a = inter.groupby("celula_id", as_index=False)["area_brasil_km2"].sum()
a = cel[["celula_id"]].merge(a, on="celula_id", how="left").fillna({"area_brasil_km2": 0.0})
a.to_parquet("dados/area_brasil_celulas_ro.parquet")

print(f"células: {len(a)} | com área fora do Brasil (< 24,99 km²): {(a.area_brasil_km2 < 24.99).sum()}")
print(f"área total fora do Brasil: {(25 * len(a) - a.area_brasil_km2.sum()):.1f} km²")
print(f"células com menos de 12,5 km² no Brasil: {(a.area_brasil_km2 < 12.5).sum()}")
print(a.area_brasil_km2.describe().round(2).to_string())
