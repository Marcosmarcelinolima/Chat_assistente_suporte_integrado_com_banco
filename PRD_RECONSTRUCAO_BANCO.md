# PRD - Reconstrução do Banco de Dados e Especificação do Projeto RAG
## Projeto: Assistente RAG para Suporte Técnico de Nível 2 (ERP)

Este documento descreve detalhadamente o funcionamento, a estrutura de dados e as regras de negócio do projeto **Assistente RAG para Suporte Técnico de Nível 2**. Ele foi projetado para que uma inteligência artificial (IA) ou um novo desenvolvedor possa compreender a arquitetura e reconstruir o banco de dados do zero a partir do arquivo CSV de entrada, garantindo a continuidade do projeto.

---

## 1. Visão Geral do Projeto

O sistema é um assistente de busca inteligente e diagnóstico baseado em RAG (Retrieval-Augmented Generation) para responder a dúvidas e resolver incidentes de clientes do ERP. Ele possui dois públicos-alvo distintos, com regras de segurança de informações específicas:
1. **Analistas de Suporte (Nível 2):** Têm acesso completo às numerações dos chamados, links internos do CRM e trechos de código-fonte relevantes do ERP associados à regra de negócio do erro.
2. **Clientes Finais:** Recebem explicações estritamente funcionais e amigáveis, sem termos técnicos (como caminhos de arquivos de código, tabelas de banco, números de chamados internos ou links do CRM).

O ecossistema é construído em Python utilizando:
* **Backend:** Flask (rodando na porta 5000 por padrão)
* **Banco de Dados:** PostgreSQL (versão 15+ recomendada, rodando na porta 5433)
* **Busca Semântica:** Extensão `pgvector` para armazenamento de vetores de embedding de 1536 dimensões (com fallback nativo no código se a extensão física não estiver disponível)
* **LLMs Integradas:** Anthropic Claude (modelo `claude-haiku-4-5-20251001` no código) e OpenAI (modelo `gpt-4o-mini` para resumos e `text-embedding-3-small` / `text-embedding-ada-002` para embeddings).

---

## 2. Arquitetura do Banco de Dados (PostgreSQL)

O banco de dados PostgreSQL utiliza duas tabelas principais no schema `public` para realizar buscas convencionais e buscas semânticas (RAG).

### 2.1. Tabela Pai: `public.tickets`
Armazena as informações estruturadas de cada ticket/caso extraído do arquivo CSV e o resumo sintetizado gerado pela IA.

| Nome da Coluna | Tipo de Dado | Restrição | Descrição |
| :--- | :--- | :--- | :--- |
| `id` | `VARCHAR(50)` | `PRIMARY KEY` | Número identificador do ticket (ex: `"1033299"`). |
| `id_caso` | `VARCHAR(50)` | - | Código interno do caso no CRM para geração de links (opcional). |
| `produto` | `VARCHAR(100)` | - | Nome do produto ou módulo do ERP ao qual o ticket pertence. |
| `assunto` | `TEXT` | - | Assunto ou título principal do ticket. |
| `status` | `VARCHAR(50)` | - | Situação atual do ticket (ex: `"Resolvido"`, `"Fechado"`). |
| `tipo` | `VARCHAR(50)` | - | Categoria do chamado (ex: `"Dúvida"`, `"Incidente"`, `"Problema"`). |
| `historico_completo` | `TEXT` | - | Histórico completo de interações e comentários de forma linearizada e limpa. |
| `resumo_executivo` | `TEXT` | - | Resumo curto (máximo 3 frases) do atendimento geral gerado por IA. |
| `problema_relatado` | `TEXT` | - | Descrição clara e simplificada do erro ou dúvida inicial trazida pelo cliente. |
| `solucao_aplicada` | `TEXT` | - | Explicação sucinta de como o problema foi solucionado ou o retorno final dado. |
| `tags` | `TEXT` | - | Palavras-chave associadas ao módulo do sistema ou causa raiz (ex: `"Faturamento, Nota Fiscal"`). |

### 2.2. Tabela Filho: `public.ticket_chunks`
Armazena os fragmentos de texto estruturados que representam o conhecimento de cada ticket e seu respectivo vetor de embedding.

| Nome da Coluna | Tipo de Dado | Restrição | Descrição |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` | `PRIMARY KEY` | Identificador autoincremental do chunk. |
| `ticket_id` | `VARCHAR(50)` | `FOREIGN KEY` referenciando `public.tickets(id)` | Relacionamento `1:N` com deleção em cascata (`ON DELETE CASCADE`). |
| `conteudo_chunk` | `TEXT` | - | Texto concatenado contendo resumo, problema, solução e tags para indexação. |
| `embedding` | `vector(1536)` ou `DOUBLE PRECISION[]` | - | Vetor numérico contendo as coordenadas semânticas de 1536 dimensões. |

> [!NOTE]
> O banco utiliza a extensão `vector` (`pgvector`) para armazenar o tipo `vector(1536)`. Caso a extensão não esteja instalada no PostgreSQL servidor, o script de migração deve implementar um fallback silencioso usando `DOUBLE PRECISION[]` (array de floats padrão do Postgres).

### 2.3. Índices Vetoriais de Performance
Para agilizar consultas semânticas à tabela `ticket_chunks`, deve ser criado um índice vetorial de alta performance se `pgvector` estiver ativo. O script tenta criar o índice **HNSW** e, em caso de erro, tenta o **IVFFlat**:

```sql
-- Opção prioritária: Índice HNSW
CREATE INDEX IF NOT EXISTS ticket_chunks_embedding_hnsw_idx 
ON public.ticket_chunks USING hnsw (embedding vector_cosine_ops);

-- Fallback em caso de erro: Índice IVFFlat
CREATE INDEX IF NOT EXISTS ticket_chunks_embedding_ivfflat_idx 
ON public.ticket_chunks USING ivfflat (embedding vector_cosine_ops);
```

---

## 3. Estrutura do Arquivo de Dados de Entrada (`CasosComComentarios.csv`)

A base de dados inicial é fornecida na raiz do projeto através do arquivo `CasosComComentarios.csv`. A IA encarregada da importação deve respeitar a estrutura de codificação e delimitadores deste arquivo para evitar corrupção de caracteres.

* **Codificação de Caracteres:** `cp1252` (Windows-1252 / ANSI)
* **Separador de Colunas:** `;` (Ponto e vírgula)
* **Tratamento de Strings:** Converter todos os valores nulos/vazios de forma segura no dataframe.
* **Colunas Mapeadas:**
  1. `NUMERO`: Código do ticket (ex: `1033299` ou `1.033.299`). Deve ser limpo de pontos (ex: `1033299`) antes de salvar.
  2. `IDCASO`: ID de relacionamento com o CRM (opcional, pode conter pontos que devem ser tratados).
  3. `PRODUTO`: Nome do sistema ou módulo (ex: `Faturamento`, `Financeiro`).
  4. `ASSUNTO`: Título descritivo do chamado.
  5. `STATUS`: Situação atual do chamado (ex: `Resolvido`).
  6. `TIPO`: Classificação do chamado (ex: `Problema`, `Dúvida`).
  7. `COMENTARIOS`: Bloco de texto contendo o histórico de interações em HTML e texto bruto.

---

## 4. Pipeline de Processamento e ETL (`popular_banco.py`)

A IA deve replicar o fluxo exato de processamento do script `popular_banco.py`, garantindo a limpeza das interações e a chamada de IA para estruturação dos dados.

### 4.1. Limpeza e Chunking dos Comentários
Os comentários na coluna `COMENTARIOS` do CSV vêm escapados em HTML e agregados. O script deve:
1. **Desescapar Entidades HTML:** Converter tags e caracteres escapados (ex: `&lt;br&gt;` para `<br>`).
2. **Parser HTML (BeautifulSoup):**
   * Substituir tags `<br>` por quebras de linha reais (`\n`).
   * Adicionar quebras de linha (`\n`) antes e depois de tags de bloco (`<p>`, `<div>`, `<li>`, `<tr>`, `<table>`, `<blockquote>`, headings de `<h1>` a `<h6>`).
   * Extrair o texto limpo, removendo as tags restantes.
3. **Divisão de Interações por Data:**
   * Utilizar a expressão regular `(\d{2}/\d{2}/\d{4} \d{2}:\d{2} -)` para segmentar os comentários em blocos individuais, uma vez que cada interação é delimitada por esse padrão de data.
4. **Remoção de Assinaturas e Textos Institucionais:**
   * Localizar termos como `"atenciosamente"` e `"para que possamos melhorar"` (case-insensitive). O texto a partir desse ponto deve ser descartado da interação individual para remover o ruído de rodapés automáticos de e-mail e pesquisas de satisfação.
   * Remover substrings repetitivas de identificação da empresa (ex: `"useall software"` ou `"useall software ltda."`).
5. **Reagrupamento:** Concatenar as interações limpas em uma string linearizada separada por quebras de linha duplas (`\n\n`), contendo o cabeçalho de data correspondente.

### 4.2. Estruturação do Ticket via IA (OpenAI `gpt-4o-mini`)
Para cada caso processado, se o banco de dados ainda não tiver os dados estruturados reais, o script deve chamar a API da OpenAI utilizando o modelo `gpt-4o-mini` configurado em **JSON Mode** para resumir o chamado.

* **System Prompt:**
  ```text
  Você é um assistente especialista em suporte de TI e análise de sistemas.
  Analise o assunto do caso e o histórico de comentários de interações abaixo e extraia as informações em formato JSON.
  O JSON de resposta deve conter exatamente as seguintes chaves:
  - "resumo_executivo": um resumo conciso e objetivo de até 3 frases sobre o atendimento geral do caso.
  - "problema_relatado": descrição clara e inteligível do problema técnico, erro ou dúvida que o cliente relatou inicialmente de forma simples.
  - "solucao_aplicada": explicação sucinta de como o problema foi resolvido ou a resposta final dada para solucionar o caso.
  - "tags": uma lista (array de strings) com tags ou palavras-chave curtas associadas ao módulo do sistema, tipo de erro, causa raiz ou assunto (ex: ["Faturamento", "Erro de Conexão", "Configuração"]).

  IMPORTANTE: Retorne APENAS o JSON válido. Não inclua blocos markdown (como ```json) ou qualquer outro texto explicativo antes ou depois.
  ```
* **User Prompt:**
  ```text
  Assunto: [ASSUNTO]
  Tipo: [TIPO]

  Histórico de Comentários:
  [HISTORICO_COMPLETO]
  ```

### 4.3. Geração de Embeddings Semânticos
Com os campos gerados pelo resumo estruturado da IA, constrói-se o bloco de texto para busca semântica (`conteudo_chunk`):
```text
Caso [NUMERO_LIMPO] | Produto: [PRODUTO] | Assunto: [ASSUNTO] | Tipo: [TIPO]
Resumo Executivo: [RESUMO_EXECUTIVO]
Problema Relatado: [PROBLEMA_RELATADO]
Solução Aplicada: [SOLUCAO_APLICADA]
Tags: [TAGS_STR]
```
Gera-se o vetor de embedding desse texto usando o modelo da OpenAI:
1. Modelo prioritário: `text-embedding-3-small` (1536 dimensões)
2. Fallback caso o modelo acima dê erro ou não seja acessível: `text-embedding-ada-002` (1536 dimensões)
3. Fallback de simulação local: Em caso de falha completa ou falta de chaves da API, gera-se um vetor normalizado de 1536 dimensões preenchido com dados aleatórios normais (`random.uniform(-1.0, 1.0)` e depois dividido pela sua norma Euclidiana).

### 4.4. Regras de Checkpoint e Upsert (Banco de Dados e Markdown)
O script de população utiliza uma lógica de **checkpoint** essencial para economizar tokens das APIs da OpenAI e Anthropic em execuções repetidas:
1. Antes de enviar as requisições para a OpenAI, o script realiza um `SELECT` no banco pelo ID do ticket.
2. Se o ticket já existir e o campo `resumo_executivo` **não** começar com a string `"Resumo simulado por IA"`, o script reaproveita os dados do banco e pula a chamada à API.
3. Se o ticket existir mas conter apenas dados gerados pelo modo simulador, e o usuário agora tiver configurado chaves da API reais, o script força a regeração via OpenAI.
4. O script executa um comando SQL `INSERT ... ON CONFLICT (id) DO UPDATE SET ...` para atualizar os dados de forma segura (Upsert).
5. Exclui quaisquer registros anteriores daquele ticket na tabela `public.ticket_chunks` e insere o novo chunk semântico gerado.
6. Cria ou sobrescreve um arquivo `.md` na pasta `casos_md/` com o padrão `[NUMERO_LIMPO].md`. O conteúdo do markdown deve seguir este template:

```markdown
# Caso [NUMERO_LIMPO]
 
## Informações Gerais
- **Assunto**: [ASSUNTO]
- **Status**: [STATUS]
- **Tipo**: [TIPO]
- **Produto**: [PRODUTO]
- **Tags**: [TAGS_STR]
- **Caso CRM**: [[IDCASO]](https://useallcloud.com.br/crm/#casos/acompanhamento/[IDCASO_NUMERICO])  <-- (Apenas se IDCASO existir, extraindo apenas os números de IDCASO)
 
---
 
## Resumo Estruturado (IA)
 
### Resumo Executivo
[RESUMO_EXECUTIVO]
 
### Problema Relatado
[PROBLEMA_RELATADO]
 
### Solução Aplicada
[SOLUCAO_APLICADA]
 
---
 
## Histórico Completo de Interações
 
[HISTORICO_COMPLETO_LIMPO]
```

---

## 5. Lógica do Servidor e Mecanismo de Busca (`app.py`)

O backendFlask expõe o frontend no index `/` e fornece APIs para busca. A principal rota de consulta é `/api/search` (POST), que recebe os parâmetros JSON:
* `query` (string de busca fornecida pelo usuário)
* `perfil` (string: `"suporte"` ou `"cliente"`)
* `produto` (string: filtro opcional de produto/módulo)

### 5.1. Busca Híbrida em Banco de Dados (`search_tickets`)
O algoritmo de recuperação de tickets estruturados busca por três vias ordenadas:

1. **Detecção de IDs de Tickets:**
   * A query é dividida em palavras. Procura-se por sequências numéricas de 4 a 8 dígitos (ex: `1011837`).
   * Se localizadas, monta versões sem pontuação e com pontuação (ex: `1.011.837` se houver 7 dígitos; `101.430` se houver 6 dígitos).
   * Executa uma consulta direta nas colunas `id` ou `id_caso` no banco de dados. Caso encontre, retorna imediatamente os registros, pulando as buscas textuais.
2. **Busca Conjuntiva (AND):**
   * Se nenhum ID for detectado, o script limpa a query e filtra palavras com comprimento superior a 2 caracteres.
   * Tenta buscar no banco de dados registros que contenham **todas** as palavras-chave combinadas em qualquer um dos campos (`assunto`, `resumo_executivo`, `problema_relatado`, `solucao_aplicada`, `tags` ou `historico_completo`). A consulta limita-se a 5 resultados.
3. **Busca Disjuntiva (OR) com Score de Relevância:**
   * Caso a busca por AND não retorne nenhum registro, executa uma busca disjuntiva (OR) para obter tickets que contenham ao menos uma das palavras da busca.
   * Atribui pesos de relevância aos campos:
     * Correspondência em `assunto` ou `tags`: **Peso 2**
     * Correspondência em `resumo_executivo`, `problema_relatado` ou `solucao_aplicada`: **Peso 1**
   * Ordena os resultados pelo score de relevância acumulado decrescente, limitando-se a 5 resultados.

### 5.2. Busca de Regras de Negócio no Código-Fonte (`search_source_code`)
Se o perfil consultado for `"suporte"`, o servidor realiza uma busca de correspondência de regras de negócio em arquivos de código-fonte locais.
* **Caminho Base do Código:** Definido pela variável de ambiente `ERP_SOURCE_CODE_PATH` (fallback local no código: `"D:\Desenvolvimento\Loja"`).
* **Extensões de Arquivos Permitidas:** `.cs`, `.py`, `.ts`, `.js`, `.json`, `.txt`, `.md`.
* **Filtro de Diretórios:** Apenas escaneia pastas associadas às áreas de negócios do ERP (ex: `Vendas`, `Entregas`, `Caixa`, `Consultas`, `IntegracaoLoja`, `Integração`). Descarta pastas como `bin`, `obj`, `node_modules`, `dist`, `packages` e diretórios ocultos (iniciados com `.`).
* **Lógica de Pontuação:**
  * Busca por frase exata delimitada por aspas duplas, ou frases longas livres nos arquivos (atribui score **10**).
  * Busca por palavras-chave individuais (atribui score baseado na proporção de palavras-chave casadas).
  * Para o arquivo correspondente de maior score, extrai um snippet contendo 10 linhas antes e 10 linhas depois da linha correspondente, marcando com `->` a linha exata do match. Limita a busca aos 3 arquivos de maior score.

### 5.3. Processamento de Diagnóstico e Geração de Respostas por IA
A rota `/api/search` unifica os casos encontrados no banco e os trechos de código coletados, montando um prompt estruturado para gerar a resposta. O prompt e os dados enviados mudam radicalmente conforme o perfil do usuário:

#### Perfil: `"suporte"`
* **Dados enviados no JSON:** Lista completa de casos contendo ID de Chamado, ID CRM, Histórico de Interações, Código-Fonte e diagnósticos.
* **Prompt do Sistema da IA:**
  * Classificar a resposta no topo usando exatamente uma das tags: `[CLASSIFICAÇÃO: CONFIGURAÇÃO]`, `[CLASSIFICAÇÃO: ATUALIZAÇÃO]` ou `[CLASSIFICAÇÃO: SUPORTE NÍVEL 2]`.
  * Fornecer diagnóstico técnico estruturado e passo a passo.
  * **Regra Estrita de Nomenclatura:** NUNCA usar as palavras "ticket" ou "tickets" (usar "Caso" ou "Casos").
  * **Regra de Formato:** Exibir IDs dos chamados sem pontos (ex: `1027595`).
  * **Regra de Hyperlinks:** Criar links markdown para os casos citados seguindo o formato: `[Caso #<chamado_id>](https://useallcloud.com.br/crm/#casos/acompanhamento/<id_caso_crm>)` usando o ID do CRM.
  * Indicar nome do arquivo de código-fonte (ex: `ValidadorPedido.cs`) e as linhas correspondentes das regras encontradas.

#### Perfil: `"cliente"`
* **Dados enviados no JSON:** IDs de chamados, históricos técnicos e código-fonte são **omitidos** do payload de retorno da API para evitar vazamento.
* **Prompt do Sistema da IA:**
  * Explicar de forma puramente funcional, em linguagem de negócios e sem jargões de programação.
  * **Regras Estritas de Segurança:**
    * NUNCA mencionar caminhos de arquivos de código (`.cs`, `.py`, etc.), nomes de classes, tabelas de bancos ou termos de programação.
    * NUNCA exibir ou mencionar numerações de casos de suporte interno. Usar termos genéricos como "casos semelhantes" ou "instruções de uso".
    * NUNCA incluir links ou caminhos que redirecionem para o CRM interno de suporte (`useallcloud.com.br/crm/...`), pois o cliente final não tem acesso.
    * NUNCA usar a palavra "ticket" ou "tickets".
* **Sanitização de Segurança Pós-IA:**
  * O backend do Flask executa uma rotina de Regex pós-geração para limpar qualquer hyperlink residual apontando para o CRM de suporte e converter citações do tipo "Caso #12345" para "caso de referência", removendo links vazios como `[]()`.

---

## 6. Configurações de Ambiente (`.env`)

Para o funcionamento completo de todas as APIs, o arquivo `.env` localizado na raiz do projeto deve conter as seguintes credenciais:

```env
# Chave da API Anthropic para geração de diagnósticos pelo Claude
ANTHROPIC_API_KEY=sua-chave-aqui-claude

# Chave da API OpenAI para geração de resumos de tickets e geração de embeddings
OPENAI_API_KEY=sua-chave-aqui-openai
# Fallbacks de nome da variável suportados pelo código:
# CHAVE_OPEN_IA=sua-chave-aqui-openai
# CHAVE_OPEN_IA_RODRIGO=sua-chave-aqui-openai

# Caminho do código fonte do ERP local para a busca de regras de negócio
ERP_SOURCE_CODE_PATH=D:\Caminho\Ate\As\Fontes\Do\ERP
```

---

## 7. Instruções para a IA do Destinatário (Passo a Passo de Reconstrução)

Se você é a IA encarregada de reconstruir este projeto e subir o banco de dados, execute as etapas a seguir na ordem indicada:

```mermaid
graph TD
    A[1. Validar Ambiente e Instalações] --> B[2. Configurar Variáveis no .env]
    B --> C[3. Executar Script setup_database.py]
    C --> D[4. Executar Script popular_banco.py]
    D --> E[5. Iniciar Servidor app.py]
    E --> F[6. Testar Consulta no Frontend]
```

1. **Validação do Ambiente:** Certifique-se de ter um banco de dados PostgreSQL rodando (preferencialmente na porta 5433, como mapeado localmente, ou altere as credenciais no arquivo `connect_db()` dos scripts).
2. **Configuração de Bibliotecas:** Instale as dependências listadas no projeto (como `psycopg2-binary`, `pandas`, `beautifulsoup4`, `openai`, `anthropic`, `flask` e opcionalmente instale a extensão `pgvector` no seu PostgreSQL local).
3. **Criação do Banco de Dados:** Execute o script `setup_database.py` no console. Ele criará as tabelas `public.tickets` e `public.ticket_chunks` e ativará a extensão `vector` caso ela esteja instalada. Se não estiver instalada, criará automaticamente a coluna de embeddings como `DOUBLE PRECISION[]`.
4. **ETL e Carga de Dados:** Coloque o arquivo `CasosComComentarios.csv` na raiz do projeto e execute o script `popular_banco.py`. Ele irá processar o CSV (com codificação `cp1252`), limpar os HTMLs dos comentários, realizar as chamadas para OpenAI para gerar os resumos estruturados e embeddings semânticos, popular o banco de dados e criar os arquivos Markdown na pasta `casos_md/`.
5. **Execução do Servidor:** Execute o backend Flask rodando `python app.py` (ou `flask run` na raiz do diretório). O servidor iniciará na porta 5000.
6. **Verificação de Funcionalidade:** Acesse `http://localhost:5000/` no navegador para abrir o painel do assistente RAG e teste consultas como `"erro ao faturar pedido saldo negativo"` nos perfis de suporte e cliente para verificar o retorno híbrido do banco, a varredura do código fonte do ERP e as respostas geradas pela IA.
