"""Salva os pesos dos MLPs de GARIMPO (PA) e QUEIMADA (RO), como ja foi feito para o desmatamento (RO).
Retreina com a configuracao congelada (mesmas sementes) e confere com os scores de teste ja salvos.
Saida: modelos/mlp_<evento>/ (mlp_semente<s>.pt, scaler.npz, meta.json, pesos_legiveis.json)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.stats import spearmanr
from sklearn.preprocessing import StandardScaler

import rede_mlp
from baseline_queimada import MAPA
from baselines import preparar
from divisao import particionar
from features import FEATURES

CONFIGS = {
    "garimpo_pa": dict(dataset="dados/dataset_garimpo_pa.parquet", renomear=None, epocas=25,
                       scores="dados/scores_garimpo_teste.parquet",
                       alvo="mineracao >= 0,10 km2 nos 6 meses seguintes (treinado e testado no PA)"),
    "queimada_ro": dict(dataset="dados/dataset_queimada_ro.parquet", renomear=MAPA, epocas=60,
                        scores="dados/scores_queimada_teste.parquet",
                        alvo="cicatriz de queimada >= 0,10 km2 nos 6 meses seguintes (RO); criterios de aceite nao atendidos"),
}


def salvar(nome, cfg):
    rede_mlp.EPOCAS = cfg["epocas"]
    saida = Path("modelos") / f"mlp_{nome}"
    saida.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(cfg["dataset"])
    if cfg["renomear"]:
        df = df.rename(columns=cfg["renomear"])
    df["particao"] = particionar(df["mes_ref"])
    tr, va, te = (df[df["particao"] == n] for n in ("treino", "val", "teste"))
    te = te.reset_index(drop=True)
    del df
    esc = StandardScaler().fit(preparar(tr))
    tensor = lambda b: torch.tensor(esc.transform(preparar(b)), dtype=torch.float32)
    Xtr, Xva, Xte = tensor(tr), tensor(va), tensor(te)
    ytr = torch.tensor(tr["alvo"].to_numpy(), dtype=torch.float32)
    yva = va["alvo"].to_numpy()

    legivel, preds = {}, []
    for s in rede_mlp.SEMENTES:
        modelo, ap, ep = rede_mlp.treinar(s, Xtr, ytr, Xva, yva)
        torch.save(modelo.state_dict(), saida / f"mlp_semente{s}.pt")
        legivel[f"semente{s}"] = {k: v.tolist() for k, v in modelo.state_dict().items()}
        preds.append(rede_mlp.prever(modelo, Xte))
        print(f"[{nome}] semente {s}: melhor epoca {ep}, PR-AUC val {ap:.3f}", flush=True)

    np.savez(saida / "scaler.npz", media=esc.mean_, desvio=esc.scale_)
    meta = {"evento": nome, "features": FEATURES, "colunas_log1p": [c for c in FEATURES if "area" in c],
            "arquitetura": "13 -> 64 -> 32 -> 1 (ReLU, dropout 0,1; saida em logit, aplicar sigmoid)",
            "parametros_por_semente": 3009, "sementes": rede_mlp.SEMENTES, "epocas_max": cfg["epocas"],
            "alvo": cfg["alvo"], "grade": "albers-nacional-5km-v1",
            "treino": "mes_ref ate 2021-12 (particao 'treino')"}
    (saida / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    (saida / "pesos_legiveis.json").write_text(json.dumps(legivel))

    sc = pd.read_parquet(cfg["scores"], columns=["celula_id", "mes_ref", "mlp"])
    novo = te[["celula_id", "mes_ref"]].assign(novo=np.mean(preds, axis=0))
    m = novo.merge(sc, on=["celula_id", "mes_ref"], how="inner", validate="one_to_one")
    assert len(m) == len(te), "linhas do teste nao batem com o arquivo de scores"
    dif = (m["novo"] - m["mlp"]).abs()
    print(f"[{nome}] conferencia no teste ({len(m):,} linhas): diferenca max {dif.max():.2e}, "
          f"media {dif.mean():.2e}, Spearman {spearmanr(m['novo'], m['mlp'])[0]:.6f}", flush=True)
    print(f"[{nome}] salvo em {saida}/", flush=True)


if __name__ == "__main__":
    for nome in (sys.argv[1:] or list(CONFIGS)):
        salvar(nome, CONFIGS[nome])
