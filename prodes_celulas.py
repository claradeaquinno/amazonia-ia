import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box
from grade import ALBERS_BR, EXTENSAO_M, TAM_M, X_ORIGEM, Y_ORIGEM

NX = EXTENSAO_M // TAM_M  # 1600

csv = pd.read_csv("dados/celulas_ro_albers-nacional-5km-v1.csv")
ids = csv["celula_id"].to_numpy()
linha, coluna = ids // NX, ids % NX
x0 = X_ORIGEM + coluna * TAM_M
y0 = Y_ORIGEM + linha * TAM_M
cel = gpd.GeoDataFrame(
    {"celula_id": ids},
    geometry=[box(x, y, x + TAM_M, y + TAM_M) for x, y in zip(x0, y0)],
    crs=ALBERS_BR,
)

# conferência 1: centro reconstruído x lon_c/lat_c do CSV (4674 ~ lon/lat)
cen = cel.geometry.centroid.to_crs(4674)
dlon = np.abs(cen.x.to_numpy() - csv["lon_c"].to_numpy()).max()
dlat = np.abs(cen.y.to_numpy() - csv["lat_c"].to_numpy()).max()
print(f"desvio máx. do centro: {dlon:.5f}° lon, {dlat:.5f}° lat")
assert dlon < 0.01 and dlat < 0.01, "ids não reproduzem o CSV: grade ou origem errada"

# conferência 2: área
area_cel = cel.area / 1e6
print(f"células: {len(cel)} | área min/max (km²): {area_cel.min():.3f} / {area_cel.max():.3f}")
assert abs(area_cel.mean() - 25.0) < 0.01

blocos = []
for nome in ["acumulado_2007", "anual", "hidrografia", "nao_floresta"]:
    g = gpd.read_parquet(f"dados/prodes_ro/{nome}.parquet")
    if "year" not in g:
        g["year"] = 0
    g = g[["year", "geometry"]]
    inter = gpd.overlay(cel, g, how="intersection", keep_geom_type=True)
    inter["area_km2"] = inter.area / 1e6
    r = inter.groupby(["celula_id", "year"], as_index=False)["area_km2"].sum()
    r["camada"] = nome
    blocos.append(r)
    print(f"{nome:15s} pedaços={len(inter):>7} área nas células={r['area_km2'].sum():9.1f} km²")

out = pd.concat(blocos, ignore_index=True)
out.to_parquet("dados/prodes_celulas_ro.parquet")

# sobreposição: a soma das camadas por célula não pode passar de 25 km²
tot = out.groupby("celula_id")["area_km2"].sum().reindex(cel["celula_id"], fill_value=0)
exc = (tot - 25.0).clip(lower=0)
print(f"\ncélulas com soma > 25,05 km²: {(exc > 0.05).sum()} | excesso total: {exc.sum():.1f} km²")
print(f"células com soma < 5 km² (possível borda sem dado): {(tot < 5).sum()}")
print(f"floresta remanescente estimada (25 - soma, mín 0): {(25 - tot).clip(lower=0).sum():.0f} km²")
