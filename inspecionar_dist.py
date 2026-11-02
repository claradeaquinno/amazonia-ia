import sys
import xml.etree.ElementTree as ET
from collections import Counter

import numpy as np
import requests
from PIL import Image

URL = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"  # host fixo
CAMADA = "OPERA_L3_DIST-ALERT-HLS_Color_Index"
NS = {"w": "http://www.opengis.net/wms"}
XLINK = "{http://www.w3.org/1999/xlink}href"

r = requests.get(URL, params={"SERVICE": "WMS", "REQUEST": "GetCapabilities"}, timeout=30)
r.raise_for_status()
for camada in ET.fromstring(r.content).iterfind(".//w:Layer", NS):
    if camada.findtext("w:Name", namespaces=NS) != CAMADA:
        continue
    print("Título:", camada.findtext("w:Title", namespaces=NS))
    print("Resumo:", (camada.findtext("w:Abstract", namespaces=NS) or "(vazio)")[:500])
    for leg in camada.iterfind(".//w:LegendURL/w:OnlineResource", NS):
        print("Legenda:", leg.get(XLINK))

for caminho in sys.argv[1:]:
    img = np.asarray(Image.open(caminho).convert("RGBA"))
    visivel = img[..., 3] > 0
    total = int(visivel.sum())
    cores = Counter(map(tuple, img[visivel][:, :3].tolist()))
    print(f"\n{caminho}: {total} px com dado")
    for cor, n in cores.most_common(8):
        print(f"  RGB{cor}: {n / total:.1%}")