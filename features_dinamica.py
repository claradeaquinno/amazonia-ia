"""Features dinamicas candidatas (etapa 1c): janela de 24 meses, recencia e vizinhanca.

Gera dados/dinamica_ro.parquet (celula_id, mes_ref + colunas novas) na mesma ordem do
dataset. NAO altera features.py nem dataset_ro.parquet. Cada feature do mes j usa so
meses <= j. Antes de jul/2018 a janela de 24 meses e parcial (o historico comeca em
ago/2016), entao nesses meses ela cobre menos de 24 meses.
"""
import numpy as np
import pandas as pd

from features import ANEL1, ANEL2, SAIDA as DATASET_RO, f32, montar_matrizes, soma_vizinhos
from montar_alvo import PRIMEIRO_REF, ULTIMO_REF

SAIDA = "dados/dinamica_ro.parquet"
JAN = 24
DINAMICA = [
    "area_24m", "meses_com_alerta_24m", "meses_desde_ultimo_24",
    "viz1_desde_ultimo_24", "viz1_area_24m", "viz1_celulas_ativas_24m", "viz2_area_24m",
]


def janela(Cz, j, w):
    """Soma dos meses j-w+1 .. j (cortada no inicio do historico), a partir do acumulado Cz."""
    lo = np.maximum(j + 1 - w, 0)
    return np.clip(Cz[:, j + 1] - Cz[:, lo], 0, None)


def desde_ultimo(B, j, cap):
    """Meses desde o ultimo True de B (celulas x meses) ate o mes j; `cap` se nao houver."""
    out = np.full((B.shape[0], len(j)), cap, dtype=np.int8)
    for k in range(cap - 1, -1, -1):  # do mais antigo ao mais recente
        ok = (j - k) >= 0
        hit = np.zeros(out.shape, dtype=bool)
        hit[:, ok] = B[:, (j - k)[ok]]
        out[hit] = k
    return out


def main():
    ids, primeiro, A, _, _, _ = montar_matrizes()
    refs = pd.period_range(PRIMEIRO_REF, ULTIMO_REF, freq="M")
    j = np.array([(r - primeiro).n for r in refs])
    n_cel, n_ref = len(ids), len(refs)

    B = A > 0
    Cz_area = np.concatenate([np.zeros((n_cel, 1)), np.cumsum(A, axis=1)], axis=1)
    Cz_cnt = np.concatenate(
        [np.zeros((n_cel, 1), dtype=np.int16), np.cumsum(B, axis=1, dtype=np.int16)], axis=1)

    # Checagem: as mesmas contas, com janela de 12 meses, precisam reproduzir o dataset atual.
    ref = pd.read_parquet(DATASET_RO, columns=["area_12m", "meses_desde_ultimo"])
    assert len(ref) == n_cel * n_ref, "dataset_ro.parquet nao tem o tamanho esperado"
    d_area = np.abs(f32(janela(Cz_area, j, 12)) - ref["area_12m"].to_numpy()).max()
    d_desde = np.abs(desde_ultimo(B, j, 12).ravel().astype(int)
                     - ref["meses_desde_ultimo"].to_numpy().astype(int)).max()
    print(f"checagem contra dataset_ro: area_12m max diff = {d_area:.2e} | "
          f"meses_desde_ultimo max diff = {d_desde}")
    assert d_area < 1e-3 and d_desde == 0, "a janela/recencia nao reproduz o dataset atual"

    W24 = janela(Cz_area, j, JAN)
    NB = soma_vizinhos(ids, B.astype(np.int8), ANEL1) > 0  # algum vizinho com alerta no mes
    cols = {
        "area_24m": f32(W24),
        "meses_com_alerta_24m": janela(Cz_cnt, j, JAN).astype("int8").ravel(),
        "meses_desde_ultimo_24": desde_ultimo(B, j, JAN).ravel(),
        "viz1_desde_ultimo_24": desde_ultimo(NB, j, JAN).ravel(),
        "viz1_area_24m": f32(soma_vizinhos(ids, W24, ANEL1)),
        "viz1_celulas_ativas_24m": soma_vizinhos(ids, (W24 > 0).astype(np.int8), ANEL1).ravel(),
        "viz2_area_24m": f32(soma_vizinhos(ids, W24, ANEL2)),
    }
    out = pd.concat([
        pd.DataFrame({
            "celula_id": np.repeat(ids, n_ref),
            "mes_ref": np.tile(refs.to_timestamp().values, n_cel),
        }),
        pd.DataFrame(cols)[DINAMICA],
    ], axis=1)
    out.to_parquet(SAIDA, index=False)

    parcial = (j + 1) < JAN
    print(f"linhas: {len(out):,} | meses de referencia com janela parcial: {parcial.sum()} de {n_ref}")
    print("nova feature: % de linhas > 0 | maximo")
    for c in DINAMICA:
        v = out[c]
        print(f"{c:<26}{100 * (v > 0).mean():5.1f}% | max {float(v.max()):.2f}")


if __name__ == "__main__":
    main()