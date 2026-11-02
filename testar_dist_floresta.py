import sys
from pathlib import Path

import numpy as np
from PIL import Image

from testar_perda_floresta import mascara_floresta

PIXEL_M = 30
COR_STATUS = {
    0: (18, 18, 18), 1: (0, 85, 85), 2: (137, 127, 78), 3: (222, 224, 67),
    4: (0, 136, 136), 5: (228, 135, 39), 6: (224, 27, 7),
    7: (119, 119, 119), 8: (221, 221, 221),
}
ALTA_EM_CURSO = (4, 5, 6)   # >=50%: primeira detecção, provisório, confirmado em curso
ALTA_ENCERRADA = (8,)       # >=50%: confirmado e encerrado


def carregar_rgb(caminho, tamanho=None):
    img = Image.open(caminho).convert("RGB")
    if tamanho is not None:
        img = img.resize(tamanho, Image.NEAREST)  # camada categórica: sem interpolar
    return np.asarray(img).astype(np.int16)


def status_da_camada(rgb):
    status = np.full(rgb.shape[:2], -1, dtype=np.int8)
    for codigo, cor in COR_STATUS.items():
        status[np.all(rgb == np.array(cor), axis=2)] = codigo
    return status


def main(antes_png, depois_png, dist_antes_png, dist_depois_png):
    antes = carregar_rgb(antes_png)
    depois = carregar_rgb(depois_png)
    if antes.shape != depois.shape:
        sys.exit(f"tamanhos diferentes: {antes.shape} vs {depois.shape}")
    tamanho = (antes.shape[1], antes.shape[0])
    st_a = status_da_camada(carregar_rgb(dist_antes_png, tamanho))
    st_d = status_da_camada(carregar_rgb(dist_depois_png, tamanho))
    print(f"cor fora da legenda: antes {np.mean(st_a < 0):.1%}, depois {np.mean(st_d < 0):.1%}")

    f_antes, f_depois = mascara_floresta(antes), mascara_floresta(depois)
    ha_px = PIXEL_M * PIXEL_M / 10_000
    print(f"floresta do antes: {f_antes.sum() * ha_px:,.0f} ha | do depois: {f_depois.sum() * ha_px:,.0f} ha")

    em_curso = np.isin(st_d, ALTA_EM_CURSO) & (st_a == 0)
    encerrado = np.isin(st_d, ALTA_ENCERRADA) & (st_a == 0)
    for nome, m in (("em curso (4,5,6)", em_curso), ("encerrado (8)", encerrado)):
        sobre = m & f_antes
        print(f"\nalerta novo >=50% {nome}: {m.sum() * ha_px:,.0f} ha")
        print(f"  sobre floresta do antes: {sobre.sum() * ha_px:,.0f} ha")
        print(f"  ...já sem cor de floresta no depois: {(sobre & ~f_depois).sum() * ha_px:,.0f} ha")
        print(f"  ...ainda com cor de floresta no depois: {(sobre & f_depois).sum() * ha_px:,.0f} ha")

    mapa = np.full((*f_antes.shape, 3), 90, dtype=np.uint8)
    mapa[f_antes] = [20, 90, 40]
    mapa[encerrado & f_antes] = [240, 170, 40]
    mapa[em_curso & f_antes] = [255, 40, 30]
    saida = Path("teste_hls") / "mapa_dist_floresta.png"
    Image.fromarray(mapa).save(saida)
    print("\nmapa:", saida, "(verde=floresta antes, laranja=alerta encerrado, vermelho=alerta em curso)")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("uso: python testar_dist_floresta.py <antes.png> <depois.png> <dist_antes.png> <dist_depois.png>")
    for p in sys.argv[1:]:
        if not Path(p).is_file():
            sys.exit(f"arquivo não encontrado: {p}")
    main(*sys.argv[1:])