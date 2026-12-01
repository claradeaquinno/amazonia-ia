"""Gera previsoes/risco_atual.npz e avisos.json PARA TESTAR A INTERFACE, com os scores de teste ja salvos
(mes de referencia 2026-03; so RO e PA). NAO e a previsao atual: sera substituido pelo calculo da Fase C."""
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

MES = pd.Timestamp("2026-03-01")
SAIDA = Path("previsoes")
CELULAS = {"RO": "dados/celulas_ro_albers-nacional-5km-v1.csv", "PA": "dados/celulas_pa_albers-nacional-5km-v1.csv"}
FONTES = {"desmatamento": ("dados/scores_ro.parquet", "RO"),
          "garimpo": ("dados/scores_garimpo_teste.parquet", "PA"),
          "queimadas": ("dados/scores_queimada_teste.parquet", "RO")}

AVISOS = {
    "desmatamento": {"RO": {"rotulo": "validado", "texto":
        "Medido em RO (teste, 2024-01 a 2026-03, ranking dentro de cada mes): no alerta estrito, cerca de metade dos alertas "
        "(55%, intervalo de 46% a 64%) teve desmatamento nos 6 meses seguintes, cobrindo 12% dos eventos. No alerta amplo "
        "acertam 21%, cobrindo 46% dos eventos e 56% da area desmatada. A persistencia (repetir o historico) tem 41% no estrito."}},
    "garimpo": {"PA": {"rotulo": "validado", "texto":
        "Medido no PA (teste, ranking global de todos os meses): o alerta amplo concentra 83% dos eventos, contra 42% da persistencia, "
        "mas so 2% dos alertas acertam. No estrito a precisao (cerca de 10%) e igual a da persistencia dentro do intervalo. "
        "A medida por mes, que e a usada aqui, ainda sera conferida."}},
    "queimadas": {"RO": {"rotulo": "nao_atende", "texto":
        "Os criterios de aceite NAO foram atendidos: no teste de RO o modelo nao superou a persistencia no conjunto "
        "(recall de 25% nos dois no alerta amplo). Superou em 2024 e perdeu em 2025-26. Use como indicio, nao como previsao validada."}},
}


def main():
    SAIDA.mkdir(exist_ok=True)
    partes = []
    for uf, f in CELULAS.items():
        c = pd.read_csv(f, usecols=["celula_id", "lon_c", "lat_c"])
        c["uf"] = uf
        partes.append(c)
    cel = pd.concat(partes, ignore_index=True)
    assert cel["celula_id"].is_unique, "celula em mais de um estado"
    ufs = np.array(list(CELULAS), dtype="U2")
    cod = {u: i for i, u in enumerate(ufs)}
    out = {"lat": cel["lat_c"].to_numpy(np.float32), "lon": cel["lon_c"].to_numpy(np.float32),
           "uf": cel["uf"].map(cod).to_numpy(np.uint8), "ufs": ufs}
    for ev, (arq, uf_ev) in FONTES.items():
        s = pd.read_parquet(arq, columns=["celula_id", "mes_ref", "mlp"])
        s["mes_ref"] = pd.to_datetime(s["mes_ref"])
        s = s[s["mes_ref"] == MES].set_index("celula_id")["mlp"]
        nivel = np.full(len(cel), 255, np.uint8)
        pct = np.zeros(len(cel), np.uint8)
        m = (cel["uf"] == uf_ev).to_numpy()
        esc = cel.loc[m, "celula_id"].map(s)
        assert esc.notna().all(), f"{ev}: faltam scores de {MES:%Y-%m} em {uf_ev}"
        q995, q95 = np.quantile(esc.to_numpy(), [0.995, 0.95])
        nivel[m] = np.where(esc >= q995, 2, np.where(esc >= q95, 1, 0)).astype(np.uint8)
        pct[m] = np.round(esc.rank(pct=True).to_numpy() * 100).astype(np.uint8)
        out[f"nivel_{ev}"], out[f"pct_{ev}"] = nivel, pct
        print(f"{ev} ({uf_ev}): {m.sum()} celulas | estrito {(nivel == 2).sum()} | amplo {(nivel == 1).sum()}")
    np.savez_compressed(SAIDA / "risco_atual.npz", **out)
    (SAIDA / "avisos.json").write_text(json.dumps({
        "mes_ref": "2026-03", "janela": "abr/2026 a set/2026", "gerado_em": date.today().isoformat(), "demo": True,
        "nota": "INTERFACE EM TESTE: usa os scores de teste de 2026-03 (so RO e PA); nao e a previsao atual.",
        "niveis": {"2": "alerta estrito: 0,5% das celulas do estado com maior risco no mes",
                   "1": "alerta amplo: 5% das celulas do estado com maior risco no mes"},
        "avisos": AVISOS}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("salvo em previsoes/ (risco_atual.npz, avisos.json)")


if __name__ == "__main__":
    main()
