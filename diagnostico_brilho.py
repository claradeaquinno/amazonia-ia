import sys
from pathlib import Path

import numpy as np
from PIL import Image

REGIAO = (220, 340, 30, 200)  # y0, y1, x0, x1: bloco de floresta do canto sup-esq


def carregar(caminho):
    return np.asarray(Image.open(caminho).convert("RGB")).astype(np.int16)


if len(sys.argv) != 3:
    sys.exit("uso: python diagnostico_brilho.py <antes.png> <depois.png>")
for p in sys.argv[1:]:
    if not Path(p).is_file():
        sys.exit(f"arquivo não encontrado: {p}")

for rotulo, caminho in (("antes", sys.argv[1]), ("depois", sys.argv[2])):
    a = carregar(caminho)
    y0, y1, x0, x1 = REGIAO
    bloco = a[y0:y1, x0:x1].reshape(-1, 3)
    brilho = a.mean(axis=2)
    p = np.percentile(brilho, [5, 25, 50, 75]).round(0)
    print(f"{rotulo}: cena RGB médio={a.reshape(-1, 3).mean(axis=0).round(0)}  "
          f"brilho p5/25/50/75={p}")
    print(f"        bloco de floresta RGB médio={bloco.mean(axis=0).round(0)}  "
          f"brilho={bloco.mean():.0f}  G-R={(bloco[:, 1] - bloco[:, 0]).mean():.0f}")