# Pipeline de Clima para Risco de Rota de Entrega

Pipeline de dados ponta a ponta que coleta condições climáticas atuais de seis praças de
distribuição no Nordeste, e as transforma em um indicador de risco climático para
planejamento de rotas de entrega.

Projeto desenvolvido como desafio final do Módulo 3 (Engenharia de Dados) — NExT Dados 2026.1,
CESAR School.

## Contexto de negócio

Chuva forte e vento intenso são fatores reais de risco para operações de entrega: atrasam
rotas, aumentam o risco de acidente e podem inviabilizar o transporte de certos produtos.
Este pipeline monitora o clima de seis cidades e calcula um indicador de risco consolidado
por praça, para apoiar decisões operacionais.

## Arquitetura

Diagrama visual: `diagrama_arquitetura.png` (anexo neste repositório).

Cidades monitoradas: Recife, Fortaleza, Salvador, Natal, Maceió, João Pessoa.

## Decisões e justificativas

**Por que OpenWeatherMap:** API já validada em aula (Aula 4), sem custo de setup novo,
resposta JSON estável e documentada. Atende à régua de "responde JSON sem autenticação além
de chave, tem o que agregar, cabe no prazo".

**Por que `if_exists="replace"` no Postgres:** a função `transform()` sempre relê **todos**
os arquivos raw existentes (não só o mais recente) antes de carregar. Como o DataFrame
resultante já representa o estado completo e correto, `replace` recria a tabela a cada
execução sem risco de duplicar histórico. Testado explicitamente: rodar o pipeline duas
vezes seguidas fez a tabela crescer de 12 para 18 linhas (dado novo real), sem nenhuma
duplicata — confirmado com
`SELECT arquivo_origem, COUNT(*) FROM clima_logistica GROUP BY arquivo_origem HAVING COUNT(*) > 1`
retornando zero linhas.

**Por que `delete_many({})` + `insert_many` no Mongo:** equivalente do `replace` do Postgres
no mundo de documentos — garante que a coleção derivada nunca duplica, mesmo rodando o
pipeline várias vezes. Testado: 3 execuções seguidas, sempre 6 documentos (um por cidade),
independente de quantas linhas novas entraram no Postgres.

**Por que a coleção `resumo_risco_entrega` não é cópia da tabela:** ela responde uma
pergunta que a tabela bruta não responde de bate-pronto — "qual o risco climático
consolidado por praça de entrega, considerando o histórico de coletas?". Os campos são
todos calculados (`groupby` + agregações), não uma cópia linha a linha.

**Regra de classificação de risco** (função `classificar_risco()` em `carga_mongo.py`),
baseada em duas referências reais:
- **Vento — Escala de Beaufort:** rajadas de 40–60 km/h (11–16,7 m/s) já afetam veículos de
  caixa alta; acima de 60 km/h (16,7 m/s) a condução se torna perigosa, com risco de
  tombamento de caminhões.
- **Condição — códigos padronizados da OpenWeatherMap:** `id` 200–299 = tempestade,
  300–799 = chuva/garoa/neve/neblina.

| Condição | Risco |
|---|---|
| Tempestade (`id` 200–299) OU vento ≥ 16,7 m/s | Alto |
| Chuva/neblina (`id` 300–799) OU vento 11–16,7 m/s | Médio |
| Nenhum dos anteriores | Baixo |

**Por que a raw foi versionada no Git:** decisão consciente de priorizar evidência direta
de múltiplas coletas reais (critério da rubrica), mesmo sabendo que em produção a raw
normalmente vive em um data lake dedicado, não no controle de versão.

**Por que nenhum segredo está no repositório:** `config.py` (API key, senha do Postgres,
connection string do Mongo) está listado no `.gitignore` desde antes do primeiro commit
real de código. Confirmado com `git status` e `git check-ignore -v config.py` ao longo do
desenvolvimento.

## Como rodar do zero

```powershell
git clone <link-do-seu-repositorio>
cd pipeline-clima-logistica

python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Crie `config.py` na raiz do projeto (não versionado, veja `.gitignore`):

```python
OPENWEATHER_API_KEY = "sua-chave-aqui"
POSTGRES_URL = "postgresql+psycopg2://usuario:senha@localhost:5432/pipeline_logistica"
MONGO_URL = "mongodb+srv://usuario:senha@cluster.mongodb.net/?retryWrites=true&w=majority"
```

Crie o banco no PostgreSQL (via DBeaver ou psql):

```sql
CREATE DATABASE pipeline_logistica;
```

Execute o pipeline completo:

```powershell
python src\pipeline.py
```

Isso executa `extract → transform → load Postgres → load Mongo` em sequência, com log de
cada etapa.

## Evidências

- 30 arquivos raw reais versionados em `data/raw/`, coletados ao longo de múltiplas
  execuções (timestamps distintos, ver histórico de commits).
- Teste de idempotência Postgres: contagem de linhas cresce com coleta nova, sem duplicar
  `arquivo_origem` (query de verificação na seção "Decisões" acima).
- Teste de idempotência Mongo: 6 documentos estáveis após múltiplas execuções do pipeline,
  independente do volume de dados de origem no Postgres.
- Bug identificado e corrigido durante o desenvolvimento: cálculo de
  `pct_coletas_com_chuva_ou_neblina` checava apenas o limite inferior do código de condição
  (`>= 300`), contando incorretamente céu limpo/nublado (`id` ≥ 800) como chuva. Corrigido
  para checar os dois limites (`300 <= id <= 799`), alinhado com a mesma faixa usada em
  `classificar_risco()`.

## Segurança

Nenhuma senha, API key ou connection string real está commitada neste repositório.
`config.py` está no `.gitignore` desde antes do primeiro commit de código-fonte.
