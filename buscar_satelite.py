import time
from datetime import date, timedelta
from io import BytesIO
from math import cos, isfinite, radians
from pathlib import Path

import numpy as np
import requests
from PIL import Image

GIBS_URL = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"  # host fixo
CAMADA = "HLS_S30_Nadir_BRDF_Adjusted_Reflectance"
DATA_MIN = date(2015, 12, 1)
JANELA_MAX = 7
COBERTURA_MIN = 0.95
NUVEM_MAX = 0.10  # fração máxima de nuvem/névoa aceita
LADO_MAX_PX = 1024
LADO_SONDA_PX = 64
MAX_BYTES = 10_000_000
AREA_MAX_KM2 = 950.0
LADO_MAX_KM = 35.0
# lat_min, lon_min, lat_max, lon_max (aproximado)
AMAZONIA = (-18.0, -80.0, 6.0, -43.0)


def validar_bbox(bbox):
    try:
        lat_min, lon_min, lat_max, lon_max = (float(v) for v in bbox)
    except (TypeError, ValueError):
        raise ValueError("bbox inválido")
    if not all(isfinite(v) for v in (lat_min, lon_min, lat_max, lon_max)):
        raise ValueError("bbox inválido")
    if lat_min >= lat_max or lon_min >= lon_max:
        raise ValueError("cantos do bbox fora de ordem")
    a = AMAZONIA
    if lat_min < a[0] or lon_min < a[1] or lat_max > a[2] or lon_max > a[3]:
        raise ValueError("área fora da Amazônia")
    alt_km = (lat_max - lat_min) * 111.32
    larg_km = (lon_max - lon_min) * 111.32 * cos(radians((lat_min + lat_max) / 2))
    if alt_km * larg_km > AREA_MAX_KM2 or max(alt_km, larg_km) > LADO_MAX_KM:
        raise ValueError("área selecionada grande demais")
    return (lat_min, lon_min, lat_max, lon_max), larg_km, alt_km


def dimensoes_px(larg_km, alt_km):
    # ~30 m/pixel (resolução nativa do HLS), limitado a LADO_MAX_PX; sem distorcer
    escala = min(1000 / 30, LADO_MAX_PX / max(larg_km, alt_km))
    return max(64, round(larg_km * escala)), max(64, round(alt_km * escala))


def _requisitar(bbox, dia, largura, altura):
    params = {
        "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
        "LAYERS": CAMADA, "STYLES": "", "CRS": "EPSG:4326",
        "BBOX": ",".join(map(str, bbox)),  # WMS 1.3.0: lat,lon
        "WIDTH": largura, "HEIGHT": altura,
        "FORMAT": "image/png", "TRANSPARENT": "TRUE", "TIME": dia.isoformat(),
    }
    resp = requests.get(GIBS_URL, params=params, timeout=20)
    tipo = resp.headers.get("Content-Type", "")
    if resp.status_code != 200 or not tipo.startswith("image/") or len(resp.content) > MAX_BYTES:
        return None
    img = Image.open(BytesIO(resp.content)).convert("RGBA")
    return img if img.size == (largura, altura) else None


def fracao_nuvem(img):
    """Proxy: pixels claros e pouco saturados. Em 2 imagens de Rondônia:
    nuvem pesada 51%, cena limpa 1,9%. Solo muito claro vira falso positivo."""
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    claro = a.mean(axis=2) > 140
    pouco_saturado = (a.max(axis=2) - a.min(axis=2)) < 45
    return float((claro & pouco_saturado).mean())


def buscar_imagem_satelite(bbox, data_alvo, janela=7):
    """Devolve (imagem RGB, data usada, fração de nuvem): o dia mais próximo do alvo
    com cobertura completa e nuvem <= NUVEM_MAX."""
    bbox, larg_km, alt_km = validar_bbox(bbox)
    alvo = date.fromisoformat(data_alvo)
    hoje = date.today()
    if not (DATA_MIN <= alvo <= hoje):
        raise ValueError("data fora do intervalo")
    if not (0 <= janela <= JANELA_MAX):
        raise ValueError("janela inválida")

    largura, altura = dimensoes_px(larg_km, alt_km)
    k = LADO_SONDA_PX / max(largura, altura)
    sonda_l, sonda_a = max(8, round(largura * k)), max(8, round(altura * k))

    deslocamentos = [0]
    for d in range(1, janela + 1):
        deslocamentos += [-d, d]

    menor_nuvem = None
    for off in deslocamentos:  # do mais próximo do alvo para o mais distante
        dia = alvo + timedelta(days=off)
        if dia < DATA_MIN or dia > hoje:
            continue
        sonda = _requisitar(bbox, dia, sonda_l, sonda_a)
        time.sleep(0.3)  # serviço público: não sobrecarregar
        if sonda is None or (np.asarray(sonda)[..., 3] > 0).mean() < COBERTURA_MIN:
            continue
        nuvem = fracao_nuvem(sonda)
        menor_nuvem = nuvem if menor_nuvem is None else min(menor_nuvem, nuvem)
        if nuvem > NUVEM_MAX:
            continue
        img = _requisitar(bbox, dia, largura, altura)
        if img is not None:
            return img.convert("RGB"), dia.isoformat(), nuvem
    detalhe = "" if menor_nuvem is None else f" (menor nuvem achada: {menor_nuvem:.0%})"
    raise LookupError(f"sem imagem limpa em {data_alvo} ±{janela} dias{detalhe}")


if __name__ == "__main__":
    bbox = (-9.75, -63.75, -9.50, -63.50)  # área de teste em Rondônia
    saida = Path("teste_hls")
    saida.mkdir(exist_ok=True)
    for rotulo, alvo in (("antes", "2024-08-15"), ("depois", "2025-08-15")):
        try:
            img, usada, nuvem = buscar_imagem_satelite(bbox, alvo)
        except LookupError as e:
            print(rotulo, "->", e)
            continue
        img.save(saida / f"par_{rotulo}_{usada}.png")
        print(f"{rotulo}: pedida {alvo}, usada {usada}, {img.size}, nuvem ~ {nuvem:.0%}")