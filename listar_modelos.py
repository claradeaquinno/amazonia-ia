import os

import requests
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))
chave = os.getenv("GEMINI_API_KEY")
if not chave:
    raise SystemExit("GEMINI_API_KEY não encontrada")

resp = requests.get(
    "https://generativelanguage.googleapis.com/v1beta/models",
    headers={"x-goog-api-key": chave},
    timeout=20,
)
print("status HTTP:", resp.status_code)
if resp.ok:
    for modelo in resp.json().get("models", []):
        if "generateContent" in modelo.get("supportedGenerationMethods", []):
            print(modelo["name"].removeprefix("models/"))
else:
    print(resp.text[:300])