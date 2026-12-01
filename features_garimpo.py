"""Features do garimpo (MINERACAO) no PA: as mesmas 13 do desmatamento (mesmos nomes), calculadas
sobre o historico de mineracao. Cada feature do mes j usa so meses <= j.
Grava dados/dataset_garimpo_pa.parquet (area_futura_km2 NAO e feature: so para o recall por area)."""
from pathlib import Path

import numpy as np
import pandas as pd

from divisao import particionar
from features import ANEL1, ANEL2, JANELA, f32, soma_vizinhos, verificar_grade
from montar_alvo import PRIMEIRO_REF, ULTIMO_REF

D = Path("dados")
CELULAS = D / "celulas_pa_albers-nacional-5km-v1.csv"
ROTULOS = D / "rotulos_garimpo_pa.csv"
ALVO = D / "alvo_garimpo_pa.parquet"
SAIDA = D / "dataset_garimpo_pa.parquet"


def main():
    cel = pd.read_csv(CELULAS)
    verificar_grade(cel)
    ids = np.sort(cel["celula_id"].unique())
    rot = pd.read_csv(ROTULOS)
    rot["mes"] = pd.to_datetime(rot["mes"]).dt.to_period("M")
    assert np.setdiff1d(rot["celula_id"].unique(), ids).size == 0, "celula do rotulo fora da grade"
    primeiro = rot["mes"].min()
    n_mes = (ULTIMO_REF - primeiro).n + 1
    pos_cel = np.searchsorted(ids, rot["celula_id"].to_numpy())
    pos_mes = ((rot["mes"].dt.year - primeiro.year) * 12 + (rot["mes"].dt.month - primeiro.month)).to_numpy()
    ok = pos_mes < n_mes
    Q = np.zeros((len(ids), n_mes))
    np.add.at(Q, (pos_cel[ok], pos_mes[ok]), rot["area_km2"].to_numpy()[ok])

    refs = pd.period_range(PRIMEIRO_REF, ULTIMO_REF, freq="M")
    j = np.array([(r - primeiro).n for r in refs])
    assert j.min() >= JANELA - 1, "historico insuficiente"
    n_cel, n_ref = len(ids), len(refs)

    B = Q > 0
    Cz = np.concatenate([np.zeros((n_cel, 1)), np.cumsum(Q, axis=1)], axis=1)
    Cn = np.concatenate([np.zeros((n_cel, 1), dtype=np.int16), np.cumsum(B, axis=1, dtype=np.int16)], axis=1)

    def janela(C, w):
        return np.clip(C[:, j + 1] - C[:, j + 1 - w], 0, None)

    desde = np.full((n_cel, n_ref), JANELA, dtype=np.int8)
    for k in range(JANELA - 1, -1, -1):
        desde[B[:, j - k]] = k
    W3, W6, W12 = (janela(Cz, w) for w in (3, 6, 12))
    nviz = soma_vizinhos(ids, np.ones((n_cel, 1), dtype=np.int8), ANEL1)
    V6 = soma_vizinhos(ids, W6, ANEL1)
    assert abs(V6.sum() - (W6 * nviz).sum()) < 1e-6, "vizinhanca assimetrica"

    mes = refs.month.to_numpy()
    cols = {
        "area_1m": f32(Q[:, j]), "area_3m": f32(W3), "area_6m": f32(W6), "area_12m": f32(W12),
        "meses_com_alerta_12m": janela(Cn, 12).astype("int8").ravel(),
        "meses_desde_ultimo": desde.ravel(),
        "mes_sen": np.tile(np.sin(2 * np.pi * mes / 12), n_cel).astype("float32"),
        "mes_cos": np.tile(np.cos(2 * np.pi * mes / 12), n_cel).astype("float32"),
        "viz1_area_6m": f32(V6),
        "viz1_area_12m": f32(soma_vizinhos(ids, W12, ANEL1)),
        "viz1_celulas_ativas_12m": soma_vizinhos(ids, (W12 > 0).astype(np.int8), ANEL1).ravel(),
        "viz2_area_12m": f32(soma_vizinhos(ids, W12, ANEL2)),
        "n_vizinhos": np.repeat(nviz, n_ref, axis=1).ravel(),
    }
    alvo = pd.read_parquet(ALVO, columns=["celula_id", "mes_ref", "alvo", "area_futura_km2"])
    assert np.array_equal(alvo["celula_id"].to_numpy(), np.repeat(ids, n_ref)), "ordem das celulas"
    assert np.array_equal(alvo["mes_ref"].to_numpy(), np.tile(refs.to_timestamp().values, n_cel)), "ordem dos meses"
    df = pd.concat([alvo, pd.DataFrame(cols)], axis=1)
    df.to_parquet(SAIDA, index=False)

    tot = rot.loc[(rot["mes"] >= PRIMEIRO_REF) & (rot["mes"] <= ULTIMO_REF), "area_km2"].sum()
    print(f"linhas: {len(df):,} | area_1m somada {df['area_1m'].to_numpy().sum(dtype=np.float64):.1f} km2 "
          f"| rotulos no mesmo periodo {tot:.1f} km2")
    part = particionar(df["mes_ref"])
    tr, va = df[part == "treino"], df[part == "val"]
    for nome, d in (("treino", tr), ("val", va)):
        pos = d["alvo"] == 1
        print(f"{nome}: linhas com mineracao nos 12m anteriores {100 * (d['area_12m'] > 0).mean():.2f}% "
              f"| positivos nessas linhas {100 * (d.loc[pos, 'area_12m'] > 0).mean():.1f}% "
              f"(teto do recall da persistencia) | taxa de positivos nelas "
              f"{100 * d.loc[d['area_12m'] > 0, 'alvo'].mean():.2f}% contra {100 * d.loc[d['area_12m'] == 0, 'alvo'].mean():.3f}% nas demais")


if __name__ == "__main__":
    main()
