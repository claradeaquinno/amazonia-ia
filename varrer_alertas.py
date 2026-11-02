import time
from io import BytesIO

import numpy as np
import requests
from PIL import Image

from buscar_satelite import GIBS_URL, validar_bbox
from testar_dist_floresta import COR_STATUS, ALTA_EM_CURSO

CAMADA = "OPERA_L3_DIST-ALERT-HLS_Color_Index"
DATA = "2025-08-15"
LADO = 256
PASSO = 0.25  # graus, ~27 km
# lat_min, lon_min, lat_max, lon_max: coordenadas APROXIMADAS (sul do Pará, perto de Novo Progresso)
REGIAO = (-7.5, -55.9, -6.5, -54.9)


def status_do_quadrado(bbox):
    params = {
        "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
        "LAYERS": CAMADA, "STYLES": "", "CRS": "EPSG:4326",
        "BBOX": ",".join(map(str, bbox)), "WIDTH": LADO, "HEIGHT": LADO,
        "FORMAT": "image/png", "TRANSPARENT": "TRUE", "TIME": DATA,
    }
    resp = requests.get(GIBS_URL, params=params, timeout=20)
    tipo = resp.headers.get("Content-Type", "")
    if resp.status_code != 200 or not tipo.startswith("image/") or len(resp.content) > 5_000_000:
        return None
    rgb = np.asarray(Image.open(BytesIO(resp.content)).convert("RGB")).astype(np.int16)
    status = np.full(rgb.shape[:2], -1, dtype=np.int8)
    for codigo, cor in COR_STATUS.items():
        status[np.all(rgb == np.array(cor), axis=2)] = codigo
    return status


resultados = []
lat_min, lon_min, lat_max, lon_max = REGIAO
lat = lat_min
while lat + PASSO <= lat_max + 1e-9:
    lon = lon_min
    while lon + PASSO <= lon_max + 1e-9:
        bbox = (round(lat, 4), round(lon, 4), round(lat + PASSO, 4), round(lon + PASSO, 4))
        try:
            validar_bbox(bbox)
            st = status_do_quadrado(bbox)
        except (ValueError, requests.RequestException) as e:
            print(bbox, "pulado:", type(e).__name__)
            st = None
        time.sleep(0.3)  # serviço público
        if st is not None:
            resultados.append((float(np.isin(st, ALTA_EM_CURSO).mean()),
                               float((st == 8).mean()), float((st < 0).mean()), bbox))
        lon += PASSO
    lat += PASSO

print(f"\ndata {DATA} | em curso >=50% | encerrado >=50% | fora da legenda | bbox")
for em_curso, enc, fora, bbox in sorted(resultados, reverse=True)[:8]:
    print(f"{em_curso:14.2%} | {enc:16.2%} | {fora:14.1%} | {bbox}")