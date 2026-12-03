"""Fase C (v2): risco do mes atual e avisos por estado para o bioma Amazonia, com MLP e LightGBM congelados.
Entradas: dados/amazonia/{celulas_amazonia.csv, rotulos_amazonia.parquet}; modelos/mlp_*/ e modelos/lgbm_*/.
Saidas: previsoes/risco_atual.npz (nivel, percentil e probabilidade por evento e modelo), previsoes/avisos.json,
dados/amazonia/avaliacao_estados.csv. Aviso (regra fixada antes): < 100 linhas positivas -> sem_avaliacao;
recall no top 5% >= persistencia de 12 meses + 10 pontos -> supera; senao nao_supera.
Ranking dentro de cada mes e de cada estado."""
import gc
import json
from datetime import date
from pathlib import Path

import lightgbm as lgb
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
MODELOS = {"mlp": "MLP (rede neural)", "lgbm": "LightGBM", "pers": "Persistência (referência, sem IA)"}
GRUPOS = {  # evento -> (classes do DETER, pasta do MLP, pasta do LightGBM, estado de treino)
    "desmatamento": ({"DESMATAMENTO_CR", "DESMATAMENTO_VEG", "MINERACAO"}, "modelos/mlp_desmatamento_ro",
                     "modelos/lgbm_desmatamento_ro", "RO"),
    "garimpo": ({"MINERACAO"}, "modelos/mlp_garimpo_pa", "modelos/lgbm_garimpo_pa", "PA"),
    "queimadas": ({"CICATRIZ_DE_QUEIMADA"}, "modelos/mlp_queimada_ro", "modelos/lgbm_queimada_ro", "RO"),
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


def carregar_mlp(pasta):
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
def pontuar_mlp(F, pasta, lote=500_000):
    meta, sc, modelos = carregar_mlp(pasta)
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


def pontuar_lgbm(F, pasta, lote=1_000_000):
    meta = json.loads((Path(pasta) / "meta.json").read_text(encoding="utf-8"))
    booster = lgb.Booster(model_file=str(Path(pasta) / "model.txt"))
    X = np.column_stack([F[f].ravel() for f in meta["features"]])
    saida = np.concatenate([booster.predict(X[i:i + lote]) for i in range(0, len(X), lote)])
    return saida.reshape(F["area_1m"].shape)


def somar(S, futura, msk, n_ref, frac):
    acc = np.zeros(5)
    for t in range(n_ref - 1):
        a = futura[msk, t]
        acc += np.array(topo(S[msk, t], (a >= LIMIAR - 1e-9).astype(float), a, frac))
    return acc


def montar_aviso(ev, uf, uf_treino, n_cel_uf, n_ref, m5, p5, m05):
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
    return {"rotulo": rotulo, "texto": texto, "taxa_teste": round(100 * pos / (n_cel_uf * (n_ref - 1)), 3),
            "prec_estrito": round(prec05, 1), "prec_amplo": round(prec5, 1), "recall_amplo": round(rec5, 1),
            "recall_persistencia": round(rec5_p, 1), "linhas_positivas": pos}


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
    print(f"{len(cel):,} celulas | refs {refs[0]} a {refs[-2]} + atual {ATUAL}", flush=True)

    out = {"lat": cel["lat_c"].to_numpy(np.float32), "lon": cel["lon_c"].to_numpy(np.float32),
           "uf": uf_cod.astype(np.uint8), "ufs": ufs_nomes.astype("U2")}
    avisos, linhas = {}, []
    for ev, (classes, pasta_mlp, pasta_lgbm, uf_treino) in GRUPOS.items():
        Q, area_total = matriz(rot, ids, primeiro, n_mes, classes)
        F, futura = montar(ids, Q, primeiro, refs)
        P = {"mlp": pontuar_mlp(F, pasta_mlp), "lgbm": pontuar_lgbm(F, pasta_lgbm)}
        print(f"\n[{ev}] area nos rotulos {area_total:.1f} km2 | scores {P['mlp'].shape}", flush=True)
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
        nivel = {m: np.full(len(cel), 255, np.uint8) for m in (*P, "pers")}
        pct = {m: np.zeros(len(cel), np.uint8) for m in (*P, "pers")}
        prob_pers = np.zeros(len(cel), np.float32)
        for uf in ufs_nomes:
            msk = (cel["uf"] == uf).to_numpy()
            pers = {f: somar(F["area_12m"], futura, msk, n_ref, f) for f in (0.005, 0.05)}
            avisos[ev][uf] = {}
            # persistencia (referencia sem IA): marca so as celulas com alerta nos ultimos 12 meses
            s_p = F["area_12m"][msk, -1]
            n_uf = int(msk.sum())
            k5, k05 = max(1, round(0.05 * n_uf)), max(1, round(0.005 * n_uf))
            ordem = np.argsort(-s_p, kind="stable")
            com_hist = s_p > 0
            nv = np.zeros(n_uf, np.uint8)
            nv[ordem[:k5][com_hist[ordem[:k5]]]] = 1
            nv[ordem[:k05][com_hist[ordem[:k05]]]] = 2
            ev_ocorrido = futura[msk, :] >= LIMIAR - 1e-9
            h_ant = F["area_12m"][msk, :-1] > 0
            r_com = float(ev_ocorrido[h_ant].mean()) if h_ant.any() else 0.0
            r_sem = float(ev_ocorrido[~h_ant].mean()) if (~h_ant).any() else 0.0
            nivel["pers"][msk] = nv
            pct["pers"][msk] = np.round(pd.Series(s_p).rank(pct=True, method="min").to_numpy() * 100).astype(np.uint8)
            prob_pers[msk] = np.where(com_hist, r_com, r_sem)
            m5p, m05p = pers[0.05], pers[0.005]
            pos_p = int(m5p[2])
            prec5p, rec5p = 100 * m5p[0] / m5p[1], 100 * m5p[0] / max(pos_p, 1)
            prec05p, rec05p = 100 * m05p[0] / m05p[1], 100 * m05p[0] / max(pos_p, 1)
            if pos_p >= 100:
                texto_p = ("Referência sem IA: marca as células com alerta nos últimos 12 meses. No teste (2024-01 a 2026-03) "
                           f"neste estado, o alerta amplo (5%) pega {rec5p:.0f}% dos eventos e {prec5p:.1f}% dos alertas acertam; "
                           f"no estrito (0,5%): {prec05p:.1f}% e {rec05p:.0f}% dos eventos. {pos_p} linhas positivas.")
            else:
                texto_p = f"Referência sem IA. Poucos eventos no teste ({pos_p} linhas positivas): sem avaliação confiável."
            avisos[ev][uf]["pers"] = {
                "rotulo": "referencia", "texto": texto_p,
                "taxa_teste": round(100 * pos_p / (n_uf * (n_ref - 1)), 3),
                "taxa_com_historico": round(100 * r_com, 3), "taxa_sem_historico": round(100 * r_sem, 3),
                "prec_estrito": round(prec05p, 1), "prec_amplo": round(prec5p, 1), "recall_amplo": round(rec5p, 1),
                "recall_persistencia": round(rec5p, 1), "linhas_positivas": pos_p}
            for m, S in P.items():
                a05, a5 = somar(S, futura, msk, n_ref, 0.005), somar(S, futura, msk, n_ref, 0.05)
                av = montar_aviso(ev, uf, uf_treino, int(msk.sum()), n_ref, a5, pers[0.05], a05)
                avisos[ev][uf][m] = av
                linhas.append({"evento": ev, "uf": uf, "modelo": m, "rotulo": av["rotulo"], **{k: v for k, v in av.items() if k not in ("rotulo", "texto")}})
                s = S[msk, -1]  # mes atual: niveis por percentil dentro do estado
                q995, q95 = np.quantile(s, [0.995, 0.95])
                nivel[m][msk] = np.where(s >= q995, 2, np.where(s >= q95, 1, 0)).astype(np.uint8)
                pct[m][msk] = np.round(pd.Series(s).rank(pct=True).to_numpy() * 100).astype(np.uint8)
                print(f"  {uf} {m:4s}: {av['rotulo']:13s} | {av['linhas_positivas']:6d} pos | top5%: prec {av['prec_amplo']:5.1f} "
                      f"rec {av['recall_amplo']:5.1f} (persist. {av['recall_persistencia']:5.1f})", flush=True)
        for m, S in P.items():
            out[f"nivel_{ev}_{m}"], out[f"pct_{ev}_{m}"] = nivel[m], pct[m]
            out[f"prob_{ev}_{m}"] = S[:, -1].astype(np.float32)
        out[f"nivel_{ev}_pers"], out[f"pct_{ev}_pers"] = nivel["pers"], pct["pers"]
        out[f"prob_{ev}_pers"] = prob_pers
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
        "modelos": MODELOS, "avisos": avisos}, ensure_ascii=False, indent=1), encoding="utf-8")
    pd.DataFrame(linhas).to_csv(PASTA / "avaliacao_estados.csv", index=False)
    print("\nsalvo: previsoes/risco_atual.npz, previsoes/avisos.json, dados/amazonia/avaliacao_estados.csv")


if __name__ == "__main__":
    main()
