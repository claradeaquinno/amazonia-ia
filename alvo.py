# alvo.py
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from grade import VERSAO_GRADE, bbox_estado, filtrar_estado, gerar_grade

UF = sys.argv[1].upper() if len(sys.argv) > 1 else "RO"
HORIZONTE = 6
ULTIMO_MES = pd.Timestamp("2026-09-01")      # último mês com alvo confiável
LIMIARES = [0.01, 0.05, 0.1, 0.25, 0.5, 1.0]  # km² nos 6 meses seguintes


def carregar_celulas(uf: str) -> pd.DataFrame:
    p = Path(f"dados/celulas_{uf.lower()}_{VERSAO_GRADE}.csv")
    if not p.exists():
        filtrar_estado(gerar_grade(bbox_estado(uf)), uf=uf).to_csv(p, index=False)
    return pd.read_csv(p)


meta = json.loads(Path(f"dados/rotulos_{UF.lower()}.meta.json").read_text())
if meta["versao_grade"] != VERSAO_GRADE or meta["uf"] != UF:
    sys.exit(f"rótulos de outra grade ({meta['versao_grade']}) ou estado ({meta['uf']}): "
             "rode rotulos.py de novo")

cel = carregar_celulas(UF)
if meta["n_celulas"] != len(cel):
    sys.exit(f"número de células difere: rótulos {meta['n_celulas']} x grade {len(cel)}")

rot = pd.read_csv(f"dados/rotulos_{UF.lower()}.csv", parse_dates=["mes"])
ic = pd.Series(np.arange(len(cel)), index=cel["celula_id"])
if not rot["celula_id"].isin(ic.index).all():
    sys.exit("há células nos rótulos que não existem na grade atual")

meses = pd.date_range(rot["mes"].min(), rot["mes"].max(), freq="MS")
im = pd.Series(np.arange(len(meses)), index=meses)
a = np.zeros((len(cel), len(meses)), dtype=np.float32)
a[ic.loc[rot["celula_id"]].to_numpy(), im.loc[rot["mes"]].to_numpy()] = rot["area_km2"].to_numpy(np.float32)

cs = np.concatenate([np.zeros((a.shape[0], 1), np.float32), np.cumsum(a, axis=1)], axis=1)
ts = np.arange(11, meses.get_loc(ULTIMO_MES) - HORIZONTE + 1)   # exige 12 meses de passado
fut = cs[:, ts + HORIZONTE + 1] - cs[:, ts + 1]    # meses t+1 .. t+6
pas = cs[:, ts + 1] - cs[:, ts - 11]               # meses t-11 .. t
anos = meses[ts].year.to_numpy()

print("estado:", UF, "| células:", len(cel), "| meses:", len(meses), "| amostras:", fut.size)
print("mês de referência:", meses[ts[0]].date(), "a", meses[ts[-1]].date())

base = pas > 0
linhas = []
for lim in LIMIARES:
    y = fut > lim
    tp = int((y & base).sum())
    linhas.append({
        "limiar_km2": lim,
        "positivos": int(y.sum()),
        "taxa_%": round(100 * y.mean(), 2),
        "persist_precisao_%": round(100 * tp / max(int(base.sum()), 1), 1),
        "persist_recall_%": round(100 * tp / max(int(y.sum()), 1), 1),
    })
print(pd.DataFrame(linhas).to_string(index=False))

y = fut > 0.1
por_ano = pd.Series(y.mean(axis=0)).groupby(anos).mean().mul(100).round(2)
print("taxa de positivos por ano (limiar 0,1 km²):")
print(por_ano.to_string())