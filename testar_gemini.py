import os

import requests
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))
chave = os.getenv("GEMINI_API_KEY")
if not chave:
    raise SystemExit("GEMINI_API_KEY não encontrada no ambiente")

resp = requests.get(
    "https://generativelanguage.googleapis.com/v1beta/models",
    headers={"x-goog-api-key": chave},
    timeout=20,
)
print("status HTTP:", resp.status_code)
try:
    corpo = resp.json()
except ValueError:
    corpo = {}
if resp.ok:
    nomes = [m.get("name", "") for m in corpo.get("models", [])]
    print("modelos visíveis:", len(nomes))
    print([n for n in nomes if "flash" in n][:5])
else:
    print("erro:", corpo.get("error", {}).get("message", resp.text[:200]))