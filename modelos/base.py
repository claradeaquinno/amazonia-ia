from typing import Protocol
import numpy as np

class ModeloRisco(Protocol):
    nome: str
    versao: str
    def treinar(self, X_tr: np.ndarray, y_tr: np.ndarray,
                X_va: np.ndarray, y_va: np.ndarray) -> None: ...
    def prever_proba(self, X: np.ndarray) -> np.ndarray: ...   # (n,)
    def explicar(self, X: np.ndarray) -> np.ndarray: ...       # (n, n_features)
    def salvar(self, caminho: str) -> None: ...
    @classmethod
    def carregar(cls, caminho: str) -> "ModeloRisco": ...