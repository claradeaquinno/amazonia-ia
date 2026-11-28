import numpy as np
import pandas as pd
from pyproj import Transformer

TAM_M = 5_000
MAX_CELULAS = 2_000_000
# oeste, sul, leste, norte (retângulo aproximado de Rondônia)
RONDONIA = (-66.8, -13.7, -59.8, -7.9)

ALBERS_BR = (
    "+proj=aea +lat_0=-12 +lon_0=-54 +lat_1=-2 +lat_2=-22 "
    "+x_0=0 +y_0=0 +ellps=GRS80 +units=m +no_defs"
)

_IDA = Transformer.from_crs(4326, ALBERS_BR, always_xy=True)
_VOLTA = Transformer.from_crs(ALBERS_BR, 4326, always_xy=True)

X_ORIGEM = -4_000_000.0   # origem fixa da grade nacional (Albers, em metros)
Y_ORIGEM = -4_000_000.0
VERSAO_GRADE = "albers-nacional-5km-v1"
EXTENSAO_M = 8_000_000    # lado do quadrado nacional que cobre o Brasil


def gerar_grade(bbox=RONDONIA, tam_m=TAM_M) -> pd.DataFrame:
    oeste, sul, leste, norte = bbox
    if not (oeste < leste and sul < norte):
        raise ValueError("bbox inválido")

    cantos = [_IDA.transform(x, y) for x in (oeste, leste) for y in (sul, norte)]
    x0, x1 = min(c[0] for c in cantos), max(c[0] for c in cantos)
    y0, y1 = min(c[1] for c in cantos), max(c[1] for c in cantos)
    if (x0 < X_ORIGEM or y0 < Y_ORIGEM
            or x1 > X_ORIGEM + EXTENSAO_M or y1 > Y_ORIGEM + EXTENSAO_M):
        raise ValueError("bbox fora da grade nacional")

    nx_nac = int(EXTENSAO_M // tam_m)
    ix0 = int(np.floor((x0 - X_ORIGEM) / tam_m))
    iy0 = int(np.floor((y0 - Y_ORIGEM) / tam_m))
    ix1 = int(np.ceil((x1 - X_ORIGEM) / tam_m))
    iy1 = int(np.ceil((y1 - Y_ORIGEM) / tam_m))
    n_cel = (ix1 - ix0) * (iy1 - iy0)
    if n_cel > MAX_CELULAS:
        raise ValueError(f"grade grande demais: {n_cel} células")

    ix, iy = np.meshgrid(np.arange(ix0, ix1, dtype=np.int64),
                         np.arange(iy0, iy1, dtype=np.int64))
    ix, iy = ix.ravel(), iy.ravel()
    xs, ys = X_ORIGEM + ix * tam_m, Y_ORIGEM + iy * tam_m

    lons, lats = [], []
    for dx, dy in ((0, 0), (tam_m, 0), (0, tam_m), (tam_m, tam_m)):
        lo, la = _VOLTA.transform(xs + dx, ys + dy)
        lons.append(lo)
        lats.append(la)
    lons, lats = np.array(lons), np.array(lats)
    lon_c, lat_c = _VOLTA.transform(xs + tam_m / 2, ys + tam_m / 2)

    return pd.DataFrame({
        "celula_id": iy * nx_nac + ix,
        "oeste": lons.min(axis=0), "sul": lats.min(axis=0),
        "leste": lons.max(axis=0), "norte": lats.max(axis=0),
        "lon_c": lon_c, "lat_c": lat_c,
    })

def filtrar_estado(grade: pd.DataFrame, uf: str = "RO", ano: int = 2020) -> pd.DataFrame:
    import geobr
    import geopandas as gpd

    estado = geobr.read_state(code_state=uf, year=ano).to_crs(4326)
    pontos = gpd.GeoDataFrame(
        grade[["celula_id"]],
        geometry=gpd.points_from_xy(grade["lon_c"], grade["lat_c"]),
        crs=4326,
    )
    dentro = gpd.sjoin(pontos, estado[["geometry"]], how="inner", predicate="within")
    return grade[grade["celula_id"].isin(dentro["celula_id"])].reset_index(drop=True)

def bbox_estado(uf: str, ano: int = 2020, margem: float = 0.05):
    import geobr

    o, s, l, n = geobr.read_state(code_state=uf, year=ano).to_crs(4326).total_bounds
    return (o - margem, s - margem, l + margem, n + margem)

if __name__ == "__main__":
    g = gerar_grade()
    print("células:", len(g))
    print(g.head(3).to_string())
    print("ids únicos:", g["celula_id"].is_unique)
    ro = filtrar_estado(g)
    print("células em RO:", len(ro))
    print("memória (MB):", round(g.memory_usage(deep=True).sum() / 1e6, 2))
