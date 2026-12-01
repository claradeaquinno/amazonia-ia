"""Grade e rotulos DETER do bioma Amazonia, por estado da Amazonia Legal (com cache por estado).
Celulas: grade nacional ancorada de 5 km (mesmos ids de RO e PA), so as que o centro cai no bioma.
Rotulos longos: (celula_id, mes, CLASSNAME, area_km2) para CR, VEG, MINERACAO e CICATRIZ_DE_QUEIMADA.
Grupos derivados depois: desmatamento = CR+VEG+MINERACAO (como no alvo de RO), garimpo = MINERACAO, queimada = CICATRIZ."""
import sys
from pathlib import Path

import geobr
import geopandas as gpd
import pandas as pd

from grade import ALBERS_BR, bbox_estado
from rotulos import celulas_albers

SHP = "dados/deter/deter-amz-deter-public.shp"
UFS = ["RO", "AC", "AM", "RR", "AP", "PA", "MA", "TO", "MT"]
CLASSES = ["DESMATAMENTO_CR", "DESMATAMENTO_VEG", "MINERACAO", "CICATRIZ_DE_QUEIMADA"]
PASTA = Path("dados/amazonia")


def carregar_bioma():
    b = geobr.read_biomes(year=2019)
    col = next(c for c in b.columns if "name" in c.lower() and "biome" in c.lower())
    return b[b[col].str.contains("Amaz", case=False)].to_crs(ALBERS_BR)


def celulas_uf(uf, bioma):
    c = celulas_albers(uf)
    pts = gpd.GeoDataFrame({"celula_id": c["celula_id"]}, geometry=c.geometry.centroid, crs=ALBERS_BR)
    dentro = gpd.sjoin(pts, bioma[["geometry"]], how="inner", predicate="within")
    return c[c["celula_id"].isin(dentro["celula_id"])].reset_index(drop=True)


def rotular_uf(uf, cel):
    a = gpd.read_file(SHP, bbox=bbox_estado(uf))
    a = a[a["CLASSNAME"].isin(CLASSES)].copy()
    a["geometry"] = a.geometry.make_valid()
    a = a.to_crs(ALBERS_BR)
    a["mes"] = pd.to_datetime(a["VIEW_DATE"]).dt.to_period("M").dt.to_timestamp()
    partes = []
    for ano, g in a.groupby(a["mes"].dt.year):  # um ano por vez: limita a memoria
        cruz = gpd.overlay(g[["CLASSNAME", "mes", "geometry"]], cel[["celula_id", "geometry"]],
                           how="intersection")
        cruz["area_km2"] = cruz.geometry.area / 1e6
        partes.append(cruz.groupby(["celula_id", "mes", "CLASSNAME"], as_index=False)["area_km2"].sum())
        print(f"  {uf} {ano}: {len(g)} alertas", flush=True)
    return pd.concat(partes, ignore_index=True), len(a)


def conferir_ro():
    f = PASTA / "rotulos_ro.parquet"
    if not f.exists() or not Path("dados/rotulos_ro.csv").exists():
        return
    ro = pd.read_parquet(f)
    desmat = ro.loc[ro["CLASSNAME"].isin(CLASSES[:3]), "area_km2"].sum()
    queim = ro.loc[ro["CLASSNAME"] == "CICATRIZ_DE_QUEIMADA", "area_km2"].sum()
    ref_d = pd.read_csv("dados/rotulos_ro.csv")["area_km2"].sum()
    cl = pd.read_csv("dados/classes_ro.csv")
    ref_q = cl.loc[cl["grupo"] == "queimada", "area_km2"].sum()
    print(f"\nconferencia RO: desmatamento {desmat:.1f} km2 x rotulos_ro.csv {ref_d:.1f} ({100 * (desmat / ref_d - 1):+.2f}%)"
          f" | queimada {queim:.1f} km2 x classes_ro.csv {ref_q:.1f} ({100 * (queim / ref_q - 1):+.2f}%)")


def main():
    PASTA.mkdir(parents=True, exist_ok=True)
    bioma = carregar_bioma()
    ufs = [u.upper() for u in sys.argv[1:]] or UFS
    for uf in ufs:
        fr, fc = PASTA / f"rotulos_{uf.lower()}.parquet", PASTA / f"celulas_{uf.lower()}.csv"
        if fr.exists() and fc.exists():
            print(f"{uf}: em cache, pulando", flush=True)
            continue
        cel = celulas_uf(uf, bioma)
        print(f"{uf}: {len(cel)} celulas no bioma", flush=True)
        tab, n = rotular_uf(uf, cel)
        cen = gpd.GeoSeries(cel.geometry.centroid, crs=ALBERS_BR).to_crs(4326)
        pd.DataFrame({"celula_id": cel["celula_id"], "uf": uf, "lon_c": cen.x, "lat_c": cen.y}).to_csv(fc, index=False)
        tab.to_parquet(fr, index=False)
        por = tab.groupby("CLASSNAME")["area_km2"].sum().round(1).to_dict()
        print(f"{uf}: {n} alertas | {len(tab)} linhas (celula, mes, classe) | area por classe {por}", flush=True)

    if all((PASTA / f"rotulos_{u.lower()}.parquet").exists() for u in UFS):
        cel = pd.concat([pd.read_csv(PASTA / f"celulas_{u.lower()}.csv") for u in UFS], ignore_index=True)
        assert cel["celula_id"].is_unique, "celula em mais de um estado"
        cel.to_csv(PASTA / "celulas_amazonia.csv", index=False)
        rot = pd.concat([pd.read_parquet(PASTA / f"rotulos_{u.lower()}.parquet") for u in UFS], ignore_index=True)
        rot.to_parquet(PASTA / "rotulos_amazonia.parquet", index=False)
        print(f"\nAMAZONIA: {len(cel):,} celulas | {len(rot):,} linhas | celulas por estado "
              f"{cel['uf'].value_counts().to_dict()}")
        conferir_ro()


if __name__ == "__main__":
    main()
