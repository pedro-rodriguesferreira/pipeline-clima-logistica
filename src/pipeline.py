import logging
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import pandas as pd
from pymongo import MongoClient
from sqlalchemy import create_engine

from coleta import coletar_clima, salvar_raw, CIDADES
from transforma import listar_raws, carregar_raw, transformar, validar
from carga_mongo import resumir, NOME_COLECAO
from config import POSTGRES_URL, MONGO_URL

NOME_TABELA = "clima_logistica"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def extract() -> None:
    """E: coleta o clima atual de todas as cidades monitoradas e grava um raw por cidade."""
    for cidade in CIDADES:
        dados = coletar_clima(cidade)

        if dados:
            caminho = salvar_raw(dados, cidade)
            logger.info("raw salvo em %s", caminho)
        else:
            logger.warning("falha ao coletar dados para '%s'", cidade)


def transform() -> pd.DataFrame:
    """T: reconstroi a foto inteira a partir de TODOS os raws existentes."""
    arquivos = listar_raws()
    logger.info("%d arquivos raw encontrados", len(arquivos))

    if not arquivos:
        raise RuntimeError("Nenhum arquivo raw encontrado — rode a coleta primeiro.")

    tabelas = [transformar(carregar_raw(c), origem=c.name) for c in arquivos]
    df = pd.concat(tabelas, ignore_index=True)

    validar(df)
    return df


def load_postgres(df: pd.DataFrame) -> None:
    """L: grava a foto inteira no Postgres. replace = reexecutavel sem medo."""
    engine = create_engine(POSTGRES_URL)
    df.to_sql(NOME_TABELA, engine, if_exists="replace", index=False)

    total = pd.read_sql(
        f"SELECT COUNT(*) AS n FROM {NOME_TABELA}", engine
    )["n"][0]
    logger.info("carga Postgres concluida: %d linhas", total)


def load_mongo(df: pd.DataFrame) -> None:
    """L: grava a visao derivada (resumo de risco por cidade) no MongoDB Atlas."""
    documentos = resumir(df)

    cliente = MongoClient(MONGO_URL)
    colecao = cliente["pipeline_logistica"][NOME_COLECAO]
    colecao.delete_many({})
    colecao.insert_many(documentos)
    cliente.close()

    logger.info("carga Mongo concluida: %d documentos", len(documentos))


def main() -> None:
    logger.info("pipeline iniciado")
    extract()
    df = transform()
    load_postgres(df)
    load_mongo(df)
    logger.info("pipeline concluido com sucesso")


if __name__ == "__main__":
    main()
