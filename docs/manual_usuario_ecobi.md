# Manual do Usuário — EcoBI Intelligence

**Guia de utilização da plataforma**  
*Onde nasce o Sustentável.*  
**Versão da Plataforma:** 1.0.0 · **Data de geração:** 28/11/2026

---

## Sumário

- [Capítulo 1 — Conhecendo a EcoBI Intelligence](#cap-01)
- [Capítulo 2 — Requisitos e preparação do ambiente](#cap-02)
- [Capítulo 3 — Como iniciar o sistema](#cap-03)
- [Capítulo 4 — Primeiro acesso e identificação do operador](#cap-04)
- [Capítulo 5 — Conhecendo a interface](#cap-05)
- [Capítulo 6 — Criando um projeto empresarial](#cap-06)
- [Capítulo 7 — Importando dados empresariais](#cap-07)
- [Capítulo 8 — Qualidade dos dados e dicionário canônico](#cap-08)
- [Capítulo 9 — Dashboard e Visão Executiva](#cap-09)
- [Capítulo 10 — Análises Financeiras, ESG e GHG Protocol](#cap-10)
- [Capítulo 11 — Assistente de Inteligência Artificial](#cap-11)
- [Capítulo 12 — Análises preditivas](#cap-12)
- [Capítulo 13 — Simulador What-If](#cap-13)
- [Capítulo 14 — Validação e governança](#cap-14)
- [Capítulo 15 — Relatórios Power BI](#cap-15)
- [Capítulo 16 — Auditoria, Sistema e LGPD](#cap-16)
- [Capítulo 17 — Dashboard Multiprojeto](#cap-17)
- [Capítulo 18 — Automações e Agendador](#cap-18)
- [Capítulo 19 — Solução de problemas](#cap-19)
- [Capítulo 20 — Boas práticas de utilização](#cap-20)

---

## <a id="cap-01"></a>Capítulo 1 — Conhecendo a EcoBI Intelligence

A **EcoBI Intelligence** é uma plataforma corporativa **local-first** de gestão analítica desenvolvida para unir **desempenho financeiro** e **inteligência ambiental (ESG / GHG Protocol)** no mesmo ambiente de trabalho. Todos os dados da empresa são processados localmente na máquina ou servidor interno do cliente, em banco SQLite transacional, sem envio de planilhas, contratos ou informações financeiras para nuvens externas de Inteligência Artificial.

### Qual problema a plataforma resolve

Pequenas, médias empresas e áreas financeiras ou de sustentabilidade costumam enfrentar três gargalos recorrentes:

1. **Planilhas fragmentadas:** dados de faturamento, custos, energia elétrica, combustíveis, água, transporte e resíduos ficam espalhados em arquivos desconexos.
2. **Risco de números inconsistentes ou "caixas-pretas":** relatórios elaborados manualmente dificultam a auditoria da origem de cada indicador e misturam emissões brutas com créditos de carbono.
3. **Dependência de serviços externos pagos ou em nuvem:** soluções tradicionais exigem upload de bases sensíveis para provedores externos ou infraestrutura complexa.

A EcoBI Intelligence centraliza a ingestão das planilhas da própria organização, audita automaticamente a qualidade dos dados, calcula indicadores determinísticos em Python/Pandas, treina modelos preditivos temporais quando há histórico suficiente, simula cenários condicionais (*What-If*) e exporta projetos nativos do Microsoft Power BI (`.pbip` / `.pbir`).

### Para quem foi desenvolvida

- **Gestores e diretores** que precisam acompanhar faturamento, margens, custos e emissões em painéis executivos rastreáveis.
- **Analistas financeiros, operacionais e ESG** que consolidam planilhas mensais, validam inconsistências e geram relatórios para Power BI Desktop.
- **Pequenas empresas e startups** que buscam governança de dados, aderência ao GHG Protocol e previsões quantitativas sem custos de nuvem.

### Como integra IA e Business Intelligence com rigor determinístico

Na EcoBI Intelligence, **a Inteligência Artificial nunca inventa números nem executa cálculos matemáticos livres**. O modelo de linguagem local (via Ollama) atua apenas interpretando a pergunta do usuário e selecionando uma dentre **6 ferramentas Python oficiais e validadas**. Todos os números exibidos nos painéis, simulações, previsões e arquivos Power BI provêm de motores determinísticos executados sobre os dados reais importados e ficam registrados na trilha de auditoria.

> **Diferença entre a consultoria EcoBI e a plataforma EcoBI Intelligence:**  
> A **consultoria EcoBI** compreende os serviços especializados de diagnóstico estratégico, estruturação de processos, inventários corporativos e acompanhamento executivo conduzidos pela equipe da EcoBI. Já a **plataforma EcoBI Intelligence** é o software operacional local instalado no ambiente do cliente para ingestão contínua de dados, cálculos recorrentes, validações governadas e exportação para BI.

---

## <a id="cap-02"></a>Capítulo 2 — Requisitos e preparação do ambiente

A EcoBI Intelligence foi arquitetada para rodar integralmente na estação de trabalho do usuário sob um teto estrito de memória RAM de **até 8 GB (8.192 MB)** destinados ao processo da aplicação.

### Requisitos obrigatórios de operação

| Componente | Especificação suportada na versão atual | Observações |
| :--- | :--- | :--- |
| **Sistema operacional** | Microsoft Windows 10 / 11 (64 bits) | Ambiente principal de empacotamento e scripts de inicialização (`.bat` / `.ps1`). |
| **Python e ambiente virtual** | Python 3.11 ou superior (testado em 3.13) | Recomendado uso isolado via `.venv` criado na raiz do projeto. |
| **Dependências Python** | Listadas em `requirements.txt` | FastAPI, Uvicorn, Pandas, OpenPyXL, Scikit-learn, Pydantic, psutil, httpx. |
| **Banco de dados local** | SQLite 3 embarcado (`data/runtime/ecobi.db`) | Modo transacional `WAL` (*Write-Ahead Logging*) e `foreign_keys = ON`. Não exige instalação separada de servidor de banco. |
| **Navegador web** | Google Chrome, Microsoft Edge ou equivalente atualizado | Interface servida localmente em `http://127.0.0.1:8000/`. |
| **Memória RAM** | 8 GB disponíveis para o EcoBI (16 GB no host recomendados se usar Power BI Desktop ou LLM local simultaneamente) | Monitorada em tempo real na barra superior via `psutil`. |

### Funcionamento Local-First

Ao iniciar o sistema, o backend FastAPI atua exclusivamente em `127.0.0.1` (*loopback* local) e bloqueia chamadas a APIs externas de IA em nuvem (`BLOCK_EXTERNAL_AI = True`). Os datasets importados, relatórios Power BI e snapshots de backup são armazenados localmente dentro do diretório `data/` da instalação.

### Dependências opcionais e o que funciona sem elas

| Dependência opcional | Quando é necessária | O que continua funcionando normalmente sem ela |
| :--- | :--- | :--- |
| **Ollama** (`127.0.0.1:11434`, modelo padrão `qwen3.5:4b` e avançado opcional `qwen3.5:9b`) | Quando o operador deseja enviar perguntas em linguagem natural ao Assistente IA com interpretação de texto pelo LLM local. | **Todo o sistema continua operacional.** Sem o Ollama ativo, o Assistente aciona automaticamente o roteador determinístico local (`_deterministic_local_router`), além de todas as análises, previsões, simulações, validações e exportações funcionarem normalmente pela interface. |
| **Microsoft Power BI Desktop (Windows)** | Para abrir, visualizar interativamente e publicar visualmente os pacotes `.pbip` / `.pbir` gerados. | A plataforma gera, reconcilia numericamente e empacota o arquivo `.zip` completo do projeto Power BI (`.pbip`, `.pbir`, `model.bim`, `report.json`, CSVs e `metadata.json`) sem precisar do Power BI Desktop instalado. |
| **Driver PostgreSQL** (`psycopg2` / `psycopg`) | Somente ao cadastrar conectores corporativos do tipo `postgresql_readonly` conectados a uma instância PostgreSQL real em rede. | A importação manual de `.csv` e `.xlsx`, bem como conectores de diretório monitorado (`watched_directory`) e SQLite externo (`sqlite_external`), funcionam nativamente sem esse driver. |

> **Dica de preparação:** Caso vá instalar as dependências pela primeira vez, abra um terminal PowerShell na pasta raiz do EcoBI e execute `python -m venv .venv` seguido de `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

---

## <a id="cap-03"></a>Capítulo 3 — Como iniciar o sistema

### Passo a passo para iniciar a plataforma

1. **Abra a pasta de instalação do EcoBI** no Windows (onde estão localizados `backend/`, `frontend/`, `scripts/` e `.venv/`).
2. **Inicie pelo script automatizado recomendado:** clique com o botão direito em `scripts/start_ecobi.ps1` e selecione **Executar com PowerShell** (ou execute no terminal `.\scripts\start_ecobi.ps1`). Também está disponível o atalho `scripts/start_ecobi.bat`.
3. **Alternativa manual pelo terminal PowerShell:** caso prefira subir o servidor diretamente, abra o PowerShell na raiz do repositório e execute o comando abaixo e, em seguida, acesse `http://127.0.0.1:8000/` no Google Chrome ou Microsoft Edge:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Como confirmar que o servidor está funcionando

- No terminal, serão exibidas as mensagens de inicialização do Uvicorn indicando `Application startup complete.` e escuta em `http://127.0.0.1:8000`.
- O endpoint de diagnóstico rápido `/api/health` responde status HTTP `200 OK`.
- No navegador, o logotipo **EcoBI Intelligence**, a barra lateral de navegação e a janela inicial de sessão local são exibidos sem mensagens de erro de conexão.

### Como encerrar o servidor corretamente

- Retorne à janela do terminal onde o servidor está rodando e pressione **`Ctrl + C`** uma vez.
- Aguarde a finalização limpa dos processos em segundo plano e o fechamento das conexões SQLite WAL antes de fechar o terminal ou desligar o computador. Nunca feche abruptamente o computador durante uma gravação em lote ou criação de backup.

### Erros mais comuns na inicialização

- **`.venv\Scripts\python.exe` não encontrado:** o ambiente virtual ainda não foi criado ou está em outra pasta. Execute `python -m venv .venv` e instale `requirements.txt`.
- **Porta 8000 ocupada (`address already in use`):** outra instância do EcoBI ou outro programa já utiliza a porta `8000`. Feche a instância anterior ou inicie temporariamente em outra porta (`--port 8001`).
- **Política de execução de scripts bloqueada no PowerShell:** caso o Windows bloqueie `start_ecobi.ps1`, execute `powershell -ExecutionPolicy Bypass -File .\scripts\start_ecobi.ps1` ou use o comando `uvicorn` diretamente.

---

## <a id="cap-04"></a>Capítulo 4 — Primeiro acesso e identificação do operador

Ao abrir a EcoBI Intelligence pela primeira vez (ou sem uma sessão local salva no navegador), o sistema exibe automaticamente o modal **Sessão Local & Consentimento LGPD** (`POST /api/auth/session`). Não existe login automático com usuário fictício.

![Modal de Sessão Local e Consentimento LGPD](../docs/assets/manual/01_modal_sessao.png)

### Como iniciar sua sessão local

1. **Nome do Operador `(1)`:** informe seu nome completo corporativo (ex.: nome do analista ou gestor responsável pelas operações). Esse nome será gravado em cada evento de auditoria.
2. **E-mail Corporativo `(2)`:** informe o endereço de e-mail institucional do operador.
3. **Consentimento LGPD `(3)`:** mantenha marcada a declaração de ciência de que os dados corporativos são processados exclusivamente em ambiente local, com mascaramento de dados pessoais (PII) e trilha de auditoria conforme a Lei nº 13.709/2018 (LGPD).
4. **Iniciar Sessão Segura `(4)`:** clique no botão amarelo para autenticar a sessão no navegador (`localStorage`) e liberar os módulos da plataforma.

### Contexto do operador e papel padrão

- Toda sessão iniciada pela interface web recebe o papel **`analyst`** (Analista ESG/Dados), suficiente para criar projetos, importar arquivos, mapear variáveis, executar análises, simular cenários, validar laudos e exportar pacotes Power BI.
- Caso o usuário retorne no mesmo navegador com nome e e-mail salvos e o token anterior expire, o sistema renova a sessão usando os dados reais desse operador.
- Para trocar de operador ou encerrar o contexto atual no navegador, clique no botão com o nome do operador no canto superior direito da Topbar para reabrir o modal e registrar uma nova sessão, ou limpe os dados de sessão do navegador.

> **Nota de transparência sobre controle de acesso:**  
> A sessão local de operador identifica quem está operando o ambiente para fins de rastreabilidade e auditoria LGPD. Ela **não substitui** um provedor corporativo completo de autenticação multiusuário (como SSO/OAuth2 ou isolamento multi-tenant com senhas individuais em rede aberta). Papéis administrativos adicionais (`admin`, `validator`, `viewer`) pertencem à tabela local de usuários provisionados no banco.

---

## <a id="cap-05"></a>Capítulo 5 — Conhecendo a interface

Após autenticar a sessão, a plataforma abre a tela inicial dividida em três áreas estruturais: **Sidebar** (menu lateral à esquerda), **Topbar** (barra de controle no topo) e **Workspace** (área central de trabalho).

![Interface Principal — Dashboard Inicial Limpo](../docs/assets/manual/02_dashboard_vazio.png)

### Elementos principais da interface

- **`(1)` Sidebar (Menu Lateral):** organiza os 12 módulos em quatro grupos de governança — *Estratégia* (Visão Executiva, Projetos & LGPD, Importação de Dados), *Análise* (Qualidade & Schema, Assistente IA & ESG, Resultados Preditivos, Simulador What-If), *Governança* (Validação, Relatórios Power BI, Histórico, Auditoria e Sistema) e *Operação* (Dashboard Multiprojeto, Automações & Agendador). No rodapé há o botão **Ajuda e tutorial** para reabrir o guia interativo a qualquer momento, e no topo o logotipo funciona como botão para recolher ou expandir o menu.
- **`(2)` Topbar — Seletores e Filtros Globais:** exibe o título da tela ativa, o botão **`?`** (ajuda contextual do módulo), os seletores suspensos de **Projeto** e **Dataset** ativos, a **Busca Global** (para localizar módulos, projetos ou datasets por palavra-chave) e os campos opcionais **Período inicial** / **Período final** (aplicados à próxima análise Financeira/ESG caso queira filtrar um recorte específico de datas).
- **`(3)` Topbar — Tema, Memória RAM e Ollama:**
  - **Alternância Light / Dark:** botão com ícone de lua/sol para alternar entre o modo claro institucional e o modo escuro (`#101522` e amarelo `#F2C230`).
  - **Indicador de Memória RAM (`RAM ECOBI`):** exibe em tempo real os megabytes utilizados pelo processo frente ao limite de `8192 MB`.
  - **Estado do Ollama (`LLM LOCAL`):** indica se o serviço local de IA está conectado (ponto verde e nome do modelo, como `qwen3.5:4b`) ou offline (modo determinístico ativo).
- **`(4)` Topbar — Contexto da Sessão:** mostra o nome e o papel (`ANALYST`) do operador conectado. Clicar nesse botão reabre o modal de sessão.
- **Workspace:** área central que renderiza o módulo selecionado. Em ambiente recém-limpo, todas as visões apresentam estados vazios claros orientando o primeiro passo real.

---

## <a id="cap-06"></a>Capítulo 6 — Criando um projeto empresarial

Na EcoBI Intelligence, todo trabalho é organizado dentro de um **Projeto Analítico**. Manter projetos separados por empresa, unidade de negócio, filial ou exercício evita mistura de moedas, séries históricas incompatíveis e relatórios misturados.

![Gerenciamento de Projetos Corporativos](../docs/assets/manual/03_projetos.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Como criar e selecionar seu projeto

1. Na Sidebar, clique em **Projetos & LGPD**.
2. Preencha o formulário **Novo Projeto Analítico `(1)`**:
   - **Nome do Projeto** *(obrigatório)*: nome identificador da unidade ou empresa (ex.: *Operação Industrial 2026*).
   - **Setor Empresarial** *(obrigatório)*: selecione entre *Varejo / E-commerce Sustentável*, *Indústria & Manufatura*, *Logística & Transporte*, *Energia & Utilities* ou *Agronegócio & Alimentos*.
   - **Moeda Base**: `BRL (R$)`, `USD ($)` ou `EUR (€)`.
   - **Retenção de Dados LGPD (Dias)** *(obrigatório)*: prazo em dias (ex.: `365`) após o qual o projeto fica elegível para rotinas de expurgo LGPD.
   - **Descrição e Escopo Metodológico** *(opcional)*: registro textual das unidades e objetivos contemplados.
3. Clique em **Criar Projeto Analítico**. O projeto recém-criado passa automaticamente a ser o **Projeto Ativo** na Topbar.
4. Na lista à direita **`(2)`**, você pode filtrar projetos por texto ou setor e utilizar os botões de ação de cada cartão **`(3)`**:
   - **Selecionar Projeto / Projeto Selecionado:** alterna o projeto ativo em toda a plataforma.
   - **Importar Dados:** seleciona o projeto e leva diretamente para a tela de upload.
   - **Excluir (LGPD):** remove permanentemente o projeto, seus datasets, análises, laudos e arquivos físicos vinculados (ação transacional irreversível).

---

## <a id="cap-07"></a>Capítulo 7 — Importando dados empresariais

A tela **Importação de Dados Corporativos** prepara seus arquivos tabulares para análise com validação prévia no navegador, validação rigorosa no servidor, cálculo de integridade SHA-256 e proteção de dados pessoais (PII).

![Importação em Lote com Fila Ativa](../docs/assets/manual/04_importacao_fila.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Formatos suportados e limites reais da política atual

- **Extensões aceitas:** exclusivamente **`.csv`** (UTF-8 ou Latin-1) e **`.xlsx`** (Excel OOXML moderno sem senha).
- **Arquivos `.xls` legados não são aceitos:** planilhas binárias antigas (`.xls`) são bloqueadas com o código `UNSUPPORTED_FORMAT` / `UNSUPPORTED_EXCEL_BINARY` e devem ser abertas e salvas como `.xlsx` ou exportadas como `.csv` antes da importação.
- **Limites vigentes (`backend/config.py`):**
  - Tamanho máximo por arquivo: **50 MB**.
  - Quantidade máxima por lote: **20 arquivos**.
  - Concorrência de envio: **2 arquivos por vez** (*chunks* de leitura de até 10.000 linhas no processamento CSV).

### Passo a passo para upload individual ou múltiplo

1. Certifique-se de que o projeto correto está selecionado na Topbar e acesse **Importação de Dados**.
2. **Adicione os arquivos à fila:** clique em **Selecionar arquivos `(1)`** (é possível marcar vários arquivos com `Ctrl`/`Shift`) ou **arraste múltiplos arquivos simultaneamente** para a área pontilhada (*dropzone*). É possível adicionar mais arquivos em etapas seguintes sem perder os itens já enfileirados.
3. **Verifique a pré-validação e o resumo do lote `(2)`:** o painel contabiliza imediatamente *Selecionados*, *Válidos*, *Inválidos*, *Aguardando*, *Concluídos* e *Com erro*. Arquivos com extensão não aceita ou acima de 50 MB ficam destacados como inválidos na lista.
4. **Gerencie a fila `(3)`:** utilize **Remover** para retirar qualquer arquivo individualmente ou **Limpar fila** para recomeçar. O botão principal **Importar arquivos** só fica habilitado quando houver ao menos um arquivo válido aguardando envio.
5. **Inicie e acompanhe a importação:** clique em **Importar arquivos**. Cada item mostra sua barra de progresso individual (`0%` a `100%`), status (*Aguardando*, *Enviando*, *Concluído*, *Duplicado*, *Erro*) e botões contextuais de **Tentar novamente** (em caso de falha pontual) ou **Cancelar**.

![Tabela de Datasets Registrados e Prévia Mascarada](../docs/assets/manual/05_importacao_concluida.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Controle de duplicidade por hash SHA-256

Durante o envio, o servidor calcula o **hash SHA-256** do conteúdo exato do arquivo. Se o mesmo arquivo já existir no projeto ativo, o backend retorna o aviso de duplicidade (`DUPLICATE_FILE`) para evitar cálculos duplicados silenciosos. Caso deseje enviar intencionalmente uma nova cópia registrada, confirme a sobrescrita/reimportação no controle exibido no item da fila (parâmetro `confirm_duplicate`).

Após a conclusão, a tabela **Datasets Registrados no Projeto** lista o arquivo com contagem de linhas/colunas, hash e botões **Ver Amostra** (abre a prévia tabular com mascaramento de PII — CPF, e-mail, telefone) e **Qualidade**.

---

## <a id="cap-08"></a>Capítulo 8 — Qualidade dos dados e dicionário canônico

Antes de rodar análises financeiras, ESG ou preditivas, abra **Qualidade & Schema** para verificar a integridade do arquivo e o reconhecimento das colunas pelo schema canônico da EcoBI.

![Resumo de Qualidade e Inconsistências Preservadas](../docs/assets/manual/06b_qualidade_resumo.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Como o sistema audita a qualidade

- **Política de Não-Exclusão Silenciosa:** valores nulos, registros duplicados, *outliers* estatísticos (1,5x IQR) e inconsistências físicas ou contábeis (ex.: resíduos reciclados maiores que resíduos gerados ou receita negativa) **nunca são apagados silenciosamente**. Todos são preservados e listados no bloco *Ocorrências Detectadas & Valores Suspeitos Preservados* para decisão transparente.
- **Score de Qualidade / Completude:** percentual geral de preenchimento e integridade calculado sobre as células e regras avaliadas (`REG-QUAL-01`, `REG-QUAL-02`).

### Dicionário canônico e badges de prontidão

![Dicionário de Dados Canônico e Prontidão Analítica](../docs/assets/manual/06_qualidade_dicionario.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

Abaixo da tabela de mapeamento, o painel **Dicionário de Dados & Prontidão Analítica** resume em **4 badges `(1)`** quais motores estão prontos para rodar com os campos atualmente mapeados:

- **Financeiro (`Pronto` / `Incompleto`):** verifica se há ao menos uma variável financeira mapeada (`receita_bruta`, `custo_fixo`, `custo_variavel` ou `despesas_operacionais`).
- **ESG/GHG (`Pronto` / `Incompleto`):** verifica se há ao menos uma atividade ambiental/GEE mapeada (`energia_kwh`, `combustivel_litros`, `residuos_gerados_kg`, `consumo_agua_m3`, `volume_total_entregas_un` ou `transporte_tkm`).
- **Preditivo (`Pronto` / `Incompleto`):** exige coluna temporal (`periodo`), ao menos uma coluna numérica e **no mínimo 12 linhas/períodos**.
- **Simulador (`Pronto` / `Incompleto`):** indica elegibilidade para construir uma linha de base após executar a análise Financeira/ESG.

Cada linha da tabela **`(2)`** mostra **Campo Esperado**, **Coluna Encontrada**, **Situação** (`OK`, `Incompleto`, `Tipo incompatível`, `Ausente`) e **Descrição**.

### Os 22 campos oficiais do dicionário canônico (`CANONICAL_DATA_DICTIONARY`)

| Campo canônico | Rótulo | Domínio | Tipo / Unidade | Sinônimos reconhecidos automaticamente e finalidade |
| :--- | :--- | :--- | :--- | :--- |
| `periodo` | Período de Referência | Temporal | date/string (`YYYY-MM` / Data) | `data`, `mes`, `competencia`. Ordenação cronológica e filtros. |
| `receita_bruta` | Receita Bruta | Financeiro | numeric (`BRL`) | `faturamento`, `receita`. Base de faturamento total e intensidades. |
| `impostos_devolucoes` | Impostos e Devoluções | Financeiro | numeric (`BRL`) | `impostos`, `deducoes`. Deduzido para cálculo da receita líquida. |
| `custo_fixo` | Custos Fixos | Financeiro | numeric (`BRL`) | `custos_fixos`. Compõe o custo total e base fixa do simulador. |
| `custo_variavel` | Custos Variáveis | Financeiro | numeric (`BRL`) | `custos_variaveis`. Compõe custo total e responde à demanda no simulador. |
| `despesas_operacionais` | Despesas Operacionais | Financeiro | numeric (`BRL`) | `despesas`. Despesas administrativas e comerciais adicionadas ao custo total. |
| `unidades_vendidas` | Unidades Vendidas | Operacional | numeric (`un`) | `quantidade_vendida`. Volume comercializado e fator de regressão. |
| `quantidade_produzida` | Quantidade Produzida | Operacional | numeric (`un/t`) | `producao`. Denominador de intensidade hídrica, energética e de rejeitos. |
| `preco_unitario` | Preço Unitário | Financeiro | numeric (`BRL/un`) | `preco`. Preço médio unitário praticado. |
| `centro_custo` | Centro de Custo | Organizacional | string (`código/texto`) | Identificação contábil ou gerencial da despesa. |
| `unidade_operacional` | Unidade Operacional | Organizacional | string (`texto`) | `unidade`, `filial`. Permite detalhamento por unidade/filial. |
| `energia_kwh` | Energia Elétrica (Escopo 2) | Ambiental | numeric (`kWh`) | `kwh`, `eletricidade_kwh`. Base das emissões de Escopo 2 (SIN) e eficiência energética. |
| `consumo_agua_m3` | Consumo de Água | Ambiental | numeric (`m³`) | `agua_m3`, `agua`. Total hídrico e consumo por unidade produzida. |
| `combustivel_litros` | Combustível Fóssil (Escopo 1) | Ambiental | numeric (`L`) | Combustível direto para cálculo de emissões de Escopo 1. |
| `transporte_tkm` | Transporte Rodoviário (Escopo 3) | Ambiental | numeric (`t.km`) | Cálculo direto das emissões logísticas de Escopo 3 em tonelada-quilômetro. |
| `materia_prima_kg` | Matéria-Prima | Ambiental | numeric (`kg`) | Consumo total de insumos físicos de matéria-prima. |
| `residuos_gerados_kg` | Resíduos Gerados | Ambiental | numeric (`kg`) | Massa total de resíduos sólidos gerados na operação. |
| `residuos_reciclados_kg` | Resíduos Reciclados | Ambiental | numeric (`kg`) | Usado na taxa de reciclagem e cálculo de rejeitos não reciclados. |
| `devolucoes_logistica_reversa_un` | Devoluções Logística Reversa | Operacional | numeric (`un`) | Numerador da taxa de logística reversa. |
| `volume_total_entregas_un` | Volume Total de Entregas | Operacional | numeric (`un`) | Denominador da logística reversa e proxy documentada (`0,1 t.km/entrega`) caso `transporte_tkm` não exista. |
| `creditos_carbono_tco2e` | Créditos de Carbono (Separados) | GHG | numeric (`tCO2e`) | Exibido exclusivamente em bloco separado (nunca abatido das emissões brutas). |
| `observacoes` | Observações | Texto | string (`texto`) | Notas operacionais complementares. |

### Como revisar e salvar mapeamentos customizados

Se sua planilha tiver cabeçalhos diferentes (por exemplo, `Valor_Faturado` ou `Luz_Mês`), role até **Mapeamento de Colunas para o Schema Canônico EcoBI**:

1. Clique em **Auto-Mapear Schema Canônico** para associar cabeçalhos equivalentes reconhecidos.
2. Nos seletores de cada coluna restante, escolha o campo canônico correspondente ou mantenha `-- Ignorar / Não Mapeado --` para colunas que não pertencem ao modelo.
3. Clique em **Salvar Mapeamento Canônico** (`POST /api/projects/{id}/quality`). O mapeamento fica salvo no SQLite para todas as análises seguintes daquele dataset.

> **Conectores corporativos somente-leitura:** na parte inferior da tela **Qualidade & Schema**, também é possível cadastrar e sincronizar conectores (`watched_directory` para pastas autorizadas em `data/runtime/watched`, `sqlite_external` em modo somente-leitura e `postgresql_readonly` via API).

---

## <a id="cap-09"></a>Capítulo 9 — Dashboard e Visão Executiva

A **Visão Executiva** consolida em uma única página o estado operacional do projeto ativo, o avanço nas **8 etapas do Fluxo de Governança**, os principais cartões de KPIs, gráficos financeiros e de emissões, atividade recente e telemetria do sistema.

![Dashboard Executivo Populado em Light Mode](../docs/assets/manual/07_dashboard_executivo.png)
*Exemplo ilustrativo em ambiente isolado com base sintética de 18 meses. Dados fictícios para ilustração.*

![Dashboard Executivo em Dark Mode](../docs/assets/manual/08_dashboard_dark.png)
*Exemplo ilustrativo em Dark Mode (`#101522` e amarelo `#F2C230`). Dados fictícios para ilustração.*

### Como interpretar os estados do Dashboard

O banner no topo da Visão Executiva (`#dash-operational-status`) comunica com precisão a situação real dos dados:

- **`Sem dados`:** ainda não há projeto selecionado ou não existe dataset importado no projeto ativo. Os cartões exibem `R$ —`, `—%` e `— tCO2e`.
- **`Aguardando análise`:** já existem datasets importados, mas nenhuma análise Financeira & ESG foi executada.
- **`Resultado desatualizado`:** após a última análise executada, o usuário trocou o dataset ativo ou importou um novo dataset. Reexecute a análise para atualizar o painel.
- **`Dados incompletos`:** a análise foi concluída, porém um ou mais indicadores retornaram `Indisponível` porque as respectivas colunas ou fatores de emissão não existem no arquivo.
- **`Concluído`:** análise executada sobre o dataset ativo com todos os blocos disponíveis calculados e auditados.

### Diferença essencial entre Zero e Indisponível

- **Valor `0` (`R$ 0,00` / `0,00 tCO2e`):** significa que a coluna **existe** no dataset e a soma/cálculo real dos valores informados resultou matematicamente em zero.
- **Valor Ausente / `Indisponível` (`R$ —` / `— tCO2e`):** significa que **não há coluna mapeada** (ou fator de emissão cadastrado) suficiente para calcular aquele indicador. O sistema **jamais preenche valores ausentes com zero**.

---

## <a id="cap-10"></a>Capítulo 10 — Análises Financeiras, ESG e GHG Protocol

O cálculo determinístico de finanças e inventário de emissões ocorre na tela **Assistente IA & ESG** (coluna esquerda: *Motor Determinístico Financeiro & ESG*).

![Análise Financeira e ESG por Escopos](../docs/assets/manual/09_analise_financeira_esg.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Procedimento passo a passo

1. Confira na Topbar se o **Projeto** e o **Dataset** desejados estão selecionados.
2. Caso deseje analisar apenas uma janela temporal específica, preencha **Período inicial** e **Período final** na Topbar. Deixe ambos em branco para processar todo o histórico disponível no arquivo.
3. No módulo **Assistente IA & ESG**, verifique o seletor **Fatores de Emissão Cadastrados**: ele lista exclusivamente as fontes oficiais registradas na tabela `emission_factors` do banco SQLite local (como `GHG Protocol Brasil` e `MCTI / SIN Brasil`).
4. Clique no botão **Executar Cálculo Financeiro & ESG** (`POST /api/projects/{id}/analyze/financial-esg`).
5. Aguarde a conclusão e examine os dois blocos de resultados:
   - **1. Indicadores Financeiros Auditados:** Receita Bruta, Receita Líquida (após impostos/devoluções), Custos Totais (soma de custos fixos, variáveis e despesas operacionais quando informadas) e Lucro / Margem Líquida (`%`).
   - **2. Inventário GEE (GHG Protocol) & Ecoeficiência:**
     - **Escopo 1 (Direto):** calculado a partir de `combustivel_litros` multiplicado pelo fator de emissão oficial no SQLite (`ef_diesel_l_2024`).
     - **Escopo 2 (Energia Elétrica):** calculado a partir de `energia_kwh` multiplicado pelo fator oficial do SIN (`ef_elec_kwh_2024`).
     - **Escopo 3 (Transporte Rodoviário):** calculado diretamente via `transporte_tkm` (`ef_transp_tkm_2024`), ou por estimativa documentada (`0,1 t.km/entrega`) registrada em *limitations* quando apenas `volume_total_entregas_un` estiver disponível.
     - **Créditos de Carbono Adquiridos:** mostrados em cartão próprio e **nunca abatidos das emissões brutas totais** (princípio anti-greenwashing).
     - **Indicadores operacionais adicionais:** Taxa de Reciclagem (`%`), Taxa de Logística Reversa (`%`), Intensidade Energética (`kWh/mil R$`), Intensidade de Carbono (`kg CO2e/R$`), consumo total de água (`m³`) e massa total de matéria-prima (`kg`) calculados quando as colunas constam no arquivo.

> **Atenção metodológica:** se seu arquivo contiver apenas dados financeiros (receitas e custos, sem colunas ambientais), os KPIs financeiros serão calculados normalmente e os blocos de ESG exibirão **`Indisponível`** acompanhados de um banner explicativo listando os campos ausentes. Da mesma forma, caso um fator de emissão necessário não exista no SQLite, o escopo permanece indisponível (*pendente de fator*) sem chute numérico.

---

## <a id="cap-11"></a>Capítulo 11 — Assistente de Inteligência Artificial

À direita da mesma tela está localizado o **Assistente Analítico Local (Ollama Tool Calling)**. Ele permite consultar os módulos do sistema em português utilizando linguagem natural.

![Assistente Analítico Local e Tool Calling](../docs/assets/manual/10_assistente_ia.png)
*Exemplo ilustrativo em ambiente isolado com Ollama local ativo (`qwen3.5:4b`). Dados fictícios para ilustração.*

### Como utilizar com segurança e precisão

1. Selecione o modelo local no topo do painel (`qwen3.5:4b` por padrão dentro de `<= 8 GB` de RAM; `qwen3.5:9b` só é habilitado pelo governador de memória quando há `>= 10 GB` livres no host).
2. Digite sua pergunta no campo inferior ou clique em um dos chips de ação rápida (*Calcular Finanças & Escopos GEE*, *Auditar Qualidade do Dataset*, *Prever Receita (6 Meses)*, *Simular Descarbonização*).
3. Acompanhe a resposta no chat e verifique os cartões **Tool Executada**, que mostram qual ferramenta oficial foi acionada (`profile_dataset_quality`, `calculate_financial_esg_kpis`, `run_predictive_model`, `simulate_scenario`, `validate_analysis_results` ou `generate_powerbi_pbip`) e quais argumentos validados via Pydantic foram enviados ao Python.

### Modo Ollama Online vs Roteamento Determinístico Offline

- Quando o serviço local do **Ollama** estiver desligado, a plataforma não exibe erros nem inventa números: um banner informa o acionamento do **Roteamento Determinístico Local** (`_deterministic_local_router`), que mapeia a intenção diretamente para as ferramentas Python reais e apresenta apenas valores calculados ou `"Indisponível"` / `"N/D"`.
- **Separação entre cálculo e narrativa:** o texto em parágrafo produzido pelo LLM é uma síntese interpretativa; a fonte de verdade auditável são sempre os números estruturados retornados pela ferramenta executada e gravados na tabela `analyses`.

---

## <a id="cap-12"></a>Capítulo 12 — Análises preditivas

O módulo **Resultados Preditivos** treina séries temporais em **Scikit-learn** com divisão cronológica estrita (`shuffle = False`) para projetar variáveis financeiras ou operacionais e confrontá-las contra uma referência ingênua (*Naive Baseline*).

![Modelagem Preditiva e Intervalo de Confiança P10-P90](../docs/assets/manual/11_preditivo_ml.png)
*Exemplo ilustrativo em ambiente isolado com série sintética de 18 meses. Dados fictícios para ilustração.*

### Passo a passo para gerar uma previsão

1. Abra **Resultados Preditivos** na Sidebar.
2. Em **Variável Alvo (Target)**, escolha qualquer coluna numérica detectada no dataset ativo (o seletor é preenchido dinamicamente conforme o arquivo importado).
3. Selecione o **Algoritmo Scikit-learn**:
   - **Ridge Regression (`ridge`):** regressão linear regularizada (recomendada para séries curtas e médias).
   - **Random Forest Regressor (`random_forest`):** modelo não linear baseado em árvores.
   - **Linear Regression (`linear`):** regressão linear simples.
4. Defina o **Horizonte Futuro (Meses)** desejado (ex.: `6`) e clique em **Treinar & Avaliar Modelo**.

### Como interpretar resultados, métricas e limitações

- **Série Histórica, Previsão e Baseline:** o gráfico SVG contrasta a curva histórica real, a curva projetada e a linha horizontal tracejada do *Naive Baseline* (persistência do último período observado).
- **Intervalo de Confiança 90% (`P10–P90`):** a faixa sombreada ao redor da projeção ilustra a banda de incerteza estatística de 90%, que se alarga à medida que o horizonte avança.
- **Benchmark de Erro (*Modelo vs Naive Baseline*):** avalia **WAPE**, **MAPE (excluindo zeros)**, **MAE**, **RMSE** e **Bias**. Para receber aprovação na governança, o modelo precisa superar o *Naive Baseline* em WAPE (`SUPERIOR_AO_BASELINE`). Caso o modelo tenha WAPE maior ou igual ao baseline, recebe status **REJEITADO**.

> **Requisito mínimo de 12 observações — atenção estatística:**  
> O motor exige **pelo menos 12 observações temporais válidas** (`REG-PRED-01` recomenda `>= 24` pontos para robustez estatística e aprova séries entre 12 e 23 pontos apenas com ressalvas). Ainda assim, **atingir 12 pontos não garante previsões confiáveis automaticamente**: séries com alta volatilidade, quebras estruturais, sazonalidade incompleta ou poucos preditores produzem margens de erro elevadas e podem ser reprovadas no backtest contra o baseline.

---

## <a id="cap-13"></a>Capítulo 13 — Simulador What-If

O **Simulador de Impacto Financeiro & Socioambiental** permite testar cenários hipotéticos prospectivos a partir dos resultados reais consolidados na última análise Financeira & ESG do projeto.

![Simulador What-If — Parâmetros, 4 Blocos e Premissas](../docs/assets/manual/12_simulador_whatif.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Como funciona a linha de base e os parâmetros disponíveis

- No topo da tela, o banner **Linha de Base Real** exibe o arquivo de origem, o período coberto e o ID da análise base. A linha de base é um retrato imutável (`baseline_snapshot`) — simular cenários **nunca altera o dataset importado**.
- Todos os **7 controles** iniciam zerados (`0%`):
  1. Redução / Variação de Custos (`%`)
  2. Redução de Consumo de Energia Elétrica (`%`)
  3. Variação de Demanda / Volume (`%`)
  4. Otimização Logística / Combustível (`%`)
  5. Expansão de Logística Reversa & Reciclagem (`%`)
  6. Redução de Consumo de Água (`%`)
  7. Redução de Geração de Resíduos (`%`)
- **Proteção de parâmetros indisponíveis:** qualquer parâmetro cuja variável base não exista na análise real (por exemplo, água ou resíduos ausentes na planilha) é **desabilitado automaticamente** na interface, impedindo simulações sem lastro.

### Executando e comparando cenários

1. Ajuste os controles desejados nos sliders ou campos numéricos (valores negativos representam redução de custos/consumos). Use **Zerar Parâmetros (Linha de Base)** para retornar todos a `0%`.
2. Clique em **Executar Simulação What-If**.
3. Analise os **4 blocos separados**:
   - **Bloco 1 — Valores Históricos (Realizado):** números reais auditados no dataset.
   - **Bloco 2 — Tendência Inercial (Previsto):** referência sem intervenção.
   - **Bloco 3 — Cenário Simulado (Condicional What-If):** projeção condicionada aos parâmetros ajustados.
   - **Bloco 4 — Impactos Observados (Delta):** diferença estimada (economia de custo, delta no lucro, emissões GEE evitadas) com `Status Empírico Pós-Ação = not_observed_yet`.
4. Consulte o painel **Comparação de Cenários Salvos** (`GET /api/projects/{id}/simulations`) para comparar múltiplas simulações gravadas no projeto, todas identificadas com o selo **Hipotético**.

> **Aviso de governança causal:** toda simulação What-If é **hipotética e condicional às elasticidades assumidas pelo analista**. Ela **não constitui comprovação causal** de que a alteração de uma variável produzirá exatamente o efeito simulado na operação real. Impactos realizados só existem após execução prática das ações e importação de novos períodos reais.

---

## <a id="cap-14"></a>Capítulo 14 — Validação e governança

A tela **Validação** funciona como o portão metodológico da EcoBI Intelligence (*Validation Engine*). Toda análise Financeira/ESG, Preditiva ou Simulação gera um laudo determinístico rastreável.

![Central de Validação e Regras Metodológicas](../docs/assets/manual/13_validacao.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Os três estados dos laudos de validação

- **`APROVADO`:** todas as regras aplicáveis passaram sem violações ou restrições (`AUTORIZADO PARA POWER BI`).
- **`APROVADO_COM_RESSALVAS`:** análise numericamente válida e autorizada para exportação, mas com alertas operacionais registrados — por exemplo, nulidades moderadas (`> 10%` e `<= 20%`), série preditiva entre 12 e 23 pontos (`REG-PRED-01`) ou ausência de variáveis ambientais em base puramente financeira (`REG-ESG-01`).
- **`REJEITADO`:** violação matemática ou metodológica crítica — como receita negativa (`REG-FIN-04A`), grandezas físicas negativas (`REG-FIN-04B`), resíduos reciclados maiores que gerados (`REG-FIN-05`), modelo preditivo inferior ao *Naive Baseline* (`REG-PRED-03`) ou *data leakage* (`REG-PRED-02`). Análises **`REJEITADO`** ficam **terminantemente bloqueadas** de entrar em relatórios do Power BI.

É possível selecionar uma análise na barra superior e clicar em **Revalidar Selecionada** após corrigir um mapeamento canônico ou atualizar fatores.

---

## <a id="cap-15"></a>Capítulo 15 — Relatórios Power BI

Quando suas análises estiverem validadas (`APROVADO` ou `APROVADO_COM_RESSALVAS`), acesse **Relatórios Power BI** para compilar um projeto aberto nativo do Power BI Desktop (**PBIP / PBIR**).

![Geração e Inspeção de Projeto Power BI PBIP/PBIR](../docs/assets/manual/14_powerbi.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Procedimento de exportação

1. No painel **Configurar & Compilar Projeto PBIP/PBIR**, digite um **Título do Relatório Executivo Power BI** *(campo obrigatório)*.
2. Marque as análises validadas que deseja incluir no modelo semântico (análises com status `REJEITADO` permanecem bloqueadas com badge de *Hard Gate*).
3. Clique em **Gerar Projeto Power BI (.pbip / .zip)**.
4. No painel direito, inspecione os detalhes gerados:
   - Caminhos locais do arquivo `.pbip` e do diretório PBIR.
   - **Proveniência dos Dados (`metadata.json`):** lista os datasets de origem com nome, hash SHA-256 e carimbo de geração.
   - **Reconciliação Numérica (Python vs Power BI):** confirma que os totais exportados para as tabelas CSV reconciliam dentro da tolerância com os motores Python.
   - **Medidas DAX Incluídas (`model.bim`):** exibe apenas as medidas compatíveis com os tipos de análise incluídos no relatório.
5. Clique em **Baixar Pacote Power BI (.zip)** para salvar e extrair no Windows.

### O que contém o pacote e como abrir no Power BI Desktop

Dentro do `.zip` estão o arquivo `<Projeto>.pbip`, a pasta `<Projeto>.Report` (`definition.pbir`, `report.json`, tema `EcoBITheme.json`), a pasta `<Projeto>.SemanticModel` (`definition.pbism`, `model.bim`), as tabelas CSV de fatos/dimensões e o manifesto **`metadata.json`** com rastreabilidade completa dos arquivos fonte.  
Para abrir, revisar gráficos e publicar em workspaces corporativos, é necessário ter o **Microsoft Power BI Desktop** instalado no Windows (com o suporte a projetos `.pbip` habilitado).

---

## <a id="cap-16"></a>Capítulo 16 — Auditoria, Sistema e LGPD

A tela **Histórico, Auditoria e Sistema** centraliza o monitoramento computacional local, backups íntegros do SQLite, ciclo de vida LGPD e o histórico imutável de operações.

![Auditoria Imutável, Recursos de Memória e Governança LGPD](../docs/assets/manual/15_auditoria_sistema.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Recursos disponíveis nesta área

- **Configuração do Modelo LLM Local:** permite alternar entre `qwen3.5:4b` e `qwen3.5:9b` (sujeito ao portão de RAM), descarregar um modelo ocioso da memória (`Descarregar da RAM`), executar benchmark `4B vs 9B` ou avaliar adaptadores LoRA experimentais.
- **Monitoramento de Recursos (`psutil`):** mostra RAM consumida em MB, teto orçamentário de `8192 MB`, percentual de uso, memória livre no host e status do governador (`NORMAL`).
- **Ciclo de Vida, Backup & Expurgo LGPD:**
  - **Criar Backup Local SQLite (HMAC-SHA256):** gera um snapshot consistente online em `data/runtime/backups/` usando a API de backup atômico do SQLite (`Connection.backup()`), compatível com modo WAL, assinando com hash SHA-256 e HMAC.
  - **Executar Expurgo de Dados Expirados (LGPD):** remove projetos marcados como deletados ou cujo prazo de retenção configurado já tenha expirado.
- **Trilha de Auditoria Imutável (`audit_logs`):** registra em ordem cronológica sessões criadas, uploads, mapeamentos salvos, execuções analíticas, chamadas de ferramentas IA, bloqueios de segurança, gerações Power BI, backups e exclusões LGPD, com campo de filtro por ação, ator ou recurso.

---

## <a id="cap-17"></a>Capítulo 17 — Dashboard Multiprojeto

O **Dashboard Corporativo Multiprojeto** agrega resultados financeiros e ambientais de múltiplos projetos ativos na mesma instalação para visão executiva comparativa.

![Dashboard Corporativo Multiprojeto e Ranking](../docs/assets/manual/16_multiprojeto.png)
*Exemplo ilustrativo em ambiente isolado com dois projetos sintéticos. Dados fictícios para ilustração.*

### Indicadores e cuidados de comparabilidade

- Apresenta **Receita Bruta Consolidada**, **Lucro & Margem Operacional**, **Emissões Totais de GEE** (com detalhamento de Escopos 1, 2 e 3), **Intensidade de Carbono** (`tCO2e / R$ Milhão faturado`), **Créditos de Carbono Segregados** e **Linhagem dos Dados** (*REAL* vs *ESTIMADO*).
- O **Ranking Corporativo de Ecoeficiência** ordena as unidades por intensidade de carbono e sinaliza sua origem (`REAL` / `ESTIMADO`) e classificação.

> **Cuidado com comparabilidade entre projetos:** antes de interpretar somas consolidadas ou rankings entre unidades, verifique se os projetos comparados utilizam a **mesma moeda**, cobrem **períodos equivalentes** e empregam **unidades de medida consistentes**. Projetos em moedas diferentes ou com janelas temporais distintas distorcem somas diretas se comparados sem conversão ou normalização externa.

---

## <a id="cap-18"></a>Capítulo 18 — Automações e Agendador

A tela **Automações** (`view-scheduler`) gerencia rotinas em segundo plano executadas pelo serviço cooperativo local sem exigir ferramentas externas do sistema operacional enquanto o servidor EcoBI estiver ativo.

![Automações e Agendador Local](../docs/assets/manual/17_agendador.png)
*Exemplo ilustrativo em ambiente isolado. Dados fictícios para ilustração.*

### Tipos de rotinas efetivamente implementados

O seletor **Tipo de Operação** suporta exclusivamente os três tipos existentes no motor `backend/services/scheduler.py`:

1. **`connector_sync` (Sincronização de Conector):** executa ingestão incremental de conectores corporativos somente-leitura vinculados ao projeto.
2. **`sqlite_backup` (Backup Online SQLite):** cria snapshots consistentes assinados com HMAC-SHA256, verifica integridade e aplica política de retenção em dias / limite máximo de backups.
3. **`data_quality_audit` (Auditoria Periódica de Qualidade de Dados):** reexecuta o perfilamento de qualidade dos datasets do projeto associado.

### Gerenciamento das rotinas

- **Cadastrar Nova Rotina Agendada:** informe o *Nome da Rotina*, selecione o *Tipo de Operação*, defina o *Intervalo de Execução (minutos)* (de `1` a `10.080` min) e, quando aplicável, a *Retenção de Backups (dias)*, clicando em **Agendar Rotina**.
- **Rotinas Agendadas Ativas:** acompanhe *Próxima Execução* e *Último Status* (`PENDENTE`, `SUCCESS`, `FAILED`, `SKIPPED_LOCKED`) e acione **Executar Agora** (disparo imediato), **Pausar** ou **Ativar**.
- **Histórico Recente de Execuções Automáticas:** registra data/hora, duração em ms, registros processados e resumo JSON de cada execução ou falha ocorrida.

---

## <a id="cap-19"></a>Capítulo 19 — Solução de problemas

| Problema | Sintoma | Possível causa | Como verificar | Como resolver |
| :--- | :--- | :--- | :--- | :--- |
| **1. Aplicação não inicia** | Script fecha ou retorna erro de módulo Python ausente. | `.venv` não criado, corrompido ou dependências não instaladas. | Execute `.\.venv\Scripts\python.exe --version` na raiz do projeto. | Recrie o ambiente virtual e execute `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. |
| **2. Porta 8000 ocupada** | Uvicorn falha com erro de *bind* na porta `8000`. | Outro processo ou instância anterior do EcoBI já ocupa `127.0.0.1:8000`. | Execute `Get-NetTCPConnection -LocalPort 8000` (ou `netstat -ano`) no terminal. | Encerre a instância duplicada ou inicie com `--port 8001` e acesse `http://127.0.0.1:8001/`. |
| **3. Ollama indisponível** | Chip no topo mostra `LLM LOCAL: Offline` ou barra de fallback aparece no chat. | Daemon local do Ollama não está iniciado na porta `11434`. | Verifique se `ollama serve` está ativo e se `qwen3.5:4b` foi baixado (`ollama list`). | Inicie o Ollama local para chat generativo; enquanto isso, os cálculos determinísticos e o roteador offline continuam ativos. |
| **4. Arquivo CSV inválido** | Item na fila exibe erro `MALFORMED_CSV`, `EMPTY_FILE` ou `NO_DATA_ROWS`. | Arquivo binário renomeado para `.csv`, arquivo com 0 bytes ou só cabeçalho sem linhas de dados. | Abra o CSV em editor de texto/Bloco de Notas e confira cabeçalho + ao menos 1 linha de dados. | Salve em `.csv` textual padrão (UTF-8) com separador válido e pelo menos uma linha de registro. |
| **5. Arquivo XLSX incompatível** | Rejeição `UNSUPPORTED_FORMAT`, `UNSUPPORTED_EXCEL_BINARY` ou `CORRUPTED_XLSX`. | Planilha está no formato legado `.xls`, protegida por senha ou com estrutura OOXML inválida. | Confirme a extensão do arquivo e tente abri-lo localmente no Excel. | Salve uma cópia desprotegida no formato `.xlsx` padrão ou exporte a aba principal como `.csv`. |
| **6. Arquivo duplicado** | Retorno `DUPLICATE_FILE` na fila de importação. | Arquivo com exatamente o mesmo conteúdo (mesmo hash SHA-256) já consta no projeto ativo. | Confira a tabela *Datasets Registrados no Projeto* comparando os hashes SHA-256. | Use o dataset já importado para suas análises ou acione a confirmação de reenvio na fila caso deseje duplicar propositalmente. |
| **7. Limite de tamanho ou lote excedido** | Arquivo bloqueado na pré-validação da fila antes mesmo do envio. | Arquivo excede **50 MB** ou a fila ultrapassa **20 arquivos por lote**. | Observe os contadores *Inválidos* no resumo do lote e o tamanho exibido em cada linha. | Divida bases acima de 50 MB em arquivos mensais/anuais menores ou envie em lotes de até 20 arquivos. |
| **8. Dataset sem colunas suficientes** | Erro HTTP `400` ao rodar Análise Financeira/ESG (`Valor incompatível`). | Nenhuma coluna financeira ou ambiental canônica foi reconhecida ou mapeada. | Abra **Qualidade & Schema** e consulte a seção *Dicionário de Dados & Prontidão Analítica*. | Mapeie manualmente os cabeçalhos da sua planilha na tabela de mapeamento e clique em **Salvar Mapeamento Canônico**. |
| **9. Indicadores indisponíveis** | Cartões exibem `Indisponível` ou `—` e banner amarelo lista campos ausentes. | Faltam colunas específicas (ex.: `energia_kwh`, `combustivel_litros`, `consumo_agua_m3`) ou fatores de emissão correspondentes no SQLite. | Leia o alerta `#esg-unavailable-banner` em **Assistente IA & ESG** e o dicionário em **Qualidade & Schema**. | Importe um arquivo contendo as colunas de atividade correspondentes ou verifique os fatores cadastrados em `emission_factors`. |
| **10. Histórico insuficiente para previsão** | Preditivo falha ou exibe aviso de série insuficiente; `REG-PRED-01` reprova. | Dataset possui menos de **12 observações temporais** válidas após remoção de nulos/lags. | Verifique o contador de linhas no dataset e o badge *Preditivo* no dicionário de dados. | Reúna ao menos 12 períodos mensais históricos reais (idealmente 24 ou mais para aprovação plena sem ressalvas). |
| **11. Simulador sem parâmetros** | Sliders ficam desabilitados (*esmaecidos*) ou simulador pede análise prévia. | Nenhuma análise Financeira/ESG base foi executada ou as colunas daquele parâmetro não constam na base real. | Confira a mensagem azul **Linha de Base Real** no topo do **Simulador What-If**. | Execute primeiro a análise Financeira/ESG e simule apenas sobre os controles habilitados correspondentes às colunas existentes. |
| **12. Exportação Power BI rejeitada** | Botão bloqueado ou erro informando análise `REJEITADO` / ausência de análises. | Título vazio, nenhuma análise marcada ou análise selecionada foi reprovada pelo Validation Engine. | Acesse **Validação** e verifique qual regra (`REG-QUAL`, `REG-FIN`, `REG-PRED`) recebeu status `FAILED`. | Corrija a base ou selecione apenas análises com status `APROVADO` ou `APROVADO_COM_RESSALVAS`. |
| **13. Memória insuficiente** | Bloqueio ao tentar ativar o modelo `qwen3.5:9b` no painel de Auditoria. | Host possui menos de **10.240 MB** de RAM livre exigidos para o modelo avançado 9B. | Verifique *RAM Total / Livre no Host* na tela **Histórico, Auditoria e Sistema**. | Feche aplicativos pesados, clique em **Descarregar da RAM (Idle)** ou mantenha o modelo padrão `qwen3.5:4b`. |
| **14. Erro de conexão com o backend** | Aviso de erro de rede / `Failed to fetch` na interface web. | Servidor `uvicorn` foi encerrado ou reiniciado enquanto a aba permanecia aberta. | Observe se a janela do terminal com o servidor ainda está rodando e teste `/api/health`. | Inicie o servidor novamente conforme o Capítulo 3 e recarregue a página (`F5`). |

---

## <a id="cap-20"></a>Capítulo 20 — Boas práticas de utilização

Adote esta lista de verificação antes de consolidar relatórios gerenciais ou decisões estratégicas na EcoBI Intelligence:

1. **Padronize cabeçalhos e datas antes de importar:** utilize o padrão `YYYY-MM` (ex.: `2026-01`) ou `YYYY-MM-DD` na coluna `periodo` e nomeie as colunas seguindo o Dicionário Canônico sempre que possível.
2. **Mantenha unidades consistentes em toda a série:** não misture `MWh` e `kWh`, nem `toneladas` e `kg`, nem moedas diferentes dentro do mesmo dataset ou do mesmo projeto.
3. **Preserve históricos contínuos e completos:** evite lacunas entre meses; para previsões com Machine Learning, busque séries contínuas de 24 meses ou mais.
4. **Revise sempre o mapeamento e as ocorrências de qualidade:** após cada novo upload, abra **Qualidade & Schema** para conferir *badges* de prontidão, duplicatas e valores preservados antes de rodar cálculos.
5. **Documente e confirme fontes de fatores de emissão:** antes de fechar o inventário GEE, verifique se os fatores cadastrados no SQLite (`emission_factors`) correspondem ao escopo e ao ano de referência reportado pela empresa.
6. **Isole projetos distintos:** crie um projeto próprio por empresa, filial ou escopo contratual para garantir separação lógica, retenção LGPD correta e comparações limpas no Multiprojeto.
7. **Leia as limitações e os laudos antes de decidir:** nunca ignore alertas em *limitations*, indicadores marcados como `Indisponível` ou pareceres `APROVADO_COM_RESSALVAS` / `REJEITADO`.
8. **Trate simulações What-If como exercícios condicionais:** apresente cenários simulados sempre junto da linha de base real e com as premissas documentadas, nunca como previsão garantida.
9. **Mantenha backups periódicos verificados:** utilize o botão de backup online SQLite (HMAC-SHA256) ou agende uma rotina `sqlite_backup` antes de grandes cargas ou expurgos LGPD.
10. **Valide o pacote final no Power BI Desktop:** abra o arquivo `.pbip` extraído no Windows e confira visualmente as páginas e medidas antes de distribuir apresentações executivas.

---

> **EcoBI Intelligence — Onde nasce o Sustentável.**  
> Tecnologia local-first, transparência metodológica e governança auditável para decisões empresariais financeiras e socioambientais baseadas em dados reais.
