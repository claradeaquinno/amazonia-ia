"""Retreina o MLP do desmatamento (RO) com as 5 sementes de rede_mlp.py e SALVA os pesos.
Mesma divisao, mesmo scaler (so treino) e mesmas 13 features; confere com scores_ro.parquet.
Bit a bit nao e garantido (threads); a conferencia mostra a diferenca real.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.stats import spearmanr
from sklearn.preprocessing import StandardScaler

from baselines import DATASET, preparar
from divisao import particionar
from features import FEATURES
from rede_mlp import SEMENTES, prever, treinar

SAIDA = Path("modelos/mlp_desmatamento_ro")


def main():
    SAIDA.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(DATASET)
    df["particao"] = particionar(df["mes_ref"])
    tr, va, te = (df[df["particao"] == n] for n in ("treino", "val", "teste"))

    esc = StandardScaler().fit(preparar(tr))

    def tensor(b):
        return torch.tensor(esc.transform(preparar(b)), dtype=torch.float32)

    Xtr, Xva, Xte = tensor(tr), tensor(va), tensor(te)
    ytr = torch.tensor(tr["alvo"].to_numpy(), dtype=torch.float32)
    yva = va["alvo"].to_numpy()

    legivel, scores_te = {}, []
    for s in SEMENTES:
        modelo, ap, ep = treinar(s, Xtr, ytr, Xva, yva)
        n_par = sum(p.numel() for p in modelo.parameters())
        torch.save(modelo.state_dict(), SAIDA / f"mlp_semente{s}.pt")
        legivel[f"semente{s}"] = {k: v.tolist() for k, v in modelo.state_dict().items()}
        scores_te.append(prever(modelo, Xte))
        print(f"semente {s}: melhor epoca {ep}, PR-AUC val {ap:.3f}, parametros {n_par}", flush=True)

    np.savez(SAIDA / "scaler.npz", media=esc.mean_, desvio=esc.scale_)
    meta = {"features": FEATURES, "colunas_log1p": [c for c in FEATURES if "area" in c],
            "arquitetura": "13 -> 64 -> 32 -> 1 (ReLU, dropout 0,1; saida em logit, aplicar sigmoid)",
            "sementes": SEMENTES, "alvo": "area desmatada >= 0,10 km2 nos 6 meses seguintes",
            "grade": "albers-nacional-5km-v1", "treino": "mes_ref ate 2021-12 (particao 'treino')"}
    (SAIDA / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    (SAIDA / "pesos_legiveis.json").write_text(json.dumps(legivel))

    # conferencia: media das 5 sementes no teste x coluna 'mlp' de scores_ro.parquet
    sc = pd.read_parquet("dados/scores_ro.parquet", columns=["celula_id", "mes_ref", "particao", "mlp"])
    sc = sc[sc["particao"] == "teste"]
    novo = te[["celula_id", "mes_ref"]].assign(novo=np.mean(scores_te, axis=0))
    m = novo.merge(sc, on=["celula_id", "mes_ref"], how="inner", validate="one_to_one")
    assert len(m) == len(te), "linhas do teste nao batem com scores_ro.parquet"
    dif = (m["novo"] - m["mlp"]).abs()
    print(f"\nconferencia no teste ({len(m):,} linhas): diferenca max {dif.max():.2e}, "
          f"media {dif.mean():.2e}, Spearman {spearmanr(m['novo'], m['mlp'])[0]:.6f}")
    print(f"salvo em {SAIDA}/ (5 .pt, scaler.npz, meta.json, pesos_legiveis.json)")


if __name__ == "__main__":
    main()
