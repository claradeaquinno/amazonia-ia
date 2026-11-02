import time
from datetime import date, timedelta
from io import BytesIO

import numpy as np
import requests
from PIL import Image

URL = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"  # host fixo
BBOX = (-9.75, -63.75, -9.50, -63.50)  # lat_min, lon_min, lat_max, lon_max
CAMADAS = [
    "HLS_S30_Nadir_BRDF_Adjusted_Reflectance",
    "HLS_L30_Nadir_BRDF_Adjusted_Reflectance",
]
INICIO = date(2025, 8, 1)
DIAS = 31
LADO = 128
MAX_BYTES = 2_000_000


def cobertura(camada, dia):
    params = {
        "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
        "LAYERS": camada, "STYLES": "", "CRS": "EPSG:4326",
        "BBOX": ",".join(map(str, BBOX)),
        "WIDTH": LADO, "HEIGHT": LADO,
        "FORMAT": "image/png", "TRANSPARENT": "TRUE", "TIME": dia,
    }
    resp = requests.get(URL, params=params, timeout=20)
    tipo = resp.headers.get("Content-Type", "")
    if not tipo.startswith("image/") or len(resp.content) > MAX_BYTES:
        return None
    img = Image.open(BytesIO(resp.content)).convert("RGBA")
    return float((np.asarray(img)[..., 3] > 0).mean())


for camada in CAMADAS:
    com_dado = []
    for i in range(DIAS):
        dia = INICIO + timedelta(days=i)
        try:
            c = cobertura(camada, dia.isoformat())
        except requests.RequestException as e:
            print(dia, "falha de rede:", type(e).__name__)
            continue
        if c is None:
            print(dia, "resposta inválida")
        elif c > 0:
            com_dado.append(f"{dia} ({c:.0%})")
        time.sleep(0.3)  # não sobrecarregar o serviço público
    print(f"\n{camada}\n  datas com dado: {com_dado or 'nenhuma'}")