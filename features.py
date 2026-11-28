"""Features por (celula, mes de referencia): historico proprio, vizinhanca,
sazonalidade e classes DETER fora do alvo (queimada, degradacao, corte seletivo).

Cada feature do mes de referencia j usa apenas meses <= j: as matrizes nem
contem meses posteriores a ULTIMO_REF. ONI entra depois.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from divisao import particionar
from grade import EXTENSAO_M, TAM_M
from montar_alvo import CELULAS, PRIMEIRO_REF, ROTULOS, ULTIMO_REF

ALVO = Path("dados/alvo_ro.parquet")
CLASSES_CSV = Path("dados/classes_ro.csv")
SAIDA = Path("dados/dataset_ro.parquet")
JANELA = 12
NCOLS = int(EXTENSAO_M // TAM_M)  # mesmo nx de grade.py / rotulos.py (1600)
ANEL1 = [dr * NCOLS + dc for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr, dc) != (0, 0)]
ANEL2 = [dr * NCOLS + dc for dr in range(-2, 3) for dc in range(-2, 3)
         if max(abs(dr), abs(dc)) == 2]
GRUPOS = ["queimada", "degradacao", "corte_seletivo"]
FEATURES_CLASSES = [f"{g}_{s}" for g in GRUPOS for s in ("area_12m", "viz1_area_12m")]
FEATURES = [  # conjunto do alvo de desmatamento (v2)
    "area_1m", "area_3m", "area_6m", "area_12m",
    "meses_com_alerta_12m", "meses_desde_ultimo", "mes_sen", "mes_cos",
    "viz1_area_6m", "viz1_area_12m", "viz1_celulas_ativas_12m", "viz2_area_12m",
    "n_vizinhos",
]
COLUNAS = FEATURES + FEATURES_CLASSES  # tudo que vai para o dataset


def para_matriz(tab, ids, primeiro, n_mes):
    """Matriz celulas x meses (km2) a partir de uma tabela esparsa (celula_id, mes, area_km2)."""
    pos_cel = np.searchsorted(ids, tab["celula_id"].to_numpy())
    pos_mes = ((tab["mes"].dt.year - primeiro.year) * 12
               + (tab["mes"].dt.month - primeiro.month)).to_numpy()
    ok = (pos_mes >= 0) & (pos_mes < n_mes)  # nada depois de ULTIMO_REF entra nas features
    M = np.zeros((len(ids), n_mes))
    np.add.at(M, (pos_cel[ok], pos_mes[ok]), tab["area_km2"].to_numpy()[ok])
    return M


def montar_matrizes():
    """Matriz do alvo (A) e uma matriz por grupo de classes (M[g]), celulas x meses ate ULTIMO_REF."""
    cel = pd.read_csv(CELULAS)
    ids = np.sort(cel["celula_id"].unique())
    rot = pd.read_csv(ROTULOS)
    rot["mes"] = pd.to_datetime(rot["mes"]).dt.to_period("M")
    assert np.isin(rot["celula_id"], ids).all(), "celula_id fora da grade"
    primeiro = rot["mes"].min()
    n_mes = (ULTIMO_REF - primeiro).n + 1
    A = para_matriz(rot, ids, primeiro, n_mes)

    v_rot = json.loads(ROTULOS.with_suffix(".meta.json").read_text())["versao_grade"]
    v_cls = json.loads(CLASSES_CSV.with_suffix(".meta.json").read_text())["versao_grade"]
    assert v_rot == v_cls, f"grades diferentes: rotulos {v_rot} x classes {v_cls}"
    cls = pd.read_csv(CLASSES_CSV)
    assert np.isin(cls["celula_id"], ids).all(), "celula_id das classes fora da grade"
    cls["mes"] = pd.to_datetime(cls["mes"])
    M = {g: para_matriz(cls[cls["grupo"] == g], ids, primeiro, n_mes) for g in GRUPOS}
    return ids, primeiro, A, rot, cel, M


def verificar_grade(cel):
    """id+1 deve ser a celula a leste e id+NCOLS a celula ao norte (~5 km)."""
    c = cel.drop_duplicates("celula_id").set_index("celula_id").sort_index()
    ids = c.index.to_numpy()
    lon, lat = c["lon_c"].to_numpy(), c["lat_c"].to_numpy()
    for passo, eixo, outro, nome in [(1, lon, lat, "leste"), (NCOLS, lat, lon, "norte")]:
        pos = np.searchsorted(ids, ids + passo)
        pos[pos == len(ids)] = len(ids) - 1
        ok = ids[pos] == ids + passo
        d_eixo = eixo[pos[ok]] - eixo[ok]
        d_outro = outro[pos[ok]] - outro[ok]
        bom = (d_eixo > 0.040) & (d_eixo < 0.056) & (np.abs(d_outro) < 0.010)
        print(f"grade {nome}: {bom.sum()}/{ok.sum()} pares coerentes")
        assert ok.sum() > 0 and bom.mean() > 0.99, f"NCOLS={NCOLS} nao bate com a geometria ({nome})"


def soma_vizinhos(ids, W, offsets):
    """Para cada celula, soma W (celulas x colunas) nas celulas a esses offsets
    de id que existem na grade; vizinhas ausentes (fora de RO) contam 0."""
    out = np.zeros_like(W)
    for off in offsets:
        alvo = ids + off
        pos = np.searchsorted(ids, alvo)
        pos[pos == len(ids)] = len(ids) - 1
        ok = ids[pos] == alvo
        out[ok] += W[pos[ok]]
    return out


def f32(M):
    return M.astype("float32").ravel()


def main():
    ids, primeiro, A, rot, cel, M = montar_matrizes()
    verificar_grade(cel)
    refs = pd.period_range(PRIMEIRO_REF, ULTIMO_REF, freq="M")
    j = np.array([(r - primeiro).n for r in refs])
    assert j.min() >= JANELA - 1, "historico insuficiente para a janela de 12 meses"
    n_cel, n_ref = len(ids), len(refs)

    B = A > 0
    Cz_area = np.concatenate([np.zeros((n_cel, 1)), np.cumsum(A, axis=1)], axis=1)
    Cz_cnt = np.concatenate(
        [np.zeros((n_cel, 1), dtype=np.int16), np.cumsum(B, axis=1, dtype=np.int16)], axis=1)

    def janela(Cz, w):  # soma dos meses j-w+1 .. j
        return np.clip(Cz[:, j + 1] - Cz[:, j + 1 - w], 0, None)

    desde = np.full((n_cel, n_ref), JANELA, dtype=np.int8)
    for k in range(JANELA - 1, -1, -1):  # do mais antigo ao mais recente
        desde[B[:, j - k]] = k

    W3, W6, W12 = (janela(Cz_area, w) for w in (3, 6, 12))
    ativa12 = (W12 > 0).astype(np.int8)
    nviz = soma_vizinhos(ids, np.ones((n_cel, 1), dtype=np.int8), ANEL1)  # (n_cel, 1)
    V6 = soma_vizinhos(ids, W6, ANEL1)
    # adjacencia simetrica: soma das somas vizinhas = soma de W * n_vizinhos
    dif = abs(V6.sum() - (W6 * nviz).sum())
    assert dif < 1e-6, f"vizinhanca assimetrica: {dif}"
    print(f"simetria da vizinhanca: diff = {dif:.2e}")

    mes = refs.month.to_numpy()
    cols = {
        "area_1m": f32(A[:, j]),
        "area_3m": f32(W3),
        "area_6m": f32(W6),
        "area_12m": f32(W12),
        "meses_com_alerta_12m": janela(Cz_cnt, 12).astype("int8").ravel(),
        "meses_desde_ultimo": desde.ravel(),
        "mes_sen": np.tile(np.sin(2 * np.pi * mes / 12), n_cel).astype("float32"),
        "mes_cos": np.tile(np.cos(2 * np.pi * mes / 12), n_cel).astype("float32"),
        "viz1_area_6m": f32(V6),
        "viz1_area_12m": f32(soma_vizinhos(ids, W12, ANEL1)),
        "viz1_celulas_ativas_12m": soma_vizinhos(ids, ativa12, ANEL1).ravel(),
        "viz2_area_12m": f32(soma_vizinhos(ids, W12, ANEL2)),
        "n_vizinhos": np.repeat(nviz, n_ref, axis=1).ravel(),
    }
    for g in GRUPOS:  # classes fora do alvo: area em 12 meses, na celula e nas 8 vizinhas
        Cz_g = np.concatenate([np.zeros((n_cel, 1)), np.cumsum(M[g], axis=1)], axis=1)
        W12g = janela(Cz_g, 12)
        cols[f"{g}_area_12m"] = f32(W12g)
        cols[f"{g}_viz1_area_12m"] = f32(soma_vizinhos(ids, W12g, ANEL1))

    # area_futura_km2 fica de fora de proposito: e derivada do alvo.
    alvo = pd.read_parquet(ALVO, columns=["celula_id", "mes_ref", "alvo"])
    assert np.array_equal(alvo["celula_id"].to_numpy(), np.repeat(ids, n_ref)), "ordem das celulas"
    assert np.array_equal(alvo["mes_ref"].to_numpy(),
                          np.tile(refs.to_timestamp().values, n_cel)), "ordem dos meses"
    df = pd.concat([alvo, pd.DataFrame(cols)[COLUNAS]], axis=1)
    df.to_parquet(SAIDA, index=False)

    print(f"linhas: {len(df):,} | features: {len(FEATURES)}")
    soma = df["area_1m"].to_numpy().sum(dtype=np.float64)
    total = rot.loc[(rot["mes"] >= PRIMEIRO_REF) & (rot["mes"] <= ULTIMO_REF), "area_km2"].sum()
    print(f"area_1m somada: {soma:.1f} km2 | rotulos no mesmo periodo: {total:.1f} km2")

    part = particionar(df["mes_ref"])
    print("novas features, treino x teste: % de linhas > 0 | maximo")
    for c in FEATURES_CLASSES:
        partes = []
        for bloco in ("treino", "teste"):
            v = df.loc[part == bloco, c]
            partes.append(f"{100 * (v > 0).mean():5.1f}% | max {v.max():5.2f}")
        print(f"{c:<28}" + "   x   ".join(partes))


if __name__ == "__main__":
    main()