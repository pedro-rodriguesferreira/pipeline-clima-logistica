import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import logging
from datetime import datetime, timezone

import pandas as pd
from pymongo import MongoClient
from sqlalchemy import create_engine

from config import POSTGRES_URL, MONGO_URL

NOME_COLECAO = "resumo_risco_entrega"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def classificar_risco(condicao_id: int, velocidade_vento: float) -> str:
    """
    Classifica o risco climatico para operacao de entrega, baseado em:
    - Codigos de condicao da OpenWeatherMap (200-299 tempestade, 300-799 chuva/neve/neblina)
    - Escala de Beaufort para vento (limiares de risco para veiculos de caixa alta e conducao)
    """
    tempestade = 200 <= condicao_id <= 299
    vento_alto = velocidade_vento >= 16.7  # ~60 km/h

    if tempestade or vento_alto:
        return "alto"

    chuva_neve_neblina = 300 <= condicao_id <= 799
    vento_moderado = 11.0 <= velocidade_vento < 16.7  # ~40-60 km/h

    if chuva_neve_neblina or vento_moderado:
        return "medio"

    return "baixo"


def resumir(df: pd.DataFrame) -> list[dict]:
    """Deriva um documento-resumo de risco por cidade, a partir do historico completo."""
    documentos = []

    for cidade, grupo in df.groupby("cidade"):
        grupo = grupo.copy()
        grupo["risco"] = grupo.apply(
            lambda linha: classificar_risco(
                int(linha["condicao_id"]), float(linha["velocidade_vento"])
            ),
            axis=1,
        )

        # CORRIGIDO: agora checa os DOIS limites (300 a 799), nao so o inferior.
        # Antes, "condicao_id >= 300" tambem contava ceu limpo/nublado (id 800+) como chuva.
        pct_chuva_neve_neblina = float(
            ((grupo["condicao_id"] >= 300) & (grupo["condicao_id"] <= 799)).mean()
        )

        # risco predominante = o mais frequente entre as coletas da cidade
        risco_predominante = grupo["risco"].mode().iloc[0]

        documentos.append({
            "cidade": cidade,
            "total_coletas": int(len(grupo)),
            "temperatura_media": round(float(grupo["temperatura"].mean()), 2),
            "umidade_media": round(float(grupo["umidade"].mean()), 2),
            "velocidade_vento_media": round(float(grupo["velocidade_vento"].mean()), 2),
            "pct_coletas_com_chuva_ou_neblina": round(pct_chuva_neve_neblina, 2),
            "risco_predominante": risco_predominante,
            "atualizado_em": datetime.now(timezone.utc).isoformat(),
        })

    return documentos


def main() -> None:
    engine = create_engine(POSTGRES_URL)
    df = pd.read_sql("SELECT * FROM clima_logistica", engine)
    logger.info("%d linhas lidas do PostgreSQL", len(df))

    documentos = resumir(df)

    cliente = MongoClient(MONGO_URL)
    colecao = cliente["pipeline_logistica"][NOME_COLECAO]
    colecao.delete_many({})  # o "replace" do mundo Mongo - garante idempotencia
    colecao.insert_many(documentos)
    logger.info("resumo gravado: %d documentos", len(documentos))
    cliente.close()


if __name__ == "__main__":
    main()
