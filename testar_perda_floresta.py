import sys
from pathlib import Path

import numpy as np
from PIL import Image

PIXEL_M = 30  # resolução aproximada do HLS


def mascara_floresta(a):
    soma = a.sum(axis=2)
    g = a[..., 1] / np.maximum(soma, 1)
    return (a.mean(axis=2) < 85) & (g > 0.41)


def main(caminho_antes, caminho_depois):
    antes = np.asarray(Image.open(caminho_antes).convert("RGB")).astype(np.int16)
    depois = np.asarray(Image.open(caminho_depois).convert("RGB")).astype(np.int16)
    if antes.shape != depois.shape:
        sys.exit(f"tamanhos diferentes: {antes.shape} vs {depois.shape}")

    f_antes, f_depois = mascara_floresta(antes), mascara_floresta(depois)
    perda = f_antes & ~f_depois
    ganho = ~f_antes & f_depois
    mantida = f_antes & f_depois

    ha_px = PIXEL_M * PIXEL_M / 10_000
    n = f_antes.size
    print(f"floresta antes : {f_antes.mean():.1%} da cena ({f_antes.sum() * ha_px:,.0f} ha)")
    print(f"floresta depois: {f_depois.mean():.1%} da cena ({f_depois.sum() * ha_px:,.0f} ha)")
    print(f"perda (floresta -> não floresta): {perda.sum()} px = {perda.sum() * ha_px:,.0f} ha "
          f"({perda.sum() / max(f_antes.sum(), 1):.1%} da floresta do antes)")
    print(f"ganho (não floresta -> floresta): {ganho.sum()} px = {ganho.sum() * ha_px:,.0f} ha")

    mapa = np.full((*f_antes.shape, 3), 90, dtype=np.uint8)
    mapa[mantida] = [20, 90, 40]
    mapa[perda] = [255, 60, 40]
    mapa[ganho] = [60, 120, 255]
    saida = Path("teste_hls") / "mapa_floresta.png"
    Image.fromarray(mapa).save(saida)
    print("mapa salvo em", saida, "(verde=mantida, vermelho=perda, azul=ganho, cinza=outro)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("uso: python testar_perda_floresta.py <antes.png> <depois.png>")
    for p in sys.argv[1:]:
        if not Path(p).is_file():
            sys.exit(f"arquivo não encontrado: {p}")
    main(*sys.argv[1:])