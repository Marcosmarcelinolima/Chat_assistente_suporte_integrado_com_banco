# 📘 Manual do Usuário: Assistente Inteligente de Casos ERP

Este manual foi elaborado para apresentar o funcionamento do **Assistente Inteligente de Casos ERP** a colegas de trabalho e gestores. Ele detalha como o sistema se comporta de acordo com o perfil selecionado: **Suporte Técnico (Interno)** ou **Cliente Final (Externo)**.

---

## 🚀 1. Visão Geral do Sistema

O assistente é uma ferramenta de busca inteligente baseada em IA e RAG (Retrieval-Augmented Generation). Ele integra três fontes de informação:
1. **Histórico de Casos do PostgreSQL**: Casos antigos resolvidos pela equipe.
2. **Código-Fonte do ERP**: Regras e validações escritas nos arquivos de programação do ERP local.
3. **Modelos de Linguagem Avançados**: IA (Claude 4.5/OpenAI) que consolida as informações e gera a melhor resposta.

---

## 🛠️ 2. Como Utilizar a Interface

1. **Acesse o Sistema**: Abra a aplicação no navegador através do endereço IP do servidor local: [http://192.168.1.77:5000](http://192.168.1.77:5000).
2. **Selecione o Perfil**: No topo direito do cabeçalho, selecione o perfil adequado:
   - **Suporte Técnico** (Analistas de Nível 1, Nível 2 e Desenvolvimento).
   - **Cliente Final** (Usuários do ERP).
3. **Escreva a sua dúvida**: Digite o problema ou erro exatamente como ele aparece no sistema.
4. **Clique em Pesquisar**: O sistema retornará o diagnóstico e as referências adequadas.

---

## 🧑‍💻 3. Perfil: Suporte Técnico (Interno)

Destinado aos analistas de atendimento que precisam de detalhes técnicos aprofundados para resolver bugs ou configurar o sistema para o cliente.

### O que o perfil exibe:
- **Classificação Automática do Caso**: Indica no topo se a solução exige **Configuração**, **Atualização** (bug conhecido) ou ação de **Suporte Nível 2** (scripts de banco, etc.).
- **Diagnóstico Técnico**: Explicação detalhada da causa raiz, citando regras de sistema e arquivos de código relevantes.
- **Hyperlinks para o CRM**: Menções a casos passados geram automaticamente links clicáveis diretamente para o CRM de acompanhamento interno.
- **Aba Lateral de Referências**:
  - **Casos Resolvidos Relacionados**: Lista de casos similares contendo IDs limpos (sem pontos, ex: `1015916`), resumos e o histórico completo do atendimento.
  - **Código-Fonte Relacionado**: Exibe trechos específicos de código (C#, Python, etc.) com realce dinâmico na linha de validação (ex: `ValidadorPedido.cs` na linha 1344) para que o analista saiba exatamente onde o erro é disparado no ERP.

---

## 👥 4. Perfil: Cliente Final (Externo)

Destinado ao cliente que utiliza o ERP e encontrou um impedimento ou mensagem de erro durante a operação diária.

### O que o perfil exibe:
- **Explicação Funcional**: Traduz a mensagem de erro técnica em uma linguagem puramente de negócios e processos do dia a dia (ex: explicando o conceito de "saldo de faturamento").
- **Passo a Passo de Negócio**: Instruções simples sobre o que o usuário deve conferir na tela do ERP (ex: conferir pedidos de venda, entregas em aberto ou estoque).
- **Barreira de Segurança Pós-IA**:
  - **Ocultação de Metadados**: A lista de casos internos do CRM e os trechos de código do ERP são **completamente removidos do payload de dados**.
  - **Filtro de Conteúdo**: Um mecanismo de segurança baseado em expressões regulares (Regex) higieniza o texto gerado pela IA, removendo links internos do CRM e referências a numerações de casos internos (ex: "Caso #1027595" é reescrito para "caso de referência" para não expor dados de outros clientes).

---

## 🔄 5. Comparativo de Respostas: Caso Prático

Veja como o sistema responde de maneiras diferentes para a mesma pergunta:

> **Pergunta do Usuário**: *"Não foi possível faturar o pedido: O saldo a faturar não pode ser negativo."*

### 🔴 Resposta gerada no perfil "Suporte Técnico" (Técnico e Interno)
```markdown
[CLASSIFICAÇÃO: CONFIGURAÇÃO]

## 📋 Diagnóstico Técnico
O erro ocorre porque a quantidade faturada excede a solicitada. No arquivo de código `AplicVenda.cs` (linha 1344), o sistema impede saldos menores que zero.

### 🔍 Casos Relacionados
- Resolvido no [Caso #1015916](https://useallcloud.com.br/crm/#casos/acompanhamento/584251) verificando o saldo físico de estoque.
- O [Caso #1029306](https://useallcloud.com.br/crm/#casos/acompanhamento/602945) foi fechado ajustando as entregas pendentes.

### ✅ Ações Recomendadas
1. Verificar entregas em aberto associadas ao pedido.
2. Conferir estoque físico.
```
*Além disso, o analista visualiza na barra lateral o código C# da classe `AplicVenda.cs`.*

---

### 🟢 Resposta gerada no perfil "Cliente Final" (Funcional e Seguro)
```markdown
# 🎯 Entendi sua dúvida! Vou ajudá-lo a resolver isso

Você está recebendo essa mensagem porque a quantidade que está tentando faturar agora é maior do que o saldo restante deste pedido.

## ✅ O que fazer:
1. Abra o pedido de vendas no sistema.
2. Verifique o campo **"Saldo a Faturar"** para ver o limite restante.
3. Se houver entregas parciais registradas, finalize-as antes de faturar a nota.
4. Ajuste a quantidade de itens na nota de faturamento.
```
*Nenhuma classe técnica, link do CRM ou código-fonte é exibido ou transmitido ao navegador do cliente.*

---

## 🔒 6. Arquitetura de Segurança da Informação

Para garantir que informações confidenciais do código-fonte ou dados de outros clientes (número de casos) nunca cheguem ao cliente externo, o sistema implementa segurança em camadas:

```mermaid
graph TD
    A[Mensagem do Usuário] --> B{Perfil Selecionado?}
    B -- Suporte --> C[Busca Casos SQL + Código ERP]
    B -- Cliente --> D[Busca Casos SQL]
    C --> E[Prompt Técnico de IA]
    D --> F[Prompt Funcional de IA]
    E --> G[Retorna Diagnóstico Técnico + Código + Casos]
    F --> H[Filtro de Segurança pós-IA: Remove URLs e IDs]
    H --> I[Retorna Diagnóstico Funcional Higienizado]
```

1. **Camada de Prompt**: A IA recebe diretrizes explícitas sobre o que pode ou não ser exibido no perfil cliente.
2. **Camada de Dados**: Se o perfil for cliente, as chaves de objetos de banco e código-fonte são definidas como vazias no servidor, impossibilitando a interceptação de tráfego de rede no navegador.
3. **Camada de Higienização (Filtro Regex)**: Caso a IA mencione sem querer termos técnicos, o filtro pós-processamento intercepta e higieniza a resposta antes de exibi-la.
