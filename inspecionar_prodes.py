import sys
from pathlib import Path
import pyogrio

pasta = Path("dados/prodes")
shps = sorted(pasta.rglob("*.shp"))
if not shps:
    sys.exit("Nenhum .shp encontrado em dados/prodes")

for P in shps:
    print("=" * 70)
    print(P)
    info = pyogrio.read_info(P)
    print("CRS:", info["crs"])
    print("feições:", info["features"])
    print("tipo:", info["geometry_type"])
    print("bounds:", info["total_bounds"])
    print("encoding:", info.get("encoding"))
    print("campos:", list(info["fields"]))
    df = pyogrio.read_dataframe(P, read_geometry=False, max_features=5)
    print(df.to_string())
