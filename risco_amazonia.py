"""Fase C: risco do mes atual e avisos por estado para o bioma Amazonia, com os 3 MLPs congelados.
Entradas: dados/amazonia/{celulas_amazonia.csv, rotulos_amazonia.parquet}; modelos/mlp_*/ (pesos salvos).
Saidas: previsoes/risco_atual.npz, previsoes/avisos.json, dados/amazonia/avaliacao_estados.csv.
Avisos (regra fixada antes): < 100 linhas positivas no estado -> sem_avaliacao; recall do MLP no top 5%
>= persistencia + 10 pontos -> supera; senao nao_supera. Ranking dentro de cada mes e de cada estado."""
import gc
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from pyproj import Transformer
from torch import nn

from features import ANEL1, ANEL2, JANELA, soma_vizinhos
from fechar_etapa1 import topo
from grade import ALBERS_BR, EXTENSAO_M, TAM_M, X_ORIGEM, Y_ORIGEM
from montar_alvo import HORIZONTE, LIMIAR, ULTIMO_REF

PASTA = Path("dados/amazonia")
SAIDA = Path("previsoes")
ATUAL = pd.Period("2026-10", "M")
TESTE_INI = pd.Period("2024-01", "M")
GRUPOS = {  # evento -> (classes do DETER, pasta do modelo, estado de treino)
    "desmatamento": ({"DESMATAMENTO_CR", "DESMATAMENTO_VEG", "MINERACAO"}, "modelos/mlp_desmatamento_ro", "RO"),
    "garimpo": ({"MINERACAO"}, "modelos/mlp_garimpo_pa", "PA"),
    "queimadas": ({"CICATRIZ_DE_QUEIMADA"}, "modelos/mlp_queimada_ro", "RO"),
}


def matriz(rot, ids, primeiro, n_mes, classes):
    r = rot[rot["CLASSNAME"].isin(list(classes))]
    pc = np.searchsorted(ids, r["celula_id"].to_numpy())
    assert (pc < len(ids)).all() and (ids[pc] == r["celula_id"].to_numpy()).all(), "celula do rotulo fora da grade"
    pm = ((r["mes"].dt.year - primeiro.year) * 12 + (r["mes"].dt.month - primeiro.month)).to_numpy()
    ok = pm < n_mes
    Q = np.zeros((len(ids), n_mes))
    np.add.at(Q, (pc[ok], pm[ok]), r["area_km2"].to_numpy()[ok])
    return Q, float(r["area_km2"].to_numpy()[ok].sum())


def montar(ids, Q, primeiro, refs):
    """As 13 features (mesmos nomes do desmatamento) para os meses de referencia, e a area futura (so p/ refs[:-1])."""
    j = np.array([(r - primeiro).n for r in refs])
    n_cel, n_ref = Q.shape[0], len(refs)
    assert j.min() >= JANELA - 1
    B = Q > 0
    Cz = np.concatenate([np.zeros((n_cel, 1)), np.cumsum(Q, axis=1)], axis=1)
    Cn = np.concatenate([np.zeros((n_cel, 1), dtype=np.int16), np.cumsum(B, axis=1, dtype=np.int16)], axis=1)
    janela = lambda C, w: np.clip(C[:, j + 1] - C[:, j + 1 - w], 0, None)
    desde = np.full((n_cel, n_ref), JANELA, dtype=np.int8)
    for k in range(JANELA - 1, -1, -1):
        desde[B[:, j - k]] = k
    W3, W6, W12 = (janela(Cz, w) for w in (3, 6, 12))
    nviz = soma_vizinhos(ids, np.ones((n_cel, 1), dtype=np.int8), ANEL1)
    V6 = soma_vizinhos(ids, W6, ANEL1)
    assert abs(V6.sum() - (W6 * nviz).sum()) < 1e-3, "vizinhanca assimetrica"
    mes = np.array([r.month for r in refs])
    F = {
        "area_1m": Q[:, j], "area_3m": W3, "area_6m": W6, "area_12m": W12,
        "meses_com_alerta_12m": janela(Cn, 12), "meses_desde_ultimo": desde,
        "mes_sen": np.tile(np.sin(2 * np.pi * mes / 12), (n_cel, 1)),
        "mes_cos": np.tile(np.cos(2 * np.pi * mes / 12), (n_cel, 1)),
        "viz1_area_6m": V6, "viz1_area_12m": soma_vizinhos(ids, W12, ANEL1),
        "viz1_celulas_ativas_12m": soma_vizinhos(ids, (W12 > 0).astype(np.int8), ANEL1),
        "viz2_area_12m": soma_vizinhos(ids, W12, ANEL2), "n_vizinhos": np.repeat(nviz, n_ref, axis=1),
    }
    jt = j[:-1]
    futura = np.clip(Cz[:, jt + HORIZONTE + 1] - Cz[:, jt + 1], 0, None)
    return {k: np.asarray(v, dtype=np.float64) for k, v in F.items()}, futura


def carregar(pasta):
    meta = json.loads((Path(pasta) / "meta.json").read_text(encoding="utf-8"))
    sc = np.load(Path(pasta) / "scaler.npz")
    modelos = []
    for s in meta["sementes"]:
        m = nn.Sequential(nn.Linear(13, 64), nn.ReLU(), nn.Dropout(0.1),
                          nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.1), nn.Linear(32, 1))
        m.load_state_dict(torch.load(Path(pasta) / f"mlp_semente{s}.pt", weights_only=True))
        modelos.append(m.eval())
    return meta, sc, modelos


@torch.no_grad()
def pontuar(F, meta, sc, modelos, lote=500_000):
    X = np.column_stack([F[f].ravel() for f in meta["features"]])
    for c in meta["colunas_log1p"]:
        i = meta["features"].index(c)
        X[:, i] = np.log1p(X[:, i])
    X = ((X - sc["media"]) / sc["desvio"]).astype(np.float32)
    saida = np.zeros(len(X))
    for i in range(0, len(X), lote):
        t = torch.from_numpy(X[i:i + lote])
        saida[i:i + lote] = np.mean([torch.sigmoid(m(t)).squeeze(1).numpy() for m in modelos], axis=0)
    return saida.reshape(F["area_1m"].shape)


def main():
    cel = pd.read_csv(PASTA / "celulas_amazonia.csv").sort_values("celula_id").reset_index(drop=True)
    ids = cel["celula_id"].to_numpy()
    nx = EXTENSAO_M // TAM_M
    lon, lat = Transformer.from_crs(ALBERS_BR, 4326, always_xy=True).transform(
        X_ORIGEM + (ids % nx) * TAM_M + TAM_M / 2, Y_ORIGEM + (ids // nx) * TAM_M + TAM_M / 2)
    assert np.abs(lon - cel["lon_c"].to_numpy()).max() < 1e-3 and np.abs(lat - cel["lat_c"].to_numpy()).max() < 1e-3, "ids x centros"
    rot = pd.read_parquet(PASTA / "rotulos_amazonia.parquet")
    rot["mes"] = pd.to_datetime(rot["mes"]).dt.to_period("M")
    primeiro = rot["mes"].min()
    n_mes = (ATUAL - primeiro).n + 1
    refs = list(pd.period_range(TESTE_INI, ULTIMO_REF, freq="M")) + [ATUAL]
    n_ref = len(refs)
    ref_ts = pd.PeriodIndex(refs).to_timestamp().values
    ufs_nomes, uf_cod = np.unique(cel["uf"].to_numpy(), return_inverse=True)
    print(f"{len(cel):,} celulas | primeiro mes dos rotulos {primeiro} | refs {refs[0]} a {refs[-2]} + atual {ATUAL}", flush=True)

    out = {"lat": cel["lat_c"].to_numpy(np.float32), "lon": cel["lon_c"].to_numpy(np.float32),
           "uf": uf_cod.astype(np.uint8), "ufs": ufs_nomes.astype("U2")}
    avisos, linhas = {}, []
    for ev, (classes, pasta, uf_treino) in GRUPOS.items():
        Q, area_total = matriz(rot, ids, primeiro, n_mes, classes)
        F, futura = montar(ids, Q, primeiro, refs)
        meta, sc, modelos = carregar(pasta)
        P = pontuar(F, meta, sc, modelos)
        print(f"\n[{ev}] area nos rotulos {area_total:.1f} km2 | scores {P.shape}", flush=True)
        if ev == "desmatamento":  # as features da propria celula tem que bater com o dataset de RO
            d = pd.read_parquet("dados/dataset_ro.parquet", columns=["celula_id", "mes_ref", "area_1m", "area_12m", "meses_desde_ultimo"])
            d["mes_ref"] = pd.to_datetime(d["mes_ref"])
            d = d[d["mes_ref"].isin(ref_ts[-4:-1])]
            novo = pd.DataFrame({"celula_id": np.repeat(ids, n_ref), "mes_ref": np.tile(ref_ts, len(ids)),
                                 **{k: F[k].ravel() for k in ("area_1m", "area_12m", "meses_desde_ultimo")}})
            m = d.merge(novo, on=["celula_id", "mes_ref"], suffixes=("_ro", "_novo"), validate="one_to_one")
            dif = max(np.abs(m[f"{k}_ro"] - m[f"{k}_novo"]).max() for k in ("area_1m", "area_12m", "meses_desde_ultimo"))
            print(f"  conferencia com dataset_ro ({len(m):,} linhas de RO em 2026-01 a 03): diferenca maxima {dif:.2e}", flush=True)
        avisos[ev] = {}
        nivel = np.full(len(cel), 255, np.uint8)
        pct = np.zeros(len(cel), np.uint8)
        for uf in ufs_nomes:
            msk = (cel["uf"] == uf).to_numpy()
            acc = {}
            for frac in (0.005, 0.05):
                a_m, a_p = np.zeros(5), np.zeros(5)
                for t in range(n_ref - 1):
                    a = futura[msk, t]
                    y = (a >= LIMIAR - 1e-9).astype(float)
                    a_m += np.array(topo(P[msk, t], y, a, frac))
                    a_p += np.array(topo(F["area_12m"][msk, t], y, a, frac))
                acc[frac] = (a_m, a_p)
            m5, p5 = acc[0.05]
            m05 = acc[0.005][0]
            pos = int(m5[2])
            prec5, rec5, rec5_p = 100 * m5[0] / m5[1], 100 * m5[0] / max(pos, 1), 100 * p5[0] / max(pos, 1)
            prec05, rec05 = 100 * m05[0] / m05[1], 100 * m05[0] / max(pos, 1)
            rotulo = "sem_avaliacao" if pos < 100 else ("supera" if rec5 - rec5_p >= 10 else "nao_supera")
            origem = ("Modelo treinado neste estado." if uf == uf_treino
                      else f"Modelo treinado em {uf_treino} e aplicado aqui sem retreino.")
            if rotulo == "sem_avaliacao":
                texto = f"Poucos eventos no teste ({pos} linhas positivas): sem avaliação confiável. {origem}"
            else:
                texto = (f"Teste 2024-01 a 2026-03 neste estado, ranking dentro de cada mês: no alerta amplo (5%) o modelo pega "
                         f"{rec5:.0f}% dos eventos (persistência: {rec5_p:.0f}%) e {prec5:.1f}% dos alertas acertam; no estrito "
                         f"(0,5%): {prec05:.1f}% de acerto e {rec05:.0f}% dos eventos. "
                         f"{'Supera' if rotulo == 'supera' else 'Não supera'} a persistência. {pos} linhas positivas. {origem}")
            if ev == "queimadas":
                texto += " Atenção: em RO este modelo não atendeu os critérios de aceite; use como indício."
            avisos[ev][uf] = {"rotulo": rotulo, "texto": texto}
            linhas.append({"evento": ev, "uf": uf, "linhas_positivas": pos, "prec_top5": prec5, "recall_top5": rec5,
                           "recall_top5_persistencia": rec5_p, "prec_top05": prec05, "recall_top05": rec05, "rotulo": rotulo})
            s = P[msk, -1]  # mes atual: niveis por percentil dentro do estado
            q995, q95 = np.quantile(s, [0.995, 0.95])
            nivel[msk] = np.where(s >= q995, 2, np.where(s >= q95, 1, 0)).astype(np.uint8)
            pct[msk] = np.round(pd.Series(s).rank(pct=True).to_numpy() * 100).astype(np.uint8)
            print(f"  {uf}: {rotulo:13s} | {pos:6d} pos | top5%: prec {prec5:5.1f} rec {rec5:5.1f} (persist. {rec5_p:5.1f})", flush=True)
        out[f"nivel_{ev}"], out[f"pct_{ev}"] = nivel, pct
        del Q, F, futura, P
        gc.collect()

    SAIDA.mkdir(exist_ok=True)
    np.savez_compressed(SAIDA / "risco_atual.npz", **out)
    (SAIDA / "avisos.json").write_text(json.dumps({
        "mes_ref": str(ATUAL), "janela": "nov/2026 a abr/2027", "gerado_em": date.today().isoformat(), "demo": False,
        "nota": "Modelos treinados em RO (desmatamento e queimadas) e no PA (garimpo) e aplicados aos demais estados sem retreino; "
                "leia o aviso de cada estado.",
        "niveis": {"2": "alerta estrito: 0,5% das células do estado com maior risco no mês",
                   "1": "alerta amplo: 5% das células do estado com maior risco no mês"},
        "avisos": avisos}, ensure_ascii=False, indent=1), encoding="utf-8")
    pd.DataFrame(linhas).to_csv(PASTA / "avaliacao_estados.csv", index=False)
    print("\nsalvo: previsoes/risco_atual.npz, previsoes/avisos.json, dados/amazonia/avaliacao_estados.csv")


if __name__ == "__main__":
    main()
