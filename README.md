<div align="justify">

# Projeto113 — Observabilidade e Monitoramento de Agentes de IA em Tempo Real

## 1. Introdução

<p align="justify">O <strong>Projeto113</strong> implementa uma infraestrutura de observabilidade e monitoramento em tempo real para agentes de Inteligência Artificial, utilizando o conjunto de dados <strong>Banking77</strong> como referência para avaliar o comportamento de sistemas de classificação de intenções bancárias. O projeto integra telemetria operacional, análise de desempenho, detecção de desvio (<em>drift</em>) e mecanismos de alerta, aplicando conceitos de engenharia apresentados no livro <strong>Construindo Aplicações com Agentes de IA: Projeto e Implementação de Sistemas Multiagentes</strong>, de Michael Albada.</p>

<p align="justify">O problema central abordado é a dificuldade de acompanhar, de maneira integrada, o comportamento de agentes de IA em ambientes de execução contínua. Além da qualidade das classificações, é necessário monitorar latência, consumo de tokens, custos operacionais, falhas, utilização de ferramentas, tentativas de recuperação e alterações no comportamento dos dados. Sem uma infraestrutura de observabilidade, esses problemas podem permanecer ocultos até comprometer a confiabilidade da aplicação.</p>

<p align="justify">Para solucionar esse problema, a arquitetura organiza o processamento em cinco componentes principais: <code>generator</code>, responsável pela simulação de tráfego e falhas; <code>worker_drift</code>, encarregado da avaliação de embeddings e da detecção de desvios; <code>dashboard</code>, que disponibiliza a interface de monitoramento em Streamlit, na porta <code>8501</code>; <code>mcp_server</code>, que expõe ferramentas via JSON-RPC/MCP com propagação de contexto W3C <code>traceparent</code> por meio do OpenTelemetry; e <code>Langfuse</code>, responsável pela observabilidade e pelo rastreamento das execuções, utilizando PostgreSQL e Redis como infraestrutura de apoio.</p>

<p align="justify">Os registros operacionais são armazenados em arquivos Parquet no Amazon S3, organizados no caminho <code>s3://&lt;BUCKET&gt;/logs/**/*.parquet</code>. Os resultados das avaliações de drift são persistidos em snapshots JSON no caminho <code>s3://&lt;BUCKET&gt;/drift/*.json</code>. O DuckDB realiza consultas analíticas diretamente sobre esses arquivos, permitindo consolidar os indicadores apresentados no dashboard e atender consultas disparadas pelo servidor MCP sem exigir a implementação de uma infraestrutura adicional de processamento analítico.</p>

<p align="justify">Um diferencial da implementação é a integração entre observabilidade de alto nível e rastreamento distribuído. Enquanto o Langfuse acompanha as execuções dos agentes, o servidor MCP utiliza OpenTelemetry para propagar o contexto de rastreamento até as operações das ferramentas e consultas analíticas, permitindo relacionar requisições externas às operações executadas no fluxo multi-step.</p>

## 2. Arquitetura e componentes

<p align="justify">A solução adota uma arquitetura modular, separando a geração de eventos, o processamento de indicadores, a exposição de ferramentas via MCP, a persistência dos resultados e a visualização das informações. Essa organização facilita a manutenção, permite a evolução independente dos componentes e reduz o acoplamento entre a instrumentação dos agentes e a camada de monitoramento.</p>

| Componente | Responsabilidade | Tecnologia |
|:---|:---|:---|
| `generator` | Simulação de tráfego, eventos operacionais e falhas dos agentes. | Python |
| `worker_drift` | Avaliação de embeddings e identificação de alterações na distribuição dos dados. | Python |
| `dashboard` | Apresentação de KPIs, gráficos, indicadores de qualidade e alertas. | Streamlit |
| `mcp_server` | Endpoint JSON-RPC/MCP (`POST /mcp`), ferramentas bancárias/analíticas e propagação de `traceparent`. | FastAPI, Uvicorn, OpenTelemetry |
| `agent_multistep.py` | Orquestração sequencial de múltiplas ferramentas MCP em um mesmo fluxo de execução. | Python, Requests |
| `scripts/parse_traces.py` | Extração e formatação de spans OpenTelemetry dos logs do container em JSONL, tabela e árvore. | Python |
| `Langfuse` | Rastreamento de execuções, ferramentas, agentes e telemetria. | Langfuse |
| Persistência | Armazenamento de eventos e snapshots de drift. | Amazon S3 |
| Banco de dados | Persistência das informações utilizadas pelo Langfuse. | PostgreSQL |
| Cache e infraestrutura auxiliar | Suporte aos serviços do ambiente. | Redis |
| Consultas analíticas | Leitura e consolidação dos arquivos Parquet. | DuckDB |

<p align="justify">A separação entre os componentes permite acompanhar tanto aspectos operacionais quanto comportamentais dos agentes. Dessa forma, o monitoramento não se limita à disponibilidade dos serviços: também contempla a qualidade das respostas, a estabilidade dos fluxos e a evolução dos dados utilizados na classificação.</p>

<p align="justify">O simulador de agente usa o Banking77 como uma listinha fixa de 24 frases de cliente com a intenção certa. Para cada frase, ele roda o agente de verdade: transforma a frase em embedding, compara com 14 protótipos de intenção, chuta a intenção mais parecida, chama a tool, e salva o resultado real no S3.</p>

Exemplo:
*Frase:* "I lost my card, what should I do?"
*Resposta:* `lost_or_stolen_card`

### 2.1. Integração MCP e OpenTelemetry

<p align="justify">O servidor <code>mcp_server</code> amplia a arquitetura de observabilidade ao disponibilizar uma interface HTTP compatível com JSON-RPC e com o protocolo Model Context Protocol (MCP). Seu endpoint <code>POST /mcp</code> atende chamadas <code>tools/call</code>, despachando tanto a ferramenta analítica <code>query_recent_errors</code> quanto as ferramentas bancárias simuladas (<code>lookup_customer</code>, <code>get_active_cards</code>, <code>issue_replacement_card</code>, entre outras).</p>

<p align="justify">A implementação incorpora propagação de contexto distribuído por meio do cabeçalho W3C <code>traceparent</code>. Utilizando o <code>TraceContextTextMapPropagator</code> do OpenTelemetry, o servidor extrai o contexto recebido na requisição HTTP e o utiliza para estabelecer a continuidade do rastreamento entre as múltiplas chamadas de um mesmo fluxo do agente.</p>

<p align="justify">Durante a execução, são criados spans específicos para representar a camada HTTP, a requisição MCP e cada ferramenta executada:</p>

1. **`POST /mcp` (`fastapi.*`):** spans automáticos do FastAPI/Uvicorn para o ciclo HTTP (`dependencies`, `endpoint` e `serialization`).
2. **`mcp.request`:** representa o processamento da requisição JSON-RPC recebida pelo servidor MCP.
3. **`mcp.tool.<nome_da_tool>`:** representa a execução individual da ferramenta acionada (ex.: `mcp.tool.get_active_cards`, `mcp.tool.issue_replacement_card` e `mcp.tool.query_recent_errors`).

## 3. Estrutura de arquivos

<p align="justify">O repositório apresenta uma organização compacta, concentrando os componentes responsáveis pela geração de eventos, processamento de drift, visualização das métricas, exposição MCP, análise de traces, configuração dos serviços e automação da infraestrutura.</p>

```text
Projeto113/
├── agent_multistep.py     # Agente multi-step que encadeia chamadas MCP
├── alerts.py              # Definição e processamento dos alertas
├── app.py                 # Aplicação Streamlit e dashboard de observabilidade
├── docs/
│   └── images/
│       └── fig1.png       # Captura da tabela e árvore de spans OTel
├── generator.py           # Geração de tráfego, eventos e falhas simuladas
├── mcp_server.py          # Servidor MCP com OTel e propagação de traceparent
├── mcp_tools_handlers.py  # Handlers das ferramentas bancárias simuladas
├── scripts/
│   └── parse_traces.py    # Parser de logs OTel para JSONL, tabela e árvore
├── worker_drift.py        # Processamento de embeddings e detecção de drift
├── Dockerfile             # Definição da imagem Docker da aplicação
├── docker-compose.yml     # Orquestração dos serviços e containers
├── Makefile               # Automação do provisionamento, operação e traces
├── README.md              # Documentação técnica e arquitetura
└── requirements.txt       # Dependências Python do projeto
```

### 3.1. Responsabilidade dos arquivos

<p align="justify"><strong>1. agent_multistep.py:</strong> executa fluxos multi-step sequenciais no servidor MCP propagando o mesmo cabeçalho W3C <code>traceparent</code> entre as etapas.</p>

<p align="justify"><strong>2. alerts.py:</strong> concentra a lógica relacionada aos alertas, permitindo identificar condições operacionais que exigem atenção durante a execução dos agentes.</p>

<p align="justify"><strong>3. app.py:</strong> implementa a interface de monitoramento utilizando Streamlit, apresentando indicadores, gráficos, resultados de consultas e informações sobre o comportamento dos agentes.</p>

<p align="justify"><strong>4. generator.py:</strong> simula o tráfego de execução dos agentes, produzindo eventos operacionais e cenários de falhas utilizados na avaliação da infraestrutura de observabilidade.</p>

<p align="justify"><strong>5. mcp_server.py:</strong> implementa o endpoint HTTP <code>POST /mcp</code>, compatível com <code>tools/call</code>. Extrai o cabeçalho W3C <code>traceparent</code> por meio do <code>TraceContextTextMapPropagator</code> e cria spans OpenTelemetry em torno das requisições e das chamadas de ferramentas.</p>

<p align="justify"><strong>6. mcp_tools_handlers.py:</strong> centraliza a lógica simulada das ferramentas bancárias (consulta de cliente, cartões ativos e emissão de segunda via) despachadas dinamicamente pelo servidor MCP.</p>

<p align="justify"><strong>7. worker_drift.py:</strong> executa o processamento relacionado à avaliação de embeddings e à identificação de alterações na distribuição dos dados, disponibilizando resultados para o monitoramento.</p>

<p align="justify"><strong>8. scripts/parse_traces.py:</strong> lê os logs estruturados do <code>ConsoleSpanExporter</code> emitidos pelo container <code>mcp_server</code>, calcula a duração em milissegundos (<code>dur_ms</code>), converte o horário para fuso local e exibe os dados em formato JSONL, tabela ordenada (<code>--format table</code>) ou árvore hierárquica (<code>--format tree</code>).</p>

<p align="justify"><strong>9. Dockerfile:</strong> define as instruções necessárias para construir a imagem Docker utilizada pela aplicação.</p>

<p align="justify"><strong>10. docker-compose.yml:</strong> descreve os serviços, suas configurações e dependências, permitindo inicializar e administrar o ambiente integrado por meio do Docker Compose.</p>

<p align="justify"><strong>11. Makefile:</strong> centraliza os comandos de automação para provisionamento do bucket S3, configuração das variáveis de ambiente, geração de segredos, inicialização dos serviços e visualização dos traces.</p>

<p align="justify"><strong>12. requirements.txt:</strong> relaciona as bibliotecas Python necessárias para execução dos componentes do projeto, incluindo <code>duckdb</code>, <code>fastapi</code>, <code>uvicorn</code>, <code>opentelemetry-api</code> e <code>opentelemetry-sdk</code>.</p>

<p align="justify"><strong>13. __pycache__/:</strong> diretório gerado automaticamente pelo Python para armazenar arquivos de bytecode compilado. Não representa um componente funcional da aplicação e não deve ser versionado no Git.</p>

## 4. Como executar o projeto

<p align="justify">O repositório disponibiliza um <code>Makefile</code> para automatizar o provisionamento dos recursos AWS, a preparação das variáveis de ambiente, a geração de segredos e a inicialização dos serviços. O alvo padrão <code>all</code> executa as quatro etapas necessárias para preparar e iniciar o ambiente.</p>

### 4.1. Clonagem do repositório

```bash
git clone https://github.com/rodfloripa/Projeto113
cd Projeto113
```

### 4.1.1. Configuração Segura do Arquivo `.env`

<p align="justify">Para preencher o arquivo <code>.env</code> do Projeto113 com segurança, mantenha o bucket S3 e a região AWS já definidos no projeto e gere valores aleatórios fortes para os segredos utilizados pelo Langfuse e pela autenticação local. Nunca reutilize valores de exemplo ou placeholders como credenciais reais e não versione o arquivo <code>.env</code> no repositório Git.</p>

#### Variáveis AWS

<p align="justify">As variáveis <code>AWS_BUCKET</code> e <code>AWS_DEFAULT_REGION</code> devem manter os valores definidos na configuração atual do projeto:</p>

```bash
AWS_BUCKET=agent-monitor-634510061385-us-east-1
AWS_DEFAULT_REGION=us-east-1
```

<p align="justify">As variáveis <code>AWS_ACCESS_KEY_ID</code> e <code>AWS_SECRET_ACCESS_KEY</code> devem conter credenciais de um usuário IAM com permissões restritas ao bucket S3 utilizado pelo projeto, evitando o uso de credenciais da conta root. Caso a máquina já esteja autenticada por meio do arquivo <code>~/.aws/credentials</code> ou do AWS SSO, e o arquivo <code>docker-compose.yml</code> não exija explicitamente essas variáveis, é possível evitar sua duplicação no arquivo <code>.env</code>.</p>

#### Geração dos Segredos do Langfuse e da Autenticação Local

<p align="justify">Os segredos utilizados pelo Langfuse e pela autenticação local devem ser gerados aleatoriamente, utilizando ferramentas criptográficas disponíveis no sistema operacional. O procedimento abaixo cria o arquivo <code>.env</code> diretamente no diretório do projeto, mantendo os parâmetros AWS definidos e gerando novos valores para os segredos.</p>

```bash
cd "/home/rodney/Projetos Github/agent-monitor"

cat << EOF > .env
AWS_BUCKET=agent-monitor-634510061385-us-east-1
AWS_DEFAULT_REGION=us-east-1
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...

NEXTAUTH_SECRET=$(openssl rand -base64 32)
SALT=$(openssl rand -base64 24)
ENCRYPTION_KEY=$(openssl rand -hex 32)
EOF
```

<p align="justify">As credenciais AWS apresentadas no exemplo devem ser substituídas por credenciais válidas da conta utilizada. Os valores dos segredos locais são gerados automaticamente pelo OpenSSL, sem a necessidade de definir manualmente strings aleatórias.</p>

<p align="justify">Cada variável possui uma finalidade e um formato específico:</p>

- **<code>NEXTAUTH_SECRET</code>:** segredo criptográfico utilizado pela autenticação NextAuth, gerado em formato Base64 por meio do comando <code>openssl rand -base64 32</code>.
- **<code>SALT</code>:** valor aleatório utilizado pelo Langfuse em operações criptográficas, conforme a configuração da versão instalada. Pode ser gerado por <code>openssl rand -base64 24</code>.
- **<code>ENCRYPTION_KEY</code>:** chave utilizada para operações de criptografia, gerada por <code>openssl rand -hex 32</code>, produzindo exatamente 32 bytes representados por 64 caracteres hexadecimais.

#### Proteção e Conferência do Arquivo

<p align="justify">Após a geração do arquivo <code>.env</code>, é necessário restringir suas permissões de leitura e escrita ao usuário proprietário, garantir que ele esteja protegido pelo <code>.gitignore</code> e verificar se o Git não está preparando esse arquivo para versionamento.</p>

```bash
chmod 600 .env

grep -qE '^\.env$' .gitignore || echo ".env" >> .gitignore

git status --short .env
```

<p align="justify">O comando <code>chmod 600</code> restringe o acesso ao arquivo, enquanto a inclusão de <code>.env</code> no <code>.gitignore</code> evita que ele seja adicionado acidentalmente ao repositório. A conferência com <code>git status</code> permite verificar a situação do arquivo em relação ao controle de versão.</p>

#### Validação das Configurações do Docker Compose

<p align="justify">Antes de iniciar os serviços do projeto, é importante verificar se o arquivo <code>docker-compose.yml</code> exige outras variáveis de ambiente, como <code>DATABASE_URL</code>, <code>LANGFUSE_PUBLIC_KEY</code> ou <code>LANGFUSE_SECRET_KEY</code>. Essas variáveis devem ser configuradas de acordo com os serviços efetivamente utilizados e com a versão instalada do Langfuse.</p>

```bash
docker compose config
```

<p align="justify">Após validar as configurações e confirmar que as dependências estão corretamente definidas, o ambiente pode ser iniciado por meio do comando <code>make dash</code>, conforme as instruções do <code>Makefile</code>.</p>
```

**Atenção:** para executar o bloco de geração, o diretório deve ser o mesmo em que você clonou o Projeto113.

### 4.2. Inicialização do ambiente

```bash
# Provisiona o bucket, prepara o ambiente,
# gera os segredos e inicializa os serviços.
make
```

<p align="justify">A execução do comando <code>make</code> inicia automaticamente a sequência de provisionamento definida no projeto. O bucket padrão configurado é <code>agent-monitor-634510061385-us-east-1</code>. A região é obtida da configuração do AWS CLI, utilizando <code>us-east-1</code> como alternativa caso não exista uma região configurada.</p>

### 4.3. Verificação e operação diária

```bash
# Verifica as variáveis de ambiente.
make check-env

# Exibe o estado dos containers.
make ps

# Consulta os logs dos serviços.
make logs

# Reinicia os serviços definidos pelo alvo.
make restart-langfuse
```

Visualização do dashboard

<p align="justify">Para reconstruir, iniciar o serviço <code>dashboard</code> e exibir o endereço de acesso, utilize o alvo <code>dash</code> do <code>Makefile</code>. A aplicação fica disponível em <strong><code>http://localhost:8501</code></strong>.</p>

```bash
# Reconstrói, sobe o dashboard e exibe a URL de acesso
make dash

# Acompanha os logs do dashboard em tempo real
make dash-logs
```

### 4.4. Validação do servidor MCP e visualização de traces

<p align="justify">Além dos comandos de inicialização do ambiente principal, o servidor MCP pode ser iniciado individualmente para validar a exposição do endpoint HTTP, a execução das ferramentas e a propagação do contexto distribuído por meio do OpenTelemetry.</p>

**Inicialização do servidor MCP:**

```bash
# Reconstrói e inicializa o serviço mcp_server.
docker compose up -d --build mcp_server
```

**Execução de uma chamada JSON-RPC/MCP:**

```bash
# Dispara tools/call com traceparent W3C explícito.
curl -sS -X POST http://localhost:8000/mcp \
  -H "Content-Type: application/json" \
  -H "traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {
      "name": "query_recent_errors",
      "arguments": {
        "limit": 3
      }
    }
  }'
```

**Inspeção dos traces em JSONL, tabela e árvore:**

```bash
# Saída JSONL com horário e duração (dur_ms)
make traces n=400

# Visão em tabela ordenada cronologicamente
make traces-table n=400

# Visão em árvore hierárquica agrupada por trace_id
make traces-tree n=400
```

> **Dica:** como cada span do `ConsoleSpanExporter` ocupa múltiplas linhas no log do Docker, utilize janelas como `n=120` a `n=400` para evitar cortar blocos JSON pela metade.

### 4.5. Exemplo visual de execução multi-step (OpenTelemetry)

<p align="center">
  <!-- Substitua o caminho abaixo pelo arquivo da imagem no repositório -->
  <img src="docs/images/fig1.png" alt="Tabela e árvore de traces OpenTelemetry no terminal" width="900">
</p>

<p align="center"><em>Figura 1 — Saída combinada de <code>make traces-table n=400</code> e <code>make traces-tree n=400</code> para um fluxo multi-step no servidor MCP.</em></p>

<p align="center">
  <!-- Substitua o caminho abaixo pelo arquivo da imagem no repositório -->
  <img src="docs/images/fig2.png" alt="Graficos" width="900">
</p>

<p align="center"><em>Figura 1 — Graficos</em></p>


**Como interpretar a figura:**

1. **Mesmo `trace_id` para todo o fluxo:** todas as linhas compartilham o identificador `047d02ad` (`0x047d02ad4e57ab529e3225712ff5a1bf`), confirmando que as chamadas sequenciais pertencem à mesma execução do agente graças à propagação do cabeçalho W3C `traceparent`.
2. **Tabela cronológica (`make traces-table`):** exibe horário local (`TIME_LOC`), identificadores curtos (`TRACE`, `SPAN`, `PARENT`), duração em milissegundos (`DUR_MS`), status (`ST`: `200` para HTTP ou `OK`/`FAIL` para ferramentas) e nome do span (`NAME`).
   * Em `10:14:51.543`, a chamada `POST /mcp` (`d046d9`, `104.53 ms`) executa `mcp.tool.get_active_cards` (`bccc50`, `102.11 ms`, `OK`).
   * Em `10:14:51.652`, a chamada `POST /mcp` (`a40972`, `119.56 ms`) executa `mcp.tool.issue_replacement_card` (`b73b5c`, `117.52 ms`, `OK`).
   * O overhead do framework (`fastapi.dependencies` ~`0.09 ms` e `fastapi.serialization` ~`0.10 ms`) é desprezível frente ao tempo das ferramentas.
3. **Árvore hierárquica (`make traces-tree`):** agrupa os spans por `trace_id` e mostra a relação pai → filho (`mcp.request` → `mcp.tool.*` e `POST /mcp` → `fastapi.*`). Como o `parent_id` `b2f198` pertence ao span do agente cliente (fora do log do container), cada chamada HTTP aparece no primeiro nível da árvore.

## 5. Referência dos alvos do Makefile

<p align="justify">O <code>Makefile</code> centraliza as operações necessárias para provisionar, administrar e inspecionar o ambiente.</p>

| Alvo | Responsabilidade |
|:---|:---|
| `make` / `make all` | Executa sequencialmente as etapas `step1-bucket`, `step2-env`, `step3-secrets` e `step4-up`. |
| `step1-bucket` | Verifica a existência do bucket com `aws s3api head-bucket` e realiza sua criação com `aws s3 mb`, quando necessário. |
| `step2-env` | Copia `.env.example` para `.env`, caso o arquivo ainda não exista, e configura as variáveis relacionadas ao acesso AWS. |
| `step3-secrets` | Substitui valores de exemplo de `NEXTAUTH_SECRET`, `SALT` e `ENCRYPTION_KEY` por segredos gerados com `openssl`. |
| `step4-up` | Executa `check-env`, inicializa os serviços com `docker compose up --build -d` e apresenta o estado dos containers. |
| `check-env` | Verifica as configurações necessárias para execução do ambiente. |
| `ps` | Exibe o estado dos containers. |
| `logs` | Permite consultar os registros de execução dos serviços. |
| `restart-langfuse` | Executa o reinício dos serviços `generator` e `dashboard`. |
| `traces` | Extrai spans OpenTelemetry dos logs do `mcp_server` em formato JSONL (aceita `n=<linhas>`). |
| `traces-tail` | Atalho para `make traces` com limite configurável via `n=` (padrão `200`). |
| `traces-table` | Exibe os spans em tabela alinhada e ordenada por horário local (`-03:00`). |
| `traces-tree` | Exibe os spans agrupados em árvore hierárquica por `trace_id`. |

### 5.1. Pontos de atenção na automação

<p align="justify">A análise do <code>Makefile</code> identificou alguns aspectos que merecem atenção para a manutenção do projeto:</p>

1. **Nome do alvo `restart-langfuse`:** apesar da nomenclatura, o comando reinicia os serviços `generator` e `dashboard`, não correspondendo diretamente ao serviço Langfuse.
2. **Ausência de alvo `down`:** o arquivo não disponibiliza um comando específico para interromper todo o ambiente. Recomenda-se adicionar um alvo que execute `docker compose down`.
3. **Credenciais AWS:** o arquivo `.env` contém informações sensíveis. Portanto, deve permanecer fora do controle de versão, com o arquivo `.env.example` disponibilizado apenas como modelo de configuração.
4. **Indentação do `Makefile`:** todas as linhas de receita devem iniciar com caractere `TAB` real (nunca espaços), evitando o erro `missing separator`.
5. **Validação antes do rebuild:** recomenda-se executar `python3 -m py_compile` sobre os arquivos Python alterados antes de reconstruir os containers.
6. **Dependências no build do `mcp_server`:** certifique-se de que `duckdb` conste no `requirements.txt` e que o `docker-compose.yml` exponha a porta `8000:8000`.

## 6. Métricas e indicadores do dashboard

<p align="justify">O dashboard consolida indicadores operacionais e de qualidade, organizados em diferentes categorias. Além das métricas tradicionais de observabilidade, foram incorporados indicadores associados aos conceitos de engenharia de agentes apresentados por Michael Albada(Construindo Aplicações com Agentes de IA: Projeto e Implementação de Sistemas Multiagentes), ampliando a capacidade de identificar gargalos, instabilidades e degradações de comportamento.</p>

### 6.1. Indicadores operacionais e de desempenho

| Camada | Métrica / Gráfico | Unidade / Limite | Interpretação operacional |
|:---|:---|:---|:---|
| KPIs | Eventos, taxa de erro, latência p95 e custo total | Contagem, `%` (>10%), `s` (>10s), `USD` | Apresenta o estado geral da operação, identificando volume, falhas, latência e consumo financeiro. |
| Gráficos básicos | Latência média por ferramenta e custo por agente | `s`, `USD` (barras com largura aproximada de `0.14`) | Identifica ferramentas com maior tempo de execução e agentes com maior custo operacional. |

### 6.2. Indicadores baseados nos conceitos de Michael Albada

| Indicador | Métrica / Gráfico | Unidade / Cálculo | Interpretação operacional |
|:---|:---|:---|:---|
| Albada #1 | Consumo de tokens por agente ao longo do tempo | Tokens / `date_trunc('hour')` | Identifica crescimento no consumo de tokens, prompts excessivamente extensos e repetição desnecessária de contexto. |
| Albada #2 | Latência p95 por ferramenta e etapa de planejamento | Segundos / `QUANTILE_CONT(..., 0.95)` | Permite identificar atrasos nas etapas de planejamento e nas chamadas de ferramentas. |
| Albada #3 | Taxa de sucesso por fluxo e versão de prompt | `%` / `status = 'ok'` | Compara a estabilidade dos fluxos e permite avaliar alterações introduzidas em diferentes versões de prompts. |
| Albada #4 | Frequência de utilização de mecanismos de contingência | `%` | Identifica a frequência de utilização de fallbacks e rotas alternativas durante a execução dos agentes. |
| Albada #5 | Acurácia real no Banking77 | `predicted_label` versus `true_label`, com confiança | Avalia a qualidade das classificações e permite identificar erros na identificação das intenções bancárias. |

### 6.3. Alertas e detecção de drift

| Indicador | Métrica / Limite | Interpretação operacional |
|:---|:---|:---|
| Ferramenta crítica | Latência em segundos | Identifica ferramentas que ultrapassam os limites operacionais estabelecidos. |
| Alucinação | Taxa percentual | Acompanha ocorrências de respostas classificadas como alucinações. |
| Retries | Máximo de 3 tentativas | Identifica repetição excessiva de chamadas e possíveis problemas de execução. |
| Drift | Índice entre `0` e `1`, com limite inferior a `0.85` | Sinaliza alterações no comportamento dos embeddings e possíveis mudanças na distribuição dos dados. |

## 7. Considerações sobre a implementação

1. **Conversão explícita de timestamps:** foram utilizados casts explícitos no DuckDB, incluindo `TRY_CAST` para os tipos `TIMESTAMPTZ` e `TIMESTAMP`, reduzindo problemas de interpretação de datas e horários durante as consultas.
2. **Padronização dos gráficos Plotly:** as barras foram configuradas com largura aproximada de `0.14`, além da explicitação das unidades utilizadas nos eixos e indicadores.
3. **Preservação dos identificadores do Parquet:** as consultas SQL foram ajustadas para respeitar os nomes reais das colunas presentes nos arquivos Parquet.
4. **Leitura localizada:** os indicadores, logs parseados e elementos de visualização foram adaptados para apresentação em português e horário local (`-03:00`).
5. **Observabilidade híbrida (Langfuse + OTel/MCP):** o Langfuse continua responsável pelo rastreamento de alto nível das execuções, enquanto o `mcp_server` adiciona propagação W3C `traceparent` via OpenTelemetry até os spans associados às ferramentas e consultas.

## 8. Conclusão

<p align="justify">O <strong>Projeto113</strong> demonstra a implementação de uma infraestrutura integrada de observabilidade para agentes de Inteligência Artificial, combinando monitoramento operacional, avaliação de qualidade, análise de custos e detecção de drift. A integração entre Python, Streamlit, Langfuse, PostgreSQL, Redis, Amazon S3, DuckDB e um endpoint MCP instrumentado com OpenTelemetry permite acompanhar diferentes dimensões do ciclo de execução dos agentes, desde a geração dos eventos até a propagação de contexto e análise dos resultados.</p>

<p align="justify">Com a adição dos alvos <code>traces</code>, <code>traces-table</code> e <code>traces-tree</code> apoiados pelo <code>scripts/parse_traces.py</code>, o diagnóstico de fluxos multi-step torna-se direto no terminal, evidenciando tanto a continuidade do <code>trace_id</code> quanto o peso real de cada ferramenta frente ao overhead do framework.</p>

</div>
