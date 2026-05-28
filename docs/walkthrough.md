# Walkthrough: Busca no Código-Fonte do ERP e Diferenciação de Perfis (Suporte vs Cliente)

Este documento resume as implementações realizadas para incorporar a busca textual inteligente no código-fonte local do ERP (`D:\Desenvolvimento\Loja`) e a segregação de perfis de usuário (Suporte Interno vs. Cliente Externo), garantindo segurança e relevância para cada público.

---

## 🛠️ Detalhamento Técnico das Implementações

### 1. Parametrização e Configurações (`.env`)
- Adicionada a variável `ERP_SOURCE_CODE_PATH=D:\Desenvolvimento\Loja` no arquivo `.env` para apontar dinamicamente para o repositório local do ERP.

### 2. Mecanismo de Busca no Código-Fonte (`app.py`)
- Implementada a função `search_source_code` que:
  - Varre recursivamente o diretório local do ERP.
  - Filtra e escaneia extensões de arquivo válidas (`.cs`, `.py`, `.ts`, `.js`, `.json`, `.txt`, `.md`).
  - Restringe a busca às pastas chaves recomendadas (`Vendas`, `Entregas`, `Caixa`, `Consultas`, `IntegracaoLoja`, `Integração`), ignorando pastas ocultas ou temporárias (`bin`, `obj`, `node_modules`, etc.).
  - Realiza correspondência de frases literais de erro ou relevância por combinação de palavras-chave, extraindo trechos de código com numeração de linhas e marcação de linha correspondente (`->`).

### 3. Diferenciação de Perfis na Rota `/api/search` (`app.py`)
- **Perfil de Suporte (Interno)**:
  - Executa a busca híbrida no banco PostgreSQL (Casos).
  - Executa a busca local no código-fonte do ERP.
  - Envia um prompt técnico à IA (Claude/OpenAI) focando em diagnósticos estruturados, caminhos de arquivo, linhas de código e referências com hyperlinks do CRM sem pontos.
- **Perfil de Cliente (Externo)**:
  - Oculta a listagem lateral de casos e snippets de código do payload de retorno da API por motivos de segurança (`casos: []`, `codigo_fonte: []`).
  - Envia um prompt de negócios ao LLM para elaborar uma resposta simples, amigável e funcional sob a perspectiva de regras comerciais, omitindo termos técnicos.
  - Aplica um filtro de higienização via Regex pós-geração da IA para expurgar referências a "Caso #XXXX", tabelas do banco ou URLs do CRM corporativo caso vazem da IA.

### 4. Interface Dinâmica (`templates/index.html`)
- Corrigida a estrutura HTML do final do arquivo (tags fechadas e resíduos eliminados).
- Adicionado um dropdown moderno no cabeçalho para alternar entre **Suporte Técnico** e **Cliente Final**.
- Integradas chamadas JavaScript assíncronas para enviar a propriedade `perfil` correspondente.
- Atualizada a interface para ocultar/exibir seções e exibir snippets de código escapados na aba lateral ao usar o perfil de Suporte.

---

## 🧪 Validação e Resultados dos Testes

Rodamos o script `test_api.py` simulando uma busca pela mensagem de erro do ERP: `"Não foi possível faturar o pedido: O saldo a faturar não pode ser negativo."` com ambos os perfis.

### 📊 Cenário 1: Perfil de Suporte (Interno)
- **Status da API**: `200 OK`
- **Resultados de Negócio (JSON)**: Retornou **5 Casos** e **3 Snippets de Código**.
- **Snippets de Código Encontrados**:
  - `Vendas/Aplicacao/Atendimentos/AplicAtendimento.cs` (Linha 903)
  - `Vendas/Aplicacao/Transacoes/Pedidos/TransCancelarSaldoPedidos/AplicTransCancelarSaldoPedido.cs` (Linha 95)
  - `Vendas/Aplicacao/Vendas/AplicVenda.cs` (Linha 1344)
- **Diagnóstico Técnico da IA**:
  - Classificado como `[CLASSIFICAÇÃO: CONFIGURAÇÃO]`.
  - Links do CRM criados com sucesso: `[Caso #1015916](https://useallcloud.com.br/crm/#casos/acompanhamento/584251)`.
  - Nenhuma palavra "ticket" utilizada.
  - Referenciou corretamente as validações presentes no código: `(AplicVenda.cs linha 1344 e AplicAtendimento.cs linha 903)`.

### 📊 Cenário 2: Perfil de Cliente (Externo)
- **Status da API**: `200 OK`
- **Resultados de Negócio (JSON)**: Retornou **0 Casos** e **0 Snippets de Código** (dados confidenciais ocultados do payload).
- **Diagnóstico Funcional da IA**:
  - Explicação amigável em nível de negócio sobre o conceito de saldo do pedido.
  - Ausência total de classes técnicas (`.cs`), links do CRM, tabelas de banco e IDs de suporte interno.
  - Linguagem simplificada voltada ao usuário final do ERP.
