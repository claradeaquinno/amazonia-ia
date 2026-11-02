import sys
from pathlib import Path

import numpy as np
from PIL import Image

LIMIAR_MUDANCA = 25  # igual ao comparar_imagens()


def classificar(percentual):
    if percentual < 5:
        return "baixo"
    if percentual < 20:
        return "medio"
    return "alto"


def main(caminho_antes, caminho_depois):
    antes = Image.open(caminho_antes).convert("RGB")
    depois = Image.open(caminho_depois).convert("RGB")
    if antes.size != depois.size:
        sys.exit(f"tamanhos diferentes: {antes.size} vs {depois.size}")

    a = np.asarray(antes).astype(np.int16)
    b = np.asarray(depois).astype(np.int16)
    dif_media = np.abs(b - a).mean(axis=2)

    for limiar in (15, LIMIAR_MUDANCA, 35):
        pct = float((dif_media > limiar).mean() * 100)
        marca = "  <- limiar do app" if limiar == LIMIAR_MUDANCA else ""
        print(f"limiar {limiar}: {pct:.2f}% ({classificar(pct)}){marca}")
    print(f"intensidade média: {dif_media.mean():.2f}")

    mascara = dif_media > LIMIAR_MUDANCA
    mapa = np.zeros((*mascara.shape, 3), dtype=np.uint8)
    mapa[:] = [20, 45, 30]
    mapa[mascara] = [255, 90, 40]
    saida = Path("teste_hls") / "mapa_diff.png"
    Image.fromarray(mapa).save(saida)
    print("mapa salvo em", saida)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("uso: python testar_diff.py <antes.png> <depois.png>")
    for p in sys.argv[1:]:
        if not Path(p).is_file():
            sys.exit(f"arquivo não encontrado: {p}")
    main(*sys.argv[1:])