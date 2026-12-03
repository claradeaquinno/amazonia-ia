"""Retreina os LightGBM dos 3 eventos com a configuracao congelada e SALVA os modelos em modelos/lgbm_<evento>/.
Confere com a coluna 'lightgbm' dos scores de teste ja salvos."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, early_stopping
from scipy.stats import spearmanr

from baseline_queimada import MAPA
from divisao import particionar
from features import FEATURES

CONFIGS = {
    "desmatamento_ro": dict(dataset="dados/dataset_ro.parquet", renomear=None, scores="dados/scores_ro.parquet"),
    "garimpo_pa": dict(dataset="dados/dataset_garimpo_pa.parquet", renomear=None, scores="dados/scores_garimpo_teste.parquet"),
    "queimada_ro": dict(dataset="dados/dataset_queimada_ro.parquet", renomear=MAPA, scores="dados/scores_queimada_teste.parquet"),
}


def salvar(nome, cfg):
    df = pd.read_parquet(cfg["dataset"])
    if cfg["renomear"]:
        df = df.rename(columns=cfg["renomear"])
    df["particao"] = particionar(df["mes_ref"])
    tr, va, te = (df[df["particao"] == n] for n in ("treino", "val", "teste"))
    te = te.reset_index(drop=True)
    del df
    gbm = LGBMClassifier(
        n_estimators=1000, learning_rate=0.05, num_leaves=31, min_child_samples=100,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        metric="average_precision", random_state=0, n_jobs=-1, verbose=-1)
    gbm.fit(tr[FEATURES], tr["alvo"], eval_set=[(va[FEATURES], va["alvo"])],
            callbacks=[early_stopping(50, verbose=False)])
    pasta = Path("modelos") / f"lgbm_{nome}"
    pasta.mkdir(parents=True, exist_ok=True)
    gbm.booster_.save_model(str(pasta / "model.txt"), num_iteration=gbm.best_iteration_)
    (pasta / "meta.json").write_text(json.dumps({
        "evento": nome, "features": FEATURES, "melhor_iteracao": int(gbm.best_iteration_),
        "parametros": gbm.get_params(), "treino": "mes_ref ate 2021-12 (particao 'treino')"},
        indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    sc = pd.read_parquet(cfg["scores"], columns=["celula_id", "mes_ref", "lightgbm"])
    novo = te[["celula_id", "mes_ref"]].assign(novo=gbm.predict_proba(te[FEATURES])[:, 1])
    m = novo.merge(sc, on=["celula_id", "mes_ref"], how="inner", validate="one_to_one")
    assert len(m) == len(te), "linhas do teste nao batem com o arquivo de scores"
    dif = (m["novo"] - m["lightgbm"]).abs()
    print(f"[{nome}] melhor iteracao {gbm.best_iteration_} | conferencia no teste ({len(m):,} linhas): "
          f"diferenca max {dif.max():.2e}, media {dif.mean():.2e}, Spearman {spearmanr(m['novo'], m['lightgbm'])[0]:.6f}",
          flush=True)


if __name__ == "__main__":
    for nome in (sys.argv[1:] or list(CONFIGS)):
        salvar(nome, CONFIGS[nome])
