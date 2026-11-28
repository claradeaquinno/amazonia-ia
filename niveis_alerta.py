"""Niveis de alerta (top 0,25% a 5% por mes) no ranking mensal, em RO.

Niveis fixados antes de rodar. A escolha do nivel "estrito" do app se faz pela VALIDACAO;
a tabela do teste e so conferencia (se o ganho sobre o acaso se mantem) e nao serve para escolher.
taxa_min_para_50 = taxa de eventos (%) a partir da qual aquele nivel daria 50% de precisao,
mantendo o mesmo ganho sobre o acaso (lift).
"""
import pandas as pd

from fechar_etapa1 import ALVO, LIMIAR, MODELOS, SCORES, ic, metricas, por_mes

NIVEIS = [0.0025, 0.005, 0.01, 0.02, 0.05]
SAIDA = "dados/niveis_alerta.csv"


def tabela(df, nome):
    base = df["alvo"].mean()
    linhas = []
    for frac in NIVEIS:
        for modelo in MODELOS:
            m = por_mes(df, modelo, frac)
            r = metricas(m)
            lo, hi = ic(m, "prec")
            linhas.append(dict(
                bloco=nome, nivel_pct=100 * frac, celulas_por_mes=int(m[:, 1].mean()), modelo=modelo,
                prec=100 * r["prec"], ic95_inf=100 * lo, ic95_sup=100 * hi,
                lift=r["prec"] / base, recall=100 * r["recall"], recall_area=100 * r["recall_area"],
                taxa_min_para_50=100 * 0.5 * base / r["prec"]))
    return base, pd.DataFrame(linhas)


def main():
    s = pd.read_parquet(SCORES)
    a = pd.read_parquet(ALVO)[["celula_id", "mes_ref", "area_futura_km2"]]
    for d in (s, a):
        d["mes_ref"] = pd.to_datetime(d["mes_ref"])
    df = s.merge(a, on=["celula_id", "mes_ref"], how="left", validate="one_to_one")
    df = df[df["particao"].isin(["val", "teste"])]
    assert df["area_futura_km2"].notna().all(), "faltou area_futura_km2"
    assert ((df["area_futura_km2"] >= LIMIAR) == (df["alvo"] == 1)).all(), "alvo diverge da area"

    saidas = []
    for part, nome, aviso in (("val", "VALIDACAO (2022-07 a 2023-06): escolher o nivel por aqui", ""),
                              ("teste", "TESTE (so conferencia; nao escolher o nivel por aqui)", "")):
        d = df[df["particao"] == part]
        base, tab = tabela(d, part)
        saidas.append(tab)
        print(f"\n== {nome} | {d['mes_ref'].nunique()} meses | taxa de positivos {100 * base:.2f}% ==")
        print(tab.drop(columns="bloco").round(2).to_string(index=False))
    pd.concat(saidas).to_csv(SAIDA, index=False)
    print(f"\nsalvo em {SAIDA}")


if __name__ == "__main__":
    main()
