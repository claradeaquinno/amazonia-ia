# modelos/treino.py (trecho)
from sklearn.metrics import average_precision_score, brier_score_loss

def comparar(modelos, X_tr, y_tr, X_va, y_va, X_te, y_te):
    linhas = []
    for m in modelos:
        m.treinar(X_tr, y_tr, X_va, y_va)
        p = m.prever_proba(X_te)
        linhas.append({"modelo": m.nome, "versao": m.versao,
                       "pr_auc": average_precision_score(y_te, p),
                       "brier": brier_score_loss(y_te, p)})   # calibração
    return linhas