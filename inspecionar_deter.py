# inspecionar_deter.py
import sys

import geopandas as gpd
import pyogrio

from grade import RONDONIA

caminho = sys.argv[1]

info = pyogrio.read_info(caminho)
print("CRS:", info["crs"])
print("feições no arquivo:", info["features"])
print("campos:", list(info["fields"]))

ro = gpd.read_file(caminho, bbox=RONDONIA)      # filtra na leitura, sem carregar o Brasil todo
print("feições no retângulo de RO:", len(ro))
print(ro.drop(columns="geometry").head(3).to_string())

for col in ro.columns:
    if col.lower() in ("classname", "class_name", "uf", "sensor", "satellite"):
        print(col, ro[col].value_counts().to_dict())
    if "date" in col.lower():
        print(col, "de", ro[col].min(), "até", ro[col].max())