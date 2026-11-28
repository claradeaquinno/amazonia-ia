"""MLP (PyTorch) sobre df[FEATURES]: mesma divisao e mesmas metricas de baselines.py."""
import copy

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import StandardScaler
from torch import nn

from baselines import DATASET, avaliar, preparar
from divisao import particionar

SEMENTES = [0, 1, 2, 3, 4]
EPOCAS = 60
PACIENCIA = 8
LOTE = 4096
LR = 1e-3
METRICAS = ["pr_auc", "lift", "roc_auc", "prec_top5_pct", "rec_top5_pct"]


def criar_modelo(n_entrada):
    return nn.Sequential(
        nn.Linear(n_entrada, 64), nn.ReLU(), nn.Dropout(0.1),
        nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.1),
        nn.Linear(32, 1),
    )


@torch.no_grad()
def prever(modelo, X, lote=65536):
    modelo.eval()
    saidas = [torch.sigmoid(modelo(X[i:i + lote])).squeeze(1) for i in range(0, len(X), lote)]
    return torch.cat(saidas).numpy()


def treinar(semente, Xtr, ytr, Xva, yva):
    torch.manual_seed(semente)
    gerador = torch.Generator().manual_seed(semente)
    modelo = criar_modelo(Xtr.shape[1])
    otimizador = torch.optim.Adam(modelo.parameters(), lr=LR, weight_decay=1e-5)
    perda = nn.BCEWithLogitsLoss()
    melhor, melhor_ep, estado, sem_melhora = -1.0, 0, None, 0
    for ep in range(1, EPOCAS + 1):
        modelo.train()
        ordem = torch.randperm(len(Xtr), generator=gerador)
        for i in range(0, len(ordem), LOTE):
            idx = ordem[i:i + LOTE]
            otimizador.zero_grad()
            perda(modelo(Xtr[idx]).squeeze(1), ytr[idx]).backward()
            otimizador.step()
        ap = average_precision_score(yva, prever(modelo, Xva))  # so a validacao decide
        if ap > melhor:
            melhor, melhor_ep, sem_melhora = ap, ep, 0
            estado = copy.deepcopy(modelo.state_dict())
        else:
            sem_melhora += 1
            if sem_melhora >= PACIENCIA:
                break
    modelo.load_state_dict(estado)
    return modelo, melhor, melhor_ep


def main():
    df = pd.read_parquet(DATASET)
    df["particao"] = particionar(df["mes_ref"])
    tr, va, te = (df[df["particao"] == n] for n in ("treino", "val", "teste"))

    esc = StandardScaler().fit(preparar(tr))  # media e desvio so do treino

    def tensor(b):
        return torch.tensor(esc.transform(preparar(b)), dtype=torch.float32)

    Xtr, Xva, Xte = tensor(tr), tensor(va), tensor(te)
    ytr = torch.tensor(tr["alvo"].to_numpy(), dtype=torch.float32)
    yva, yte = va["alvo"].to_numpy(), te["alvo"].to_numpy()

    scores_va, scores_te, ind = [], [], []
    for s in SEMENTES:
        modelo, ap_val, ep = treinar(s, Xtr, ytr, Xva, yva)
        sv, st = prever(modelo, Xva), prever(modelo, Xte)
        scores_va.append(sv)
        scores_te.append(st)
        avaliar(f"mlp_s{s}", "val", va, sv, ind)
        avaliar(f"mlp_s{s}", "teste", te, st, ind)
        print(f"semente {s}: melhor epoca {ep}, PR-AUC val {ap_val:.3f}")

    print("\nMLP: media e desvio entre as 5 sementes")
    print(pd.DataFrame(ind).groupby("bloco")[METRICAS].agg(["mean", "std"]).round(3).to_string())

    pv, pt = np.mean(scores_va, axis=0), np.mean(scores_te, axis=0)
    linhas = []
    avaliar("mlp_ensemble", "val", va, pv, linhas)
    avaliar("mlp_ensemble", "teste", te, pt, linhas)
    print("\nEnsemble das 5 sementes")
    print(pd.DataFrame(linhas).to_string(index=False))
    print(f"\nprob. media prevista x taxa real | val: {pv.mean():.3f} x {yva.mean():.3f}"
          f" | teste: {pt.mean():.3f} x {yte.mean():.3f}")


if __name__ == "__main__":
    main()