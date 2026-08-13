import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import requests
from config import OPENWEATHER_API_KEY

URL = "https://api.openweathermap.org/data/2.5/weather"
RAW_DIR = Path("data/raw")



def coletar_clima(cidade: str) -> dict | None:
    """Consulta o clima atual de uma cidade na OpenWeatherMap. Devolve dict ou None se falhar."""
    params = {
        "q": cidade,
        "appid": OPENWEATHER_API_KEY,
        "units": "metric",
        "lang": "pt_br",
    }

    try:
        resposta = requests.get(URL, params=params, timeout=10)
        resposta.raise_for_status()
        return resposta.json()

    except requests.exceptions.Timeout:
        print(f"[erro] OpenWeatherMap demorou demais (cidade={cidade})")
        return None

    except requests.exceptions.ConnectionError:
        print("[erro] Sem conexao ou servidor fora do ar")
        return None

    except requests.exceptions.HTTPError as erro:
        print(f"[erro] HTTP {resposta.status_code}: {erro}")
        return None


def salvar_raw(dados: dict, cidade: str) -> Path:
    """Salva a resposta bruta com timestamp UTC no nome."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    nome_cidade = cidade.split(",")[0].lower().replace(" ", "_")
    caminho = RAW_DIR / f"clima_{nome_cidade}_{carimbo}.json"

    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)

    return caminho


CIDADES = [
    "Recife,BR",
    "Fortaleza,BR",
    "Salvador,BR",
    "Natal,BR",
    "Maceio,BR",
    "Joao Pessoa,BR",
]

if __name__ == "__main__":
    for cidade in CIDADES:
        dados = coletar_clima(cidade)

        if dados:
            caminho = salvar_raw(dados, cidade)
            print(f"Raw salvo em: {caminho}")
        else:
            print(f"[aviso] Nao foi possivel coletar dados para '{cidade}'")

