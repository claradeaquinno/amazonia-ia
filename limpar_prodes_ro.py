from pathlib import Path
import geopandas as gpd
import pyogrio

BBOX = (-67.0, -13.9, -59.6, -7.8)  # RO + folga para células de borda (EPSG:4674)
from grade import ALBERS_BR as CRS_ALBERS
SAIDA = Path("dados/prodes_ro")
SAIDA.mkdir(parents=True, exist_ok=True)

CAMADAS = {
    "acumulado_2007": ("accumulated_deforestation_2007_amazonia_legal_v20261119", ["year"]),
    "anual":          ("yearly_deforestation_amazonia_legal_v20261119",           ["year"]),
    "hidrografia":    ("hydrography_amazonia_legal_v20261119",                    []),
    "nao_floresta":   ("no_forest_amazonia_legal_v20261119",                      ["class_name", "year"]),
}

for nome, (pasta, cols) in CAMADAS.items():
    shp = Path("dados/prodes") / pasta / f"{pasta}.shp"
    # filtra por bbox na leitura: nunca carrega a Amazônia Legal inteira
    gdf = pyogrio.read_dataframe(shp, bbox=BBOX, columns=cols + ["state", "area_km"])
    n0 = len(gdf)

    gdf["state"] = gdf["state"].str.upper().replace({"PARÁ": "PA"})
    gdf = gdf.rename(columns={"area_km": "area_km_orig"})
    gdf["geometry"] = gdf.geometry.make_valid()
    gdf = gdf.explode(index_parts=False)
    gdf = gdf[gdf.geom_type == "Polygon"].copy()   # descarta linhas/pontos de make_valid
    gdf = gdf.to_crs(CRS_ALBERS)
    gdf["area_km2"] = gdf.area / 1e6               # área recalculada, não confie no atributo
    if "year" in gdf:
        gdf["year"] = gdf["year"].astype("int16")

    gdf.to_parquet(SAIDA / f"{nome}.parquet")

    ro = gdf[gdf["state"] == "RO"]
    print(f"{nome:15s} lidas={n0:>7} finais={len(gdf):>7} | "
          f"RO: orig={ro['area_km_orig'].sum():9.1f} km² recalc={ro['area_km2'].sum():9.1f} km²")
