"""Garimpo (MINERACAO do DETER) por celula de 5 km e mes, para um estado (padrao: PA).
Reaproveita rotulos.agregar_alertas trocando so as classes; nao altera rotulos.py."""
import json
import sys
from pathlib import Path

import rotulos
from grade import TAM_M, VERSAO_GRADE, bbox_estado, filtrar_estado, gerar_grade

if __name__ == "__main__":
    shp = sys.argv[1] if len(sys.argv) > 1 else "dados/deter/deter-amz-deter-public.shp"
    uf = (sys.argv[2] if len(sys.argv) > 2 else "PA").upper()
    rotulos.CLASSES = {"MINERACAO"}
    Path("dados").mkdir(exist_ok=True)

    cel = filtrar_estado(gerar_grade(bbox_estado(uf)), uf=uf)
    cel.to_csv(f"dados/celulas_{uf.lower()}_albers-nacional-5km-v1.csv", index=False)

    tabela, area_uf, n_alertas, n_cel = rotulos.agregar_alertas(shp, uf)
    assert n_cel == len(cel), f"grade diferente entre as duas chamadas: {n_cel} x {len(cel)}"
    base = f"dados/rotulos_garimpo_{uf.lower()}"
    tabela.to_csv(base + ".csv", index=False)
    Path(base + ".meta.json").write_text(json.dumps({
        "versao_grade": VERSAO_GRADE, "uf": uf, "tam_m": TAM_M,
        "classes": ["MINERACAO"], "n_celulas": n_cel}, indent=2))

    print("estado:", uf, "| celulas:", n_cel)
    print("alertas de MINERACAO na regiao (retangulo do estado):", n_alertas)
    print("linhas (celula, mes) com alerta:", len(tabela))
    print("celulas com algum alerta:", tabela["celula_id"].nunique())
    print("meses:", tabela["mes"].min().date(), "a", tabela["mes"].max().date())
    print("area nas celulas (km2):", round(tabela["area_km2"].sum(), 1),
          f"| area dos alertas com UF={uf} (km2):", round(area_uf, 1))
