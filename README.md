<div align="center">

<img src="frontend/assets/branding/ecobi-logo.png" alt="Logotipo do EcoBI" width="96">

# EcoBI Intelligence

**Inteligência financeira e ESG local-first, com validação governada e exportação para Power BI.**

![Python](https://img.shields.io/badge/Python-3.11%2B-183A32?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.163-4F7A59?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-4F7A59?logo=sqlite&logoColor=white)
![scikit--learn](https://img.shields.io/badge/scikit--learn-1.9-C8784A?logo=scikitlearn&logoColor=white)
![Ollama](https://img.shields.io/badge/IA-Ollama%20local-183A32)
![Plataforma](https://img.shields.io/badge/plataforma-Windows-4F7A59?logo=windows&logoColor=white)

</div>

---

## Sumário

- [Visão geral](#visão-geral)
- [Prévia da Aplicação](#prévia-da-aplicação)
- [Principais funcionalidades](#principais-funcionalidades)
- [Arquitetura do Sistema](#arquitetura-do-sistema)
- [Fluxo de funcionamento](#fluxo-de-funcionamento)
- [Tecnologias utilizadas](#tecnologias-utilizadas)
- [Estrutura de diretórios](#estrutura-de-diretórios)
- [Instalação e execução](#instalação-e-execução)
- [Configuração de ambiente](#configuração-de-ambiente)
- [Segurança e validação](#segurança-e-validação)
- [Testes](#testes)
- [Documentação complementar](#documentação-complementar)
- [Roadmap](#roadmap)
- [Licença](#licença)

---

## Visão geral

O **EcoBI Intelligence** é uma plataforma web que roda **inteiramente na máquina do usuário**. Ela transforma planilhas operacionais de uma empresa em indicadores financeiros, ambientais e de emissões de gases de efeito estufa (GEE), com previsões, simulações de cenários e um pacote pronto para abrir no Power BI Desktop.

O backend Python serve a API e a interface web no mesmo processo, persiste tudo em um banco SQLite local e usa um modelo de linguagem executado localmente pelo Ollama. Nenhum dado empresarial é enviado para serviços de IA em nuvem: o bloqueio é ativado por padrão (`BLOCK_EXTERNAL_AI = True` no código).

### Problemas que o EcoBI resolve

| Problema | Como o EcoBI responde |
|---|---|
| Planilhas com nomes de colunas heterogêneos | Reconhecimento automático de colunas para um dicionário canônico de 30 campos, com mapeamento manual persistido |
| Indicadores ESG calculados à mão e sem rastreabilidade | Motor determinístico de indicadores financeiros, operacionais, ambientais e de emissões (Escopos 1, 2 e 3), com fórmulas documentadas |
| Créditos de carbono abatidos das emissões | Créditos mantidos em conta separada; nunca são deduzidos das emissões brutas |
| Previsões sem verificação de qualidade | Backtesting temporal obrigatório e comparação com baseline ingênuo antes da aprovação |
| Relatórios publicados com dados inconsistentes | Motor de validação que bloqueia a exportação para Power BI de qualquer análise `REJEITADO` |
| Receio de expor dados corporativos a IA em nuvem | LLM local via Ollama, com allowlist fechada de ferramentas e fallback determinístico offline |

---

## Prévia da Aplicação

![Dashboard principal do EcoBI](docs/images/ecobi-dashboard.png)

*Captura real da tela **Visão Executiva**, obtida em instância local isolada com a amostra sintética `tests/fixtures/samples/ecobi_varejo_piloto.csv` (24 meses de dados fictícios de varejo).*

Elementos visíveis na tela:

- **Barra lateral** com os 12 módulos agrupados em Estratégia, Análise, Governança e Operação.
- **Cabeçalho** com seleção de projeto e dataset, filtro de período, alternância de tema claro/escuro, consumo de RAM do processo em relação ao orçamento de 8.192 MB, status do LLM local e operador da sessão.
- **Faixa de status operacional**: aqui indica *Dados incompletos*, porque a amostra não contém todas as colunas necessárias para alguns indicadores e o sistema conclui uma análise parcial em vez de inventar valores.
- **Fluxo de governança** em oito etapas, de Projetos & LGPD até Power BI, com o estado de cada uma.
- **Cartões de KPI**: receita bruta, receita líquida e margem operacional, emissões brutas de GEE com créditos exibidos à parte, e qualidade dos dados com contagem de validações aprovadas/rejeitadas.
- **Gráficos** de qualidade dos dados, composição financeira mensal e emissões por escopo.

> [!NOTE]
> Outras telas (importação em lote, qualidade e dicionário, assistente IA, preditivo, simulador, validação, Power BI, auditoria, multiprojeto e agendador) estão documentadas com capturas no [Manual do Usuário](docs/manual_usuario_ecobi.md).

---

## Principais funcionalidades

### Projetos, sessão e LGPD
- Sessão de operador local com **consentimento LGPD obrigatório** e token com expiração.
- Projetos com setor, moeda e prazo de retenção; exclusão em cascata e expurgo LGPD (`POST /api/system/lgpd-purge`) que remove registros e arquivos residuais.

### Importação e processamento de planilhas
- Upload de arquivos **CSV** e **Excel `.xlsx`**, individual ou **em lote** (até 20 arquivos por padrão), com fila e acompanhamento por arquivo.
- Leitura de CSV em blocos (`ECOBI_CSV_CHUNK_SIZE`, padrão 10.000 linhas) e limites de tamanho, de entradas ZIP e de taxa de compressão para `.xlsx`.
- Detecção de dataset duplicado por hash, detecção de relacionamentos entre datasets e prévia com dados pessoais mascarados.

### Qualidade e reconhecimento de colunas
- Perfilamento de qualidade: tipos inferidos, nulos, duplicatas, inconsistências físicas e outliers (preservados e sinalizados, nunca descartados).
- Resolução de colunas em ordem de prioridade: **mapeamento salvo pelo usuário → nome canônico (PT) ou alias (EN) → sinônimos cadastrados → fallback temporal** (`ano_mes`, `mes`), com detecção de ambiguidades.
- Dicionário canônico com 30 campos nos domínios temporal, financeiro, operacional, organizacional, ambiental e GHG ([`docs/INDICATORS_DICTIONARY.md`](docs/INDICATORS_DICTIONARY.md)).

> [!NOTE]
> O reconhecimento de colunas é **determinístico**, baseado em normalização de cabeçalhos e tabelas de sinônimos, e não em um modelo de IA.

### Análise financeira e ESG
- Receita bruta e líquida, custos fixos, variáveis e totais, lucro e margem operacional, ROI e margem de contribuição.
- Indicadores operacionais e de economia circular: logística reversa, intensidade energética, consumo de água e gestão de resíduos.
- Inventário de emissões no padrão **GHG Protocol**: Escopo 1 (combustíveis), Escopo 2 (energia elétrica, com fatores do SIN publicados pelo MCTI) e Escopo 3, além de intensidade de carbono.
- **Análise parcial**: quando faltam colunas, os indicadores possíveis são calculados e os demais ficam marcados como indisponíveis (`analysis_status = "partial"`).
- Benchmarks de intensidade ESG para 6 setores econômicos.

### Modelagem preditiva
- Modelos `Ridge`, `RandomForestRegressor` e `LinearRegression` (scikit-learn) com divisão cronológica estrita e features calculadas apenas com dados do passado.
- Backtesting em janelas expansivas, comparação obrigatória contra baselines (ingênuo e média móvel) com MAE, RMSE, WAPE e viés, e intervalos de incerteza P10–P90.
- Bloqueio de séries com histórico insuficiente.
- Monitoramento de drift (PSI e degradação de WAPE) e recalibração assistida, com separação entre modelo incumbente, candidato e promovido.

### Simulador What-If
- Cenários com variação de custos, energia, combustível, demanda, logística e adoção de logística reversa.
- Saídas separadas entre valores históricos, previstos, cenário simulado e impactos observados.

### Assistente de IA local
- Integração com **Ollama** (`qwen3.5:4b` por padrão; `qwen3.5:9b` opcional, liberado apenas com memória livre suficiente).
- *Tool calling* restrito a uma **allowlist fechada de 6 ferramentas** (qualidade, KPIs financeiros/ESG, modelo preditivo, simulação, validação e geração de PBIP), com argumentos validados por Pydantic.
- Detecção de *prompt injection* e de código nos argumentos.
- **Fallback determinístico**: se o Ollama estiver indisponível, um roteador local auditado executa as mesmas ferramentas sem LLM.

### Validação e governança
- Motor de validação com parecer `APROVADO`, `APROVADO_COM_RESSALVAS` ou `REJEITADO` (critérios de consistência matemática, *data leakage*, superação do baseline, completude e consistência física).
- Trilha de auditoria por projeto, gestão de usuários com papéis e backups online do SQLite com assinatura HMAC-SHA256 e `PRAGMA integrity_check`.

### Power BI e relatórios
- Geração de projetos **Power BI (PBIP/PBIR)** em `.zip`: `model.bim` (compatibilityLevel 1567) com as tabelas `DimCalendario`, `FactOperacoesMensais`, `FactPrevisoes`, `FactSimulacoes` e `DimValidacao`, medidas DAX, quatro páginas de relatório, tema visual e CSVs reconciliados com os resultados do EcoBI.
- A geração é recusada para análises rejeitadas.

### Operação
- **Conectores somente leitura**: SQLite externo, PostgreSQL em modo `READ ONLY` e diretórios monitorados, com ingestão incremental e linhagem SHA-256.
- **Agendador local** para sincronização de conectores e backups.
- **Visão multiprojeto** com comparação e ranking de ecoeficiência.

---

## Arquitetura do Sistema

O EcoBI é um **monólito modular**: um único processo Python (FastAPI + Uvicorn) expõe a API REST em `/api/*`, serve a interface estática e executa os serviços de domínio. As relações abaixo foram levantadas com o grafo de dependências do código (Graphify) e confirmadas na fonte.

```mermaid
flowchart TB
    USER["Usuário / Analista"]

    subgraph CLIENT["Camada de apresentação — navegador"]
        UI["SPA em HTML, CSS e JavaScript<br/>index.html · app.js"]
        BATCH["Fila de importação em lote<br/>batch_import.js"]
        TOUR["Tutorial guiado<br/>onboarding.js"]
    end

    subgraph SERVER["Processo local — FastAPI + Uvicorn em 127.0.0.1"]
        MW["Middlewares de segurança<br/>Host, Origin, CORS, cabeçalhos"]
        API["API REST /api/*<br/>backend/main.py"]
        SEC["Sessões, RBAC, PII e anti-injection<br/>security.py"]
        MEM["Governança de memória<br/>memory_guard.py"]

        subgraph SERVICES["Serviços de domínio — backend/services"]
            DQ["Ingestão, qualidade e<br/>reconhecimento de colunas<br/>data_quality.py"]
            AN["Indicadores financeiros e ESG<br/>analytics.py · sin_emission_factors.py"]
            PR["Modelagem preditiva<br/>predictive.py"]
            DR["Drift e recalibração<br/>drift_monitor.py · recalibration.py"]
            SIM["Simulador What-If<br/>simulation.py"]
            VE["Motor de validação<br/>validation_engine.py"]
            LLM["Assistente IA com allowlist<br/>llm_agent.py"]
            PBI["Gerador PBIP/PBIR<br/>powerbi_generator.py"]
            CON["Conectores somente leitura<br/>connectors.py"]
            SCH["Agendador e backups<br/>scheduler.py"]
            MP["Visão multiprojeto<br/>multiproject.py"]
        end

        DBL["Camada de persistência<br/>database.py"]
    end

    DB[("SQLite WAL<br/>data/runtime/ecobi.db")]
    FS[("Arquivos locais<br/>datasets e exportações")]
    OLLAMA["Ollama local<br/>127.0.0.1:11434"]
    EXT[("Fontes externas<br/>SQLite · PostgreSQL · diretórios")]
    PBID["Power BI Desktop"]

    USER --> UI
    UI --> BATCH
    UI --> TOUR
    UI -->|"HTTP + token de sessão"| MW
    MW --> API
    API --> SEC
    API --> MEM
    API --> DQ
    API --> AN
    API --> PR
    API --> SIM
    API --> VE
    API --> LLM
    API --> PBI
    API --> CON
    API --> SCH
    API --> MP
    API --> DR

    DQ --> AN
    AN --> VE
    PR --> VE
    SIM --> VE
    VE -->|"bloqueia REJEITADO"| PBI
    LLM -->|"6 ferramentas autorizadas"| DQ
    LLM --> AN
    LLM --> PR
    LLM --> SIM
    LLM --> VE
    LLM --> PBI
    LLM -.->|"opcional, com fallback"| OLLAMA
    CON --> EXT
    SCH --> CON

    DQ --> DBL
    AN --> DBL
    PR --> DBL
    VE --> DBL
    PBI --> DBL
    DBL --> DB
    DQ --> FS
    PBI --> FS
    FS -->|".zip PBIP"| PBID
```

### Responsabilidades das camadas

| Camada | Componentes | Responsabilidade |
|---|---|---|
| Apresentação | `frontend/index.html`, `app.js`, `batch_import.js`, `onboarding.js`, `styles.css`, `tokens.css` | SPA sem framework com 12 telas, gráficos em SVG, tema claro/escuro e tutorial interativo |
| Entrada e segurança | `backend/main.py`, `backend/security.py` | Rotas REST, validação de payloads com Pydantic, autenticação por token, RBAC, restrição a loopback e cabeçalhos de segurança |
| Domínio | `backend/services/*` | Regras de qualidade, indicadores, previsão, simulação, validação, IA, Power BI, conectores e agendamento |
| Recursos | `backend/memory_guard.py`, `backend/config.py` | Orçamento de RAM via `psutil`, semáforo de execução do LLM e configuração por variáveis de ambiente |
| Persistência | `backend/database.py` | SQLite em modo WAL com chaves estrangeiras, 6 migrações versionadas e 23 tabelas, incluindo auditoria |
| Inicialização | `start.ps1`, `start.bat`, `scripts/` | Criação do ambiente virtual, migrações, bootstrap opcional do Ollama, health check e abertura do navegador |

### Fluxo de dados: da planilha aos indicadores

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant W as Interface web
    participant A as API FastAPI
    participant Q as Qualidade e mapeamento
    participant F as Analytics financeiro/ESG
    participant V as Validation Engine
    participant P as Gerador Power BI
    participant D as SQLite

    U->>W: Inicia sessão com consentimento LGPD
    W->>A: POST /api/auth/session
    U->>W: Cria projeto e envia CSV/XLSX
    W->>A: POST /api/projects/{id}/datasets/upload
    A->>Q: Valida integridade, lê em blocos e perfila
    Q->>D: Dataset, relatório de qualidade e auditoria
    U->>W: Revisa o dicionário e ajusta mapeamentos
    W->>A: POST /api/projects/{id}/quality
    W->>A: POST /api/projects/{id}/analyze/financial-esg
    A->>F: Resolve colunas canônicas e calcula KPIs
    F->>D: Resultado completo ou parcial
    W->>A: POST /api/projects/{id}/validations
    A->>V: Audita a análise
    V->>D: APROVADO, APROVADO_COM_RESSALVAS ou REJEITADO
    W->>A: POST /api/projects/{id}/powerbi/generate
    A->>P: Gera PBIP somente sem análises rejeitadas
    P-->>W: Pacote .zip para download
    W-->>U: Dashboard executivo atualizado
```

---

## Fluxo de funcionamento

1. **Sessão** — o operador informa nome e e-mail e aceita o termo LGPD. O backend emite um token de sessão (cookie `HttpOnly` e cabeçalho `Authorization`).
2. **Projeto** — cria-se um projeto com setor, moeda e prazo de retenção dos dados.
3. **Importação** — um ou vários arquivos CSV/XLSX são enviados. Cada arquivo passa por validação de extensão, tamanho e estrutura, verificação de duplicidade e leitura em blocos.
4. **Qualidade e schema** — o sistema perfila os dados, propõe o mapeamento das colunas para o dicionário canônico e permite ajustar e salvar o mapeamento.
5. **Análises** — com o dataset ativo, o usuário executa a análise financeira/ESG, treina o modelo preditivo e simula cenários. O assistente de IA pode acionar essas mesmas ferramentas a partir de perguntas em linguagem natural.
6. **Validação** — cada análise recebe um parecer do motor de validação, registrado na auditoria.
7. **Publicação** — análises aprovadas (ou aprovadas com ressalvas) podem ser exportadas como projeto Power BI; análises rejeitadas são bloqueadas.
8. **Acompanhamento** — a Visão Executiva consolida KPIs, qualidade, emissões e o estado de cada etapa; o painel multiprojeto compara projetos e o agendador automatiza sincronizações e backups.

---

## Tecnologias utilizadas

| Tecnologia | Utilização |
|---|---|
| Python 3.11+ | Linguagem do backend, scripts de inicialização e testes (verificado com Python 3.13) |
| FastAPI 0.163 | API REST, injeção de dependências de sessão e validação de requisições |
| Uvicorn 0.54 | Servidor ASGI em `127.0.0.1` |
| Pydantic 2 | Modelos de requisição e validação dos argumentos das ferramentas do assistente |
| python-multipart | Upload de arquivos via `multipart/form-data` |
| pandas 3 e NumPy 2 | Leitura de planilhas, perfilamento e cálculo de indicadores |
| openpyxl | Leitura de arquivos `.xlsx` |
| scikit-learn 1.9 | Modelos preditivos (`Ridge`, `RandomForestRegressor`, `LinearRegression`) e métricas |
| SQLite 3 | Persistência local em modo WAL, migrações versionadas e auditoria |
| psutil | Medição de RAM, gate do modelo 9B e verificação de sockets em loopback |
| httpx | Cliente HTTP para a API local do Ollama |
| Ollama | Execução local do LLM `qwen3.5:4b` (opcional, com fallback determinístico) |
| HTML5, CSS3 e JavaScript | Interface web sem framework, gráficos em SVG e design tokens |
| Power BI (PBIP/PBIR) | Formato de saída dos projetos de relatório gerados |
| pytest e pytest-asyncio | Testes automatizados do backend |
| Node.js (`node:test`) | Testes dos scripts do frontend |
| PyInstaller | Empacotamento opcional em executável Windows (`ecobi.spec`) |
| PowerShell e Batch | Launchers `start.ps1`/`start.bat` e bootstrap do Ollama |

---

## Estrutura de diretórios

```text
EcoBI/
├── backend/
│   ├── main.py                  # Aplicação FastAPI: rotas /api/*, middlewares e arquivos estáticos
│   ├── config.py                # Configuração por variáveis de ambiente e limites operacionais
│   ├── database.py              # SQLite WAL, migrações 001–006, CRUD, auditoria e backups
│   ├── security.py              # Sessões, RBAC, mascaramento de PII, anti-injection, path traversal
│   ├── memory_guard.py          # Orçamento de RAM e semáforos de LLM e upload
│   └── services/
│       ├── data_quality.py      # Ingestão, validação de arquivos, qualidade e dicionário canônico
│       ├── analytics.py         # Indicadores financeiros, ESG e GHG Protocol
│       ├── sin_emission_factors.py  # Fatores de emissão do SIN (MCTI)
│       ├── predictive.py        # Modelos temporais, backtesting e baselines
│       ├── drift_monitor.py     # Drift (PSI) e degradação de WAPE
│       ├── recalibration.py     # Recalibração assistida de modelos
│       ├── simulation.py        # Cenários What-If
│       ├── validation_engine.py # Pareceres e portão de publicação
│       ├── llm_agent.py         # Assistente Ollama com allowlist e fallback
│       ├── lora_evaluator.py    # Avaliação experimental de adaptadores LoRA
│       ├── powerbi_generator.py # Geração e validação de projetos PBIP/PBIR
│       ├── connectors.py        # Conectores SQLite, PostgreSQL e diretórios
│       ├── scheduler.py         # Agendador local de jobs
│       └── multiproject.py      # Consolidação e ranking multiprojeto
├── frontend/
│   ├── index.html               # Estrutura das 12 telas
│   ├── app.js                   # Estado, chamadas à API e renderização
│   ├── batch_import.js          # Fila de importação em lote
│   ├── onboarding.js            # Tutorial interativo
│   ├── styles.css · tokens.css  # Design system e tokens de cor/tipografia
│   └── assets/branding/         # Logotipo
├── scripts/
│   ├── ecobi_launcher.py        # Launcher: diretórios, migrações, Ollama, Uvicorn e health check
│   ├── start_ecobi.ps1 · .bat   # Criação do .venv e chamada ao launcher
│   └── ollama_bootstrap.ps1     # Instalação assistida do Ollama e do modelo
├── tests/                       # Testes pytest, testes Node do frontend e amostras sintéticas
├── docs/                        # Manual do usuário, dicionário de indicadores, guias e imagens
├── .specs/                      # Especificações, decisões e evidências (metodologia TLC)
├── start.ps1 · start.bat        # Pontos de entrada recomendados no Windows
├── requirements.txt             # Dependências de execução
├── requirements-dev.txt         # Dependências de teste e empacotamento
├── ecobi.spec                   # Especificação do PyInstaller
└── .env.example                 # Referência das variáveis de ambiente
```

Diretórios gerados em tempo de execução, como `data/` e `.venv/`, não são versionados.

---

## Instalação e execução

### Pré-requisitos

- **Windows 10/11** com PowerShell (os launchers do projeto são para Windows).
- **Python 3.11 ou superior** disponível como `py -3` ou `python`.
- **Opcional:** [Ollama](https://ollama.com/) com o modelo `qwen3.5:4b` para o assistente com LLM. Sem ele, o assistente usa o modo determinístico.
- **Opcional:** [Power BI Desktop](https://powerbi.microsoft.com/desktop/) para abrir os projetos `.pbip` gerados.
- Recomendado: 8 GB de RAM livres para o EcoBI.

### 1. Clonar o repositório

```powershell
git clone <url-do-repositorio> EcoBI
cd EcoBI
```

### 2. Iniciar com o launcher (recomendado)

```powershell
.\start.ps1
```

Ou dê um duplo clique em `start.bat`. O launcher:

1. usa o `.venv` do projeto ou cria um, instalando `requirements.txt`;
2. cria `data/` e aplica as migrações do banco SQLite em `data/runtime/ecobi.db`;
3. verifica o Ollama e o modelo padrão, oferecendo instalação somente com sua confirmação;
4. inicia o servidor, aguarda `/api/health` e abre o navegador.

Opções úteis:

| Comando | Efeito |
|---|---|
| `.\start.ps1 -NoBrowser` | Inicia sem abrir o navegador |
| `.\start.ps1 -Port 8080` | Usa outra porta local |
| `.\start.ps1 -CheckOnly` | Valida o ambiente e encerra |
| `.\start.ps1 -AutoApprove` | Autoriza instalação do Ollama e download do modelo sem perguntar |

Acesse **http://127.0.0.1:8000**. A documentação interativa da API fica em **http://127.0.0.1:8000/docs**.

### 3. Execução manual (alternativa)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\ecobi_launcher.py --no-browser
```

Para desenvolvimento, também é possível subir apenas o servidor ASGI:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

> [!IMPORTANT]
> O servidor aceita conexões apenas em `127.0.0.1`/`localhost`. Requisições `POST`, `PUT`, `PATCH` e `DELETE` exigem o cabeçalho `Origin` local, que o navegador envia automaticamente; clientes como `curl` precisam informá-lo explicitamente.

### 4. Primeiro uso

1. Informe nome e e-mail e aceite o termo LGPD.
2. Crie um projeto em **Projetos & LGPD**.
3. Em **Importação de Dados**, envie uma planilha. Para testar, use as amostras sintéticas em `tests/fixtures/samples/`.
4. Revise o mapeamento em **Qualidade & Schema** e execute as análises.

### Banco de dados

Não há preparação manual: o SQLite é criado e migrado automaticamente na primeira inicialização (launcher ou evento de startup da API).

---

## Configuração de ambiente

A configuração é lida de **variáveis de ambiente do processo**. O arquivo [`.env.example`](.env.example) serve como referência dos nomes e valores padrão; ele **não é carregado automaticamente**. Defina as variáveis na sessão antes de iniciar, por exemplo:

```powershell
$env:ECOBI_LOCAL_SECRET = "troque-por-um-segredo-local-longo"
$env:ECOBI_MAX_UPLOAD_FILE_SIZE_MB = "50"
.\start.ps1
```

| Variável | Padrão | Descrição |
|---|---|---|
| `ECOBI_PORT` | `8000` | Porta HTTP local (o host é fixo em `127.0.0.1`) |
| `ECOBI_DB_PATH` | `data/runtime/ecobi.db` | Caminho do banco SQLite* |
| `ECOBI_DATA_DIR` | `data/runtime` | Diretório de dados de execução |
| `ECOBI_EXPORTS_DIR` | `data/powerbi_exports` | Saída dos pacotes Power BI |
| `ECOBI_MAX_RAM_MB` | `8192` | Orçamento de memória do processo |
| `ECOBI_WARNING_RAM_MB` | `7168` | Limite de alerta de memória |
| `ECOBI_CSV_CHUNK_SIZE` | `10000` | Linhas por bloco na leitura de CSV |
| `ECOBI_MAX_UPLOAD_FILE_SIZE_MB` | `50` | Tamanho máximo por arquivo |
| `ECOBI_MAX_BATCH_UPLOAD_FILES` | `20` | Arquivos por lote |
| `ECOBI_MAX_UPLOAD_CONCURRENCY` | `2` | Uploads processados em paralelo (1 a 4) |
| `ECOBI_OLLAMA_URL` | `http://127.0.0.1:11434` | Endpoint local do Ollama |
| `ECOBI_DEFAULT_MODEL` | `qwen3.5:4b` | Modelo padrão do assistente |
| `ECOBI_ADVANCED_MODEL` | `qwen3.5:9b` | Modelo opcional, condicionado à memória livre |
| `ECOBI_LLM_NUM_CTX` · `ECOBI_LLM_KEEP_ALIVE` · `ECOBI_LLM_TIMEOUT_SECONDS` | `4096` · `5m` · `60` | Parâmetros de inferência |
| `ECOBI_LOCAL_SECRET` | valor de desenvolvimento | Segredo para assinatura de backups e pseudonimização — **troque em uso real** |
| `ECOBI_DEFAULT_RETENTION_DAYS` | `365` | Retenção padrão dos projetos |
| `ECOBI_MASK_PII` | `true` | Mascaramento de dados pessoais nas prévias |
| `ECOBI_BLOCK_EXTERNAL_AI` | `true` | Consta em `.env.example` como referência, mas o bloqueio é imposto por constante fixa (`BLOCK_EXTERNAL_AI = True`) em `backend/config.py` e não pode ser desativado por ambiente |
| `ECOBI_CONNECTOR_ALLOWED_ROOTS` | — | Diretórios permitidos para conectores de pasta (separados por `;`) |

\* Ao usar o launcher, o banco é sempre `data/runtime/ecobi.db` dentro da pasta do projeto.

> [!CAUTION]
> Nunca versione arquivos `.env` nem credenciais de conectores. O `.gitignore` já exclui `.env`, bancos `*.db` e `data/runtime/`.

---

## Segurança e validação

Mecanismos implementados no código:

**Rede e requisições**
- Servidor restrito a loopback; o startup falha se o processo estiver escutando fora de `127.0.0.1`.
- `TrustedHostMiddleware`, CORS limitado às origens locais e middleware próprio que rejeita `Host`/`Origin` não locais, requisições *cross-site* e métodos de escrita sem `Origin`.
- Cabeçalhos `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` e `Cache-Control: no-store` na API.

**Autenticação e autorização**
- Sessões com token aleatório (`secrets.token_urlsafe`), expiração e revogação; aceitas via `Authorization: Bearer`, `X-Session-Token` ou cookie `HttpOnly`/`SameSite=Lax`.
- RBAC com os papéis `admin`, `analyst`, `validator` e `viewer`. O login pela interface cria sessões `analyst`.

**Dados e privacidade**
- Detecção e mascaramento de CPF, CNPJ, e-mail e telefone; expurgo LGPD com remoção de arquivos residuais.
- Proteção contra *path traversal* em nomes de arquivos e saneamento de nomes enviados.
- Validação de arquivos `.xlsx` contra ZIP bombs (número de entradas, tamanho descompactado e taxa de compressão).
- Credenciais em URLs PostgreSQL são mascaradas em logs; conectores operam somente em leitura.

**IA**
- Bloqueio de URLs de IA externas, allowlist de 6 ferramentas, validação Pydantic dos argumentos, detecção de *prompt injection* e execução serializada do LLM.

**Validação analítica**
- Pareceres do Validation Engine e bloqueio de exportação de análises rejeitadas.
- Reconciliação dos CSVs exportados para o Power BI com os resultados calculados.

> [!WARNING]
> O EcoBI foi projetado para uso local em uma única estação. Não há registro de auditoria de segurança independente; não exponha o serviço em rede sem uma revisão própria.

---

## Testes

| Ferramenta | Escopo |
|---|---|
| pytest | Backend: API, segurança, qualidade, analytics, preditivo, simulação, validação, Power BI, conectores, agendador, launcher e resiliência |
| node:test | Frontend: fila de importação em lote, tutorial, contraste do gráfico preditivo e fluxos de operação real |

```powershell
# Dependências de teste
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Backend
.\.venv\Scripts\python.exe -m pytest -q

# Frontend
node --test tests/frontend/batch_import.test.cjs tests/frontend/onboarding.test.cjs tests/frontend/predictive_chart_contrast.test.cjs tests/frontend/real_operation.test.cjs
```

Os testes do backend usam banco SQLite e diretórios temporários isolados (`tests/conftest.py`). As amostras sintéticas ficam em `tests/fixtures/samples/` e podem ser regeneradas com `generate_samples.py`.

**Resultado verificado em 01/12/2026** (Windows, Python 3.13.2, Node.js 24.20.0):

- Backend (pytest): **138 testes aprovados, 0 falhas** (1 aviso de depreciação do Starlette/TestClient sobre `httpx`).
- Frontend (`node:test`): **19 testes aprovados, 0 falhas**.

> [!NOTE]
> Alguns testes consultam as conexões de rede do processo via `psutil`. Em ambientes que bloqueiam essa consulta (sandboxes, contêineres restritos), eles falham com `GetExtendedTcpTable failed`, o que indica uma limitação do ambiente e não do código.

---

## Documentação complementar

| Documento | Conteúdo |
|---|---|
| [Manual do Usuário (PDF)](docs/manual_usuario_ecobi.pdf) · [Markdown](docs/manual_usuario_ecobi.md) | Passo a passo de todas as telas, com capturas |
| [Dicionário de Indicadores](docs/INDICATORS_DICTIONARY.md) | Fórmulas, unidades e regras de cada KPI |
| [Implantação no Windows](docs/windows_deployment.md) | Operação, empacotamento e solução de problemas |
| [Regressão de sessão](docs/authentication_session_regression.md) | Registro técnico do fluxo de autenticação |
| [`.specs/`](.specs/) | Especificações, decisões de projeto e evidências de verificação |

---

## Roadmap

O que segue **não está implementado**; são próximos passos coerentes com o estado atual e com limitações registradas no projeto.

- [ ] Incluir o driver PostgreSQL (`psycopg2`) nas dependências opcionais e validar o conector com um servidor corporativo real.
- [ ] Homologar o EcoBI com dados corporativos reais, além das amostras sintéticas.
- [ ] Validar uma instalação limpa em máquina virtual Windows sem Ollama pré-instalado.
- [ ] Oferecer scripts de inicialização para Linux e macOS (hoje os launchers são exclusivos do Windows).
- [ ] Carregar automaticamente um arquivo `.env` local, alinhando o comportamento ao `.env.example`.
- [ ] Definir e publicar a licença do projeto.

---

## Licença

A licença do projeto **ainda não foi definida**: não há arquivo `LICENSE` no repositório. Até que uma licença seja publicada, todos os direitos são reservados aos autores.

<div align="center">

<sub>EcoBI Intelligence · inteligência financeira e ESG, local-first.</sub>

</div>
