# modelos/mlp.py
import numpy as np
import torch
import torch.nn as nn
from captum.attr import IntegratedGradients

class _Rede(nn.Module):
    def __init__(self, n: int):
        super().__init__()
        self.f = nn.Sequential(
            nn.Linear(n, 64), nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(64, 32), nn.ReLU(),
            nn.Linear(32, 1),
        )
    def forward(self, x):                 # devolve logit
        return self.f(x).squeeze(-1)

class MLPRisco:
    nome, versao = "mlp", "mlp-1.0"

    def __init__(self, n_features: int):
        self.n = n_features
        self.rede = _Rede(n_features)
        self.mu = torch.zeros(n_features)
        self.sd = torch.ones(n_features)

    def _norm(self, X):
        return (torch.as_tensor(X, dtype=torch.float32) - self.mu) / self.sd

    def treinar(self, X_tr, y_tr, X_va, y_va, epocas=200, paciencia=15):
        torch.manual_seed(42)
        Xt = torch.as_tensor(X_tr, dtype=torch.float32)
        self.mu, self.sd = Xt.mean(0), Xt.std(0).clamp_min(1e-6)
        Xt, yt = self._norm(X_tr), torch.as_tensor(y_tr, dtype=torch.float32)
        Xv, yv = self._norm(X_va), torch.as_tensor(y_va, dtype=torch.float32)

        pos_w = torch.tensor((yt == 0).sum() / (yt == 1).sum().clamp_min(1))
        perda = nn.BCEWithLogitsLoss(pos_weight=pos_w)
        opt = torch.optim.AdamW(self.rede.parameters(), lr=1e-3, weight_decay=1e-4)

        melhor, sem_melhora, estado = float("inf"), 0, None
        for _ in range(epocas):
            self.rede.train()
            for i in torch.randperm(len(Xt)).split(1024):      # minibatch: memória constante
                opt.zero_grad()
                perda(self.rede(Xt[i]), yt[i]).backward()
                opt.step()
            self.rede.eval()
            with torch.no_grad():
                v = perda(self.rede(Xv), yv).item()
            if v < melhor:
                melhor, sem_melhora = v, 0
                estado = {k: t.clone() for k, t in self.rede.state_dict().items()}
            elif (sem_melhora := sem_melhora + 1) >= paciencia:
                break
        self.rede.load_state_dict(estado)

    @torch.no_grad()
    def prever_proba(self, X):
        self.rede.eval()
        return torch.sigmoid(self.rede(self._norm(X))).numpy()

    def explicar(self, X):
        self.rede.eval()
        x = self._norm(X).requires_grad_(True)
        ig = IntegratedGradients(self.rede)
        return ig.attribute(x, baselines=torch.zeros_like(x), n_steps=50).detach().numpy()

    def salvar(self, caminho):
        torch.save({"state": self.rede.state_dict(), "mu": self.mu,
                    "sd": self.sd, "n": self.n}, caminho)

    @classmethod
    def carregar(cls, caminho):
        ck = torch.load(caminho, map_location="cpu", weights_only=True)  # ver segurança
        m = cls(ck["n"]); m.rede.load_state_dict(ck["state"])
        m.mu, m.sd = ck["mu"], ck["sd"]; m.rede.eval()
        return m