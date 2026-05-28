# Plano de Implementação: Busca no Código-Fonte e Diferenciação de Perfis (Suporte vs. Cliente)

Este plano descreve as etapas para implementar a busca inteligente no código-fonte do ERP local e a diferenciação dinâmica de perfis na Central de IA (Suporte Interno vs. Cliente Externo).

## Objetivos
1. **Busca no Código-Fonte**:
   - Adicionar busca textual inteligente no código do ERP (`D:\Desenvolvimento\Loja`) para identificar arquivos de regras, validações e lançamento de exceções.
   - Enviar trechos relevantes de código ao LLM quando o usuário do suporte buscar sobre um erro ou validação.
2. **Diferenciação de Perfis**:
   - Implementar uma interface no frontend para simular a navegação como **Suporte Nível 2 (Interno)** ou **Cliente Final (Externo)**.
   - **Suporte (Interno)**: Acesso total aos casos de suporte, hyperlinks do CRM e trechos do código-fonte. Diagnóstico técnico detalhado.
   - **Cliente (Externo)**: Contexto sanitizado de negócio (resumos funcionais). IA instruída via prompt dinâmico de negócios a explicar o problema sob a ótica operacional (sem códigos, classes, links do CRM ou números de casos de suporte).
   - Ocultar referências técnicas e lista de casos no frontend quando o perfil do cliente estiver ativo.

---

## Alterações Propostas

### 1. Configurações (`.env`)
- Adicionar a variável de ambiente para mapear o caminho do código do ERP:
  ```env
  ERP_SOURCE_CODE_PATH=D:\Desenvolvimento\Loja
  ```

### 2. Backend (`app.py`)
- **Implementar Buscador de Código-Fonte**:
  - Criar a função `search_source_code(query, limit=3)` que:
    1. Acessa o diretório configurado em `ERP_SOURCE_CODE_PATH`.
    2. Varre recursivamente subpastas chaves (`Vendas`, `Entregas`, `Caixa`, `Consultas`).
    3. Filtra por extensões relevantes (ex: `.cs`, `.py`, `.ts`, `.js`, `.json`).
    4. Realiza uma busca por palavras-chave combinadas (case-insensitive) baseada na query do usuário (ex: se pesquisar por "O saldo a faturar não pode ser negativo", busca os termos "saldo", "faturar", "negativo").
    5. Para cada arquivo correspondente, extrai a linha do match e um bloco de contexto (ex: 15 linhas antes e 15 linhas depois) para manter a clareza da regra de negócio.
- **Atualizar Rota `/api/search`**:
  - Aceitar os parâmetros `perfil` (`suporte` ou `cliente`) e a query de pesquisa.
  - **Fluxo do Perfil "Suporte"**:
    - Executa `search_tickets` (casos).
    - Executa `search_source_code` (arquivos de código).
    - Constrói um contexto completo: Casos + Códigos.
    - Utiliza o **Prompt de Sistema Técnico**, orientando a IA a fazer análise detalhada e gerar hyperlinks formatados para o CRM e caminhos de arquivo.
  - **Fluxo do Perfil "Cliente"**:
    - Executa `search_tickets` apenas para obter os resumos executivos simplificados, removendo logs brutos e campos técnicos.
    - **NÃO** executa a busca no código-fonte.
    - Utiliza o **Prompt de Sistema Funcional/Comercial**, focado em regras de negócio gerais do ERP e sem expor infraestrutura, nomes de classes, caminhos de arquivo, números de casos ou URLs de suporte.
- **Filtro de Segurança para Clientes (Sanitização pós-IA)**:
  - Se `perfil == "cliente"`, o backend aplica expressões regulares na resposta gerada pelo LLM para remover hyperlinks do CRM (`https://useallcloud.com.br/crm/...`) e numerações de casos (ex: `#1027595` ou `Caso 1027595`), garantindo segurança contra vazamento acidental de dados.

### 3. Interface Frontend (`templates/index.html`)
- **Seletor de Perfil**:
  - Adicionar um seletor visual no cabeçalho (ex: Dropdown moderno ou Switch deslizante) para alternar entre "Suporte (Interno)" e "Cliente (Externo)".
- **Controle de Layout Dinâmico**:
  - Salvar o perfil selecionado no estado da aplicação JavaScript.
  - Enviar o parâmetro `perfil` no payload JSON das buscas na rota `/api/search`.
  - **Se o perfil ativo for "Cliente"**:
    - Ocultar a seção lateral de "Casos de Referência" (e também quaisquer fontes de código).
    - Limpar o histórico e renderizar um layout limpo de chat focado no usuário final.
  - **Se o perfil ativo for "Suporte"**:
    - Exibir a seção lateral exibindo duas abas ou listas: "Casos de Referência" e "Arquivos de Código-Fonte Encontrados".
- **Visualização das Fontes de Código**:
  - Apresentar na interface (abaixo ou junto com os casos de referência) os arquivos de código correspondentes encontrados, com caminhos relativos clicáveis (ou visualizáveis) e marcações de linhas para facilitar a vida do analista de suporte.

---

## Plano de Verificação

### 1. Verificação Automatizada/Backend
- Testar a rota `/api/search` enviando payload de teste via script Python (`check_response.py` ou similar):
  - Cenário A: `perfil: "suporte"`, `query: "O saldo a faturar não pode ser negativo"`
    - Validar que retorna dados estruturados de `casos` e de `codigo_fonte`.
    - Validar que o diagnóstico gerado contém explicações de código e hyperlinks para o CRM.
  - Cenário B: `perfil: "cliente"`, `query: "O saldo a faturar não pode ser negativo"`
    - Validar que não há chave de código de erro e que o diagnóstico não contém caminhos de código, números de casos ou links para o CRM.

### 2. Verificação Manual de Interface
- Carregar `http://127.0.0.1:5000` no navegador.
- Alternar o seletor para **Cliente**.
  - Digitar a busca pelo erro de faturamento.
  - Verificar que o painel lateral de referências sumiu, e que a resposta da IA não cita caminhos técnicos de C# nem numeração de casos.
- Alternar para **Suporte**.
  - Digitar a mesma busca.
  - Verificar que o painel lateral exibe os Casos de Referência linkados e também a seção contendo as regras encontradas no código-fonte (ex: `ValidadorPedido.cs`).
  - Clicar nos links e verificar o comportamento.
