

<div align="justify">

# Projeto113 — Observabilidade e Monitoramento de Agentes de IA em Tempo Real

## 1. Introdução

<p align="justify">O <strong>Projeto113</strong> implementa uma infraestrutura de observabilidade e monitoramento em tempo real para agentes de Inteligência Artificial, utilizando o conjunto de dados <strong>Banking77</strong> como referência para avaliar o comportamento de sistemas de classificação de intenções bancárias. O projeto integra telemetria operacional, análise de desempenho, detecção de desvio (<em>drift</em>) e mecanismos de alerta, aplicando conceitos de engenharia apresentados no livro <strong>Construindo Aplicações com Agentes de IA: Projeto e Implementação de Sistemas Multiagentes</strong>, de Michael Albada.</p>

<p align="justify">O problema central abordado é a dificuldade de acompanhar, de maneira integrada, o comportamento de agentes de IA em ambientes de execução contínua. Além da qualidade das classificações, é necessário monitorar latência, consumo de tokens, custos operacionais, falhas, utilização de ferramentas, tentativas de recuperação e alterações no comportamento dos dados. Sem uma infraestrutura de observabilidade, esses problemas podem permanecer ocultos até comprometer a confiabilidade da aplicação.</p>

<p align="justify">Para solucionar esse problema, a arquitetura organiza o processamento em quatro componentes principais: <code>generator</code>, responsável pela simulação de tráfego e falhas; <code>worker_drift</code>, encarregado da avaliação de embeddings e da detecção de desvios; <code>dashboard</code>, que disponibiliza a interface de monitoramento em Streamlit, na porta <code>8501</code>; e <code>Langfuse</code>, responsável pela observabilidade e pelo rastreamento das execuções, utilizando PostgreSQL e Redis como infraestrutura de apoio.</p>

<p align="justify">Os registros operacionais são armazenados em arquivos Parquet no Amazon S3, organizados no caminho <code>s3://&lt;BUCKET&gt;/logs/**/*.parquet</code>. Os resultados das avaliações de drift são persistidos em snapshots JSON no caminho <code>s3://&lt;BUCKET&gt;/drift/*.json</code>. O DuckDB realiza consultas analíticas diretamente sobre esses arquivos, permitindo consolidar os indicadores apresentados no dashboard sem exigir a implementação de uma infraestrutura adicional de processamento analítico.</p>

## 2. Arquitetura e componentes

<p align="justify">A solução adota uma arquitetura modular, separando a geração de eventos, o processamento de indicadores, a persistência dos resultados e a visualização das informações. Essa organização facilita a manutenção, permite a evolução independente dos componentes e reduz o acoplamento entre a instrumentação dos agentes e a camada de monitoramento.</p>

| Componente | Responsabilidade | Tecnologia |
|:---|:---|:---|
| `generator` | Simulação de tráfego, eventos operacionais e falhas dos agentes. | Python |
| `worker_drift` | Avaliação de embeddings e identificação de alterações na distribuição dos dados. | Python |
| `dashboard` | Apresentação de KPIs, gráficos, indicadores de qualidade e alertas. | Streamlit |
| `Langfuse` | Rastreamento de execuções, ferramentas, agentes e telemetria. | Langfuse |
| Persistência | Armazenamento de eventos e snapshots de drift. | Amazon S3 |
| Banco de dados | Persistência das informações utilizadas pelo Langfuse. | PostgreSQL |
| Cache e infraestrutura auxiliar | Suporte aos serviços do ambiente. | Redis |
| Consultas analíticas | Leitura e consolidação dos arquivos Parquet. | DuckDB |

<p align="justify">A separação entre os componentes permite acompanhar tanto aspectos operacionais quanto comportamentais dos agentes. Dessa forma, o monitoramento não se limita à disponibilidade dos serviços: também contempla a qualidade das respostas, a estabilidade dos fluxos e a evolução dos dados utilizados na classificação.</p>

## 3. Estrutura de arquivos

<p align="justify">O repositório apresenta uma organização compacta, concentrando os componentes responsáveis pela geração de eventos, processamento de drift, visualização das métricas, configuração dos serviços e automação da infraestrutura. Essa estrutura facilita a identificação das responsabilidades de cada arquivo e simplifica a manutenção da aplicação.</p>

```text
Projeto113/
├── alerts.py              # Definição e processamento dos alertas
├── app.py                 # Aplicação Streamlit e dashboard de observabilidade
├── generator.py           # Geração de tráfego, eventos e falhas simuladas
├── worker_drift.py        # Processamento de embeddings e detecção de drift
├── Dockerfile             # Definição da imagem Docker da aplicação
├── docker-compose.yml     # Orquestração dos serviços e containers
├── Makefile               # Automação do provisionamento e operação
├── requirements.txt       # Dependências Python do projeto
└── __pycache__/           # Arquivos de cache gerados pelo Python
```

### 3.1. Responsabilidade dos arquivos

<p align="justify"><strong>1. alerts.py:</strong> concentra a lógica relacionada aos alertas, permitindo identificar condições operacionais que exigem atenção durante a execução dos agentes.</p>

<p align="justify"><strong>2. app.py:</strong> implementa a interface de monitoramento utilizando Streamlit, apresentando indicadores, gráficos, resultados de consultas e informações sobre o comportamento dos agentes.</p>

<p align="justify"><strong>3. generator.py:</strong> simula o tráfego de execução dos agentes, produzindo eventos operacionais e cenários de falhas utilizados na avaliação da infraestrutura de observabilidade.</p>

<p align="justify"><strong>4. worker_drift.py:</strong> executa o processamento relacionado à avaliação de embeddings e à identificação de alterações na distribuição dos dados, disponibilizando resultados para o monitoramento.</p>

<p align="justify"><strong>5. Dockerfile:</strong> define as instruções necessárias para construir a imagem Docker utilizada pela aplicação.</p>

<p align="justify"><strong>6. docker-compose.yml:</strong> descreve os serviços, suas configurações e dependências, permitindo inicializar e administrar o ambiente integrado por meio do Docker Compose.</p>

<p align="justify"><strong>7. Makefile:</strong> centraliza os comandos de automação para provisionamento do bucket S3, configuração das variáveis de ambiente, geração de segredos e inicialização dos serviços.</p>

<p align="justify"><strong>8. requirements.txt:</strong> relaciona as bibliotecas Python necessárias para execução dos componentes do projeto.</p>

<p align="justify"><strong>9. __pycache__/:</strong> diretório gerado automaticamente pelo Python para armazenar arquivos de bytecode compilado. Não representa um componente funcional da aplicação e não deve ser versionado no Git.</p>

## 4. Como executar o projeto

<p align="justify">O repositório disponibiliza um <code>Makefile</code> para automatizar o provisionamento dos recursos AWS, a preparação das variáveis de ambiente, a geração de segredos e a inicialização dos serviços. O alvo padrão <code>all</code> executa as quatro etapas necessárias para preparar e iniciar o ambiente.</p>

### 4.1. Clonagem do repositório

```bash
git clone https://github.com/rodfloripa/Projeto113
cd Projeto113
```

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

## 5. Referência dos alvos do Makefile

<p align="justify">O <code>Makefile</code> centraliza as operações necessárias para provisionar e administrar o ambiente. A execução padrão segue uma sequência de dependências, evitando que os serviços sejam inicializados antes da preparação dos recursos e das configurações necessárias.</p>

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

### 5.1. Pontos de atenção na automação

<p align="justify">A análise do <code>Makefile</code> identificou alguns aspectos que merecem atenção para a manutenção do projeto:</p>

1. **Nome do alvo `restart-langfuse`:** apesar da nomenclatura, o comando reinicia os serviços `generator` e `dashboard`, não correspondendo diretamente ao serviço Langfuse.

2. **Ausência de alvo `down`:** o arquivo não disponibiliza um comando específico para interromper todo o ambiente. Recomenda-se adicionar um alvo que execute `docker compose down`.

3. **Credenciais AWS:** o arquivo `.env` contém informações sensíveis. Portanto, deve permanecer fora do controle de versão, com o arquivo `.env.example` disponibilizado apenas como modelo de configuração.

4. **Validação antes do rebuild:** recomenda-se executar `python3 -m py_compile` sobre os arquivos Python alterados antes de reconstruir os containers, reduzindo a possibilidade de falhas decorrentes de erros de sintaxe.

## 6. Métricas e indicadores do dashboard

<p align="justify">O dashboard consolida indicadores operacionais e de qualidade, organizados em diferentes categorias. Além das métricas tradicionais de observabilidade, foram incorporados indicadores associados aos conceitos de engenharia de agentes apresentados por Michael Albada, ampliando a capacidade de identificar gargalos, instabilidades e degradações de comportamento.</p>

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

<p align="justify">A combinação desses indicadores permite uma análise mais abrangente do comportamento dos agentes. Enquanto as métricas tradicionais identificam problemas de desempenho e infraestrutura, os indicadores complementares ajudam a compreender a eficiência do planejamento, a utilização de ferramentas, a estabilidade dos prompts e a qualidade das classificações.</p>

## 7. Considerações sobre a implementação

<p align="justify">Durante a implementação e os ajustes de visualização do dashboard, foram consolidados alguns cuidados técnicos importantes para garantir a consistência das consultas e a apresentação adequada dos indicadores.</p>

1. **Conversão explícita de timestamps:** foram utilizados casts explícitos no DuckDB, incluindo `TRY_CAST` para os tipos `TIMESTAMPTZ` e `TIMESTAMP`, reduzindo problemas de interpretação de datas e horários durante as consultas.

2. **Padronização dos gráficos Plotly:** as barras foram configuradas com largura aproximada de `0.14`, além da explicitação das unidades utilizadas nos eixos e indicadores.

3. **Preservação dos identificadores do Parquet:** as consultas SQL foram ajustadas para respeitar os nomes reais das colunas presentes nos arquivos Parquet, evitando inconsistências entre os dados persistidos e as consultas analíticas.

4. **Leitura localizada:** os indicadores e elementos de visualização foram adaptados para apresentação em português, tornando o dashboard mais acessível durante a análise operacional.

<p align="justify">Esses ajustes são importantes porque a confiabilidade de uma solução de observabilidade depende não apenas da coleta dos eventos, mas também da interpretação correta dos dados, da consistência temporal e da correspondência entre os registros armazenados e os indicadores apresentados.</p>

## 8. Conclusão

<p align="justify">O <strong>Projeto113</strong> demonstra a implementação de uma infraestrutura integrada de observabilidade para agentes de Inteligência Artificial, combinando monitoramento operacional, avaliação de qualidade, análise de custos e detecção de drift. A integração entre Python, Streamlit, Langfuse, PostgreSQL, Redis, Amazon S3 e DuckDB permite acompanhar diferentes dimensões do ciclo de execução dos agentes, desde a geração dos eventos até a análise dos resultados.</p>

<p align="justify">Um dos principais diferenciais da solução é a ampliação da observabilidade tradicional para contemplar aspectos específicos de sistemas multiagentes, como consumo de tokens, latência por ferramenta, eficiência dos fluxos, utilização de mecanismos de contingência e qualidade das classificações no Banking77. Essa abordagem aproxima o monitoramento da operação real dos agentes, permitindo identificar não apenas falhas de infraestrutura, mas também possíveis degradações de comportamento.</p>

<p align="justify">A automação por meio do <code>Makefile</code> também contribui para a reprodutibilidade do ambiente, centralizando o provisionamento dos recursos AWS, a configuração das credenciais, a geração de segredos e a inicialização dos serviços. Como melhorias futuras, recomenda-se adicionar um alvo explícito <code>down</code>, corrigir a nomenclatura de <code>restart-langfuse</code> e incorporar verificações automatizadas de sintaxe e integridade antes da reconstrução dos containers.</p>

<p align="justify">Em síntese, o projeto estabelece uma base técnica para monitoramento contínuo de agentes de IA, favorecendo a identificação antecipada de problemas, a análise de desempenho e a evolução controlada de aplicações multiagentes em ambientes de produção.</p>

</div>
