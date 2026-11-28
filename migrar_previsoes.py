import sqlite3
from pathlib import Path

DB = Path(__file__).parent / "database" / "historico.db"

SQL = """
CREATE TABLE IF NOT EXISTS previsoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analise_id INTEGER NOT NULL REFERENCES analises(id),
    modelo TEXT NOT NULL,
    versao_modelo TEXT NOT NULL,
    horizonte_meses INTEGER NOT NULL,
    risco REAL NOT NULL,
    explicacao_json TEXT,
    criado_em TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_prev_analise ON previsoes(analise_id);
"""

print("Banco usado:", DB.resolve())
con = sqlite3.connect(DB)
try:
    con.executescript(SQL)
    print(con.execute("SELECT sql FROM sqlite_master WHERE name='previsoes'").fetchone()[0])
finally:
    con.close()
