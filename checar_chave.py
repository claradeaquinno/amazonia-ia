import os

from dotenv import find_dotenv, load_dotenv

caminho = find_dotenv(usecwd=True)
print("arquivo .env usado:", caminho or "(nenhum)")
load_dotenv(caminho)

chave = os.getenv("GEMINI_API_KEY") or ""
print("chave: tamanho", len(chave),
      "| começa com AIza:", chave.startswith("AIza"),
      "| espaço nas pontas:", chave != chave.strip(),
      "| aspas dentro:", '"' in chave or "'" in chave)
print("modelo:", repr(os.getenv("GEMINI_MODELO")))