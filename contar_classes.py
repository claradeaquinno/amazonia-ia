# contar_classes.py
import sys

import pandas as pd
from pyogrio import read_dataframe

a = read_dataframe(sys.argv[1], columns=["CLASSNAME", "VIEW_DATE", "UF"], read_geometry=False)
a["ano"] = pd.to_datetime(a["VIEW_DATE"]).dt.year

print("alertas por classe (Amazônia toda):")
print(a["CLASSNAME"].value_counts().to_string())

for classe in ("MINERACAO", "CICATRIZ_DE_QUEIMADA", "DEGRADACAO"):
    sub = a[a["CLASSNAME"] == classe]
    print(f"\n{classe}: por UF (8 maiores)")
    print(sub["UF"].value_counts().head(8).to_string())
    print(f"{classe}: por ano")
    print(sub["ano"].value_counts().sort_index().to_string())