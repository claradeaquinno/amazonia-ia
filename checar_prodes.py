from pathlib import Path
import numpy as np
import pyogrio

# caixa com folga que contém a Amazônia Legal
LON_MIN, LON_MAX = -74.5, -43.5
LAT_MIN, LAT_MAX = -18.5, 5.5

for shp in sorted(Path("dados/prodes").rglob("*.shp")):
    print("=" * 70)
    print(shp.name)

    # só bounds, sem carregar geometria (leve mesmo com 835 mil feições)
    fids, b = pyogrio.read_bounds(shp)   # b: (4, n) = minx, miny, maxx, maxy
    minx, miny, maxx, maxy = b
    vazia = np.isnan(b).any(axis=0)
    fora = ~vazia & ((minx < LON_MIN) | (maxx > LON_MAX) | (miny < LAT_MIN) | (maxy > LAT_MAX))
    print(f"feições: {len(fids)} | fora da caixa: {fora.sum()} | geometria vazia: {vazia.sum()}")
    for k in np.where(fora)[0][:5]:
        print("  fid", fids[k], "bounds", np.round(b[:, k], 3))

    df = pyogrio.read_dataframe(shp, read_geometry=False,
                                columns=["state", "class_name", "year", "area_km"])
    print("class_name:", df["class_name"].value_counts().head(25).to_dict())
    print("year min/max/nulos:", df["year"].min(), df["year"].max(), int(df["year"].isna().sum()))
    print("area_km total:", round(df["area_km"].sum(), 1), "| nulos:", int(df["area_km"].isna().sum()))
    print("km² por estado:", df.groupby("state")["area_km"].sum().round(0)
          .sort_values(ascending=False).head(10).to_dict())
    if shp.name.startswith("yearly"):
        print("km² por ano:")
        print(df.groupby("year")["area_km"].sum().round(0).to_string())
