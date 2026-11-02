import requests
import xml.etree.ElementTree as ET

URL = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
r = requests.get(URL, params={"SERVICE": "WMS", "REQUEST": "GetCapabilities"}, timeout=30)
r.raise_for_status()

ns = {"w": "http://www.opengis.net/wms"}
nomes = [n.text for n in ET.fromstring(r.content).iterfind(".//w:Layer/w:Name", ns) if n.text]

print("total de camadas:", len(nomes))
for nome in nomes:
    if any(t in nome.lower() for t in ("hls", "landsat", "sentinel")):
        print(nome)
