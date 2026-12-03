"""Contorno do bioma Amazonia (IBGE) simplificado em GeoJSON, para a linha vermelha do mapa de previsoes."""
import json
from pathlib import Path

import geobr
import shapely
from shapely.geometry import mapping

b = geobr.read_biomes(year=2019)
col = next(c for c in b.columns if "name" in c.lower() and "biome" in c.lower())
b = b[b[col].str.contains("Amaz", case=False)].to_crs(4326)
geom = b.geometry.union_all().simplify(0.02, preserve_topology=True)
geom = shapely.set_precision(geom, 0.0001)
saida = Path("static/amazonia_limite.geojson")
saida.write_text(json.dumps({"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"nome": "Bioma Amazônia (Brasil)"}, "geometry": mapping(geom)}]}), encoding="utf-8")
print(f"{saida}: {saida.stat().st_size / 1024:.0f} KB, {shapely.get_num_coordinates(geom)} vertices")
