"""Area mensal por celula das classes DETER fora do alvo (queimada, degradacao,
corte seletivo). Mesma grade e mesma intersecao do rotulos.py; nao altera os rotulos.

Uso: python rotulos_classes.py <shapefile> [UF]   ->  dados/classes_<uf>.csv
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

from grade import ALBERS_BR, VERSAO_GRADE, bbox_estado
from rotulos import celulas_albers

GRUPOS = {
    "CICATRIZ_DE_QUEIMADA": "queimada",
    "DEGRADACAO": "degradacao",
    "CS_DESORDENADO": "corte_seletivo",
    "CS_GEOMETRICO": "corte_seletivo",
    "CORTE_SELETIVO": "corte_seletivo",
}


def agregar_classes(shp: str, uf: str):
    a = gpd.read_file(shp, bbox=bbox_estado(uf))
    a = a[a["CLASSNAME"].isin(list(GRUPOS))].copy()
    a["grupo"] = a["CLASSNAME"].map(GRUPOS)
    a["geometry"] = a.geometry.make_valid()
    a = a.to_crs(ALBERS_BR)
    a["mes"] = pd.to_datetime(a["VIEW_DATE"]).dt.to_period("M").dt.to_timestamp()
    n_por_grupo = a["grupo"].value_counts()
    area_uf = (a.loc[a["UF"] == uf].assign(km2=lambda d: d.geometry.area / 1e6)
               .groupby("grupo")["km2"].sum())

    cel = celulas_albers(uf)
    cruz = gpd.overlay(a[["mes", "grupo", "geometry"]], cel, how="intersection")
    cruz["area_km2"] = cruz.geometry.area / 1e6
    tabela = cruz.groupby(["celula_id", "mes", "grupo"], as_index=False)["area_km2"].sum()
    return tabela, n_por_grupo, area_uf


if __name__ == "__main__":
    shp = sys.argv[1]
    uf = sys.argv[2].upper() if len(sys.argv) > 2 else "RO"
    tabela, n_por_grupo, area_uf = agregar_classes(shp, uf)

    base = Path("dados") / f"classes_{uf.lower()}"
    tabela.to_csv(base.with_suffix(".csv"), index=False)
    base.with_suffix(".meta.json").write_text(json.dumps(
        {"versao_grade": VERSAO_GRADE, "uf": uf, "grupos": GRUPOS}, indent=2))

    print("alertas por grupo no retangulo de", uf, ":", n_por_grupo.to_dict())
    print("linhas (celula, mes, grupo):", len(tabela))
    print("celulas com alguma ocorrencia:", tabela["celula_id"].nunique())
    print("meses:", tabela["mes"].min().date(), "a", tabela["mes"].max().date())
    print("area nas celulas x area dos alertas com UF =", uf, "(km2):")
    comp = pd.DataFrame({"nas_celulas": tabela.groupby("grupo")["area_km2"].sum(),
                         "alertas_uf": area_uf}).round(1)
    print(comp.to_string())
    print("area por ano (km2):")
    print(tabela.assign(ano=tabela["mes"].dt.year)
          .pivot_table(index="ano", columns="grupo", values="area_km2", aggfunc="sum")
          .round(1).to_string())
