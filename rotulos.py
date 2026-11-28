# rotulos.py
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely import box

from grade import (ALBERS_BR, EXTENSAO_M, TAM_M, VERSAO_GRADE, X_ORIGEM,
                   Y_ORIGEM, bbox_estado, filtrar_estado, gerar_grade)

CLASSES = {"DESMATAMENTO_CR", "DESMATAMENTO_VEG", "MINERACAO"}


def celulas_albers(uf: str) -> gpd.GeoDataFrame:
    g = filtrar_estado(gerar_grade(bbox_estado(uf)), uf=uf)
    nx = int(EXTENSAO_M // TAM_M)
    ids = g["celula_id"].to_numpy()
    xs = X_ORIGEM + (ids % nx) * TAM_M
    ys = Y_ORIGEM + (ids // nx) * TAM_M
    geom = [box(x, y, x + TAM_M, y + TAM_M) for x, y in zip(xs, ys)]
    return gpd.GeoDataFrame({"celula_id": ids}, geometry=geom, crs=ALBERS_BR)


def agregar_alertas(shp: str, uf: str):
    a = gpd.read_file(shp, bbox=bbox_estado(uf))
    a = a[a["CLASSNAME"].isin(CLASSES)].copy()
    a["geometry"] = a.geometry.make_valid()
    a = a.to_crs(ALBERS_BR)
    a["mes"] = pd.to_datetime(a["VIEW_DATE"]).dt.to_period("M").dt.to_timestamp()
    area_uf = a.loc[a["UF"] == uf].geometry.area.sum() / 1e6

    cel = celulas_albers(uf)
    cruz = gpd.overlay(a[["mes", "geometry"]], cel, how="intersection")
    cruz["area_km2"] = cruz.geometry.area / 1e6
    tabela = cruz.groupby(["celula_id", "mes"], as_index=False)["area_km2"].sum()
    return tabela, area_uf, len(a), len(cel)


if __name__ == "__main__":
    shp = sys.argv[1]
    uf = sys.argv[2].upper() if len(sys.argv) > 2 else "RO"
    tabela, area_uf, n_alertas, n_cel = agregar_alertas(shp, uf)

    Path("dados").mkdir(exist_ok=True)
    base = f"dados/rotulos_{uf.lower()}"
    tabela.to_csv(base + ".csv", index=False)
    Path(base + ".meta.json").write_text(json.dumps({
        "versao_grade": VERSAO_GRADE, "uf": uf, "tam_m": TAM_M,
        "classes": sorted(CLASSES), "n_celulas": n_cel,
    }, indent=2))

    print("estado:", uf, "| células do estado:", n_cel)
    print("alertas das classes escolhidas na região:", n_alertas)
    print("linhas (célula, mês) com alerta:", len(tabela))
    print("células com algum alerta:", tabela["celula_id"].nunique())
    print("meses:", tabela["mes"].min().date(), "a", tabela["mes"].max().date())
    print("área nas células (km²):", round(tabela["area_km2"].sum(), 1))
    print(f"área dos alertas com UF={uf} (km²):", round(area_uf, 1))
    print(tabela["area_km2"].describe().round(4).to_string())