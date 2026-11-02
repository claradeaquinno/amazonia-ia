from pathlib import Path
from io import BytesIO
import xml.etree.ElementTree as ET

import numpy as np
import requests
from PIL import Image

URL = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"  # host fixo
NS = {"w": "http://www.opengis.net/wms"}
CAMADAS = [
    "HLS_S30_Nadir_BRDF_Adjusted_Reflectance",
    "HLS_L30_Nadir_BRDF_Adjusted_Reflectance",
    "OPERA_L3_DIST-ALERT-HLS_Color_Index",
]
# WMS 1.3.0 + EPSG:4326 => ordem lat_min, lon_min, lat_max, lon_max
BBOX = (-9.75, -63.75, -9.50, -63.50)  # ~27 km em Rondônia (área de teste)
DATAS = ["2024-08-10", "2024-08-15", "2024-08-20",
         "2025-08-10", "2025-08-15", "2025-08-20"]
LADO = 1024
MAX_BYTES = 10_000_000
SAIDA = Path("teste_hls")
SAIDA.mkdir(exist_ok=True)

# Parte 1: período de datas e área de cada camada
r = requests.get(URL, params={"SERVICE": "WMS", "REQUEST": "GetCapabilities"}, timeout=30)
r.raise_for_status()
for camada in ET.fromstring(r.content).iterfind(".//w:Layer", NS):
    nome = camada.findtext("w:Name", namespaces=NS)
    if nome not in CAMADAS:
        continue
    print(f"\n== {nome}")
    for d in camada.findall("w:Dimension", NS):
        print(" ", d.get("name"), (d.text or "").strip()[-150:])
    bb = camada.find("w:EX_GeographicBoundingBox", NS)
    if bb is not None:
        print("  bbox:", [bb.findtext(f"w:{k}", namespaces=NS) for k in
              ("westBoundLongitude", "southBoundLatitude",
               "eastBoundLongitude", "northBoundLatitude")])

# Parte 2: GetMap real, medindo quanto da imagem tem dado (alpha > 0)
print("\n== GetMap")
for camada in CAMADAS:
    for data in DATAS:
        params = {
            "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
            "LAYERS": camada, "STYLES": "", "CRS": "EPSG:4326",
            "BBOX": ",".join(map(str, BBOX)),
            "WIDTH": LADO, "HEIGHT": LADO,
            "FORMAT": "image/png", "TRANSPARENT": "TRUE", "TIME": data,
        }
        try:
            resp = requests.get(URL, params=params, timeout=30)
        except requests.RequestException as e:
            print(f"{camada} {data}: falha de rede ({type(e).__name__})")
            continue
        tipo = resp.headers.get("Content-Type", "")
        if not tipo.startswith("image/") or len(resp.content) > MAX_BYTES:
            print(f"{camada} {data}: resposta inválida ({tipo}) {resp.text[:150]!r}")
            continue
        img = Image.open(BytesIO(resp.content)).convert("RGBA")
        cobertura = float((np.asarray(img)[..., 3] > 0).mean())
        img.save(SAIDA / f"{camada[:12]}_{data}.png")
        print(f"{camada[:40]:40} {data}  com dado: {cobertura:.0%}")