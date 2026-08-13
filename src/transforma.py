import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import json
import pandas as pd

RAW_DIR = Path("data/raw")


def listar_raws() -> list[Path]:
    """Lista todos os arquivos raw de clima, em ordem cronologica pelo nome."""
    return sorted(RAW_DIR.glob("clima_*.json"))


def carregar_raw(caminho: Path) -> dict:
    """Le um arquivo raw e devolve o dict cru."""
    with open(caminho, "r", encoding="utf-8") as arquivo:
        return json.load(arquivo)


def transformar(dados: dict, origem: str) -> pd.DataFrame:
    """Achata o JSON de clima em uma linha de DataFrame com as colunas finais."""
    condicao_lista = dados.get("weather", [{}])
    condicao = condicao_lista[0] if condicao_lista else {}

    linha = {
        "cidade": dados.get("name"),
        "temperatura": dados.get("main", {}).get("temp"),
        "sensacao_termica": dados.get("main", {}).get("feels_like"),
        "umidade": dados.get("main", {}).get("humidity"),
        "condicao": condicao.get("main"),
        "condicao_id": condicao.get("id"),
        "descricao": condicao.get("description"),
        "velocidade_vento": dados.get("wind", {}).get("speed"),
        "data_medicao": (
            datetime.fromtimestamp(dados["dt"], tz=timezone.utc)
            if "dt" in dados else None
        ),
        "arquivo_origem": origem,
    }

    return pd.DataFrame([linha])


def validar(df: pd.DataFrame) -> None:
    """Barra o pipeline se houver dado essencial faltando ou fora do esperado."""
    colunas_obrigatorias = ["cidade", "temperatura", "umidade", "data_medicao", "condicao_id"]

    for coluna in colunas_obrigatorias:
        if df[coluna].isnull().any():
            linhas_ruins = df[df[coluna].isnull()]["arquivo_origem"].tolist()
            raise ValueError(
                f"Coluna obrigatoria '{coluna}' com valor nulo. "
                f"Arquivos afetados: {linhas_ruins}"
            )

    if (df["umidade"] < 0).any() or (df["umidade"] > 100).any():
        raise ValueError("Umidade fora do intervalo valido (0-100).")

    if (df["temperatura"] < -50).any() or (df["temperatura"] > 60).any():
        raise ValueError("Temperatura fora de um intervalo plausivel (-50 a 60 C).")


if __name__ == "__main__":
    arquivos = listar_raws()
    print(f"{len(arquivos)} arquivos raw encontrados")

    if arquivos:
        tabelas = [transformar(carregar_raw(c), origem=c.name) for c in arquivos]
        df = pd.concat(tabelas, ignore_index=True)
        validar(df)
        print(df)
    else:
        print("[aviso] Nenhum raw encontrado ainda — rode coleta.py primeiro")
