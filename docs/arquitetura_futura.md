# Notas de Arquitetura: Integração de Código Fonte e Controle de Perfis de Usuário

Este documento registra as diretrizes de arquitetura para a evolução futura da Central de IA RAG, abordando a indexação eficiente de código fonte e a diferenciação de escopo para usuários internos (Suporte Nível 2) e externos (Clientes Finais).

---

## 1. Integração de Código Fonte Sem Sobrecarga

Para buscar respostas tanto em casos resolvidos quanto no código fonte do ERP de forma rápida e eficiente, a arquitetura deve evitar consultas de API em tempo real ao Azure DevOps durante a busca. 

### A. Desacoplamento do Caminho de Pastas Físicas (Portabilidade)
Atualmente, no ambiente de desenvolvimento, o código fonte está na máquina local do desenvolvedor (`D:\Desenvolvimento\Loja`). Para garantir que a aplicação não dependa de caminhos rígidos locais ao ir para produção:
1. **Configuração via Variáveis de Ambiente (`.env`)**:
   - Criamos uma chave no arquivo `.env` (ex: `ERP_SOURCE_CODE_PATH=D:/Desenvolvimento/Loja`).
   - O backend lê essa variável de ambiente para localizar e escanear os arquivos.
2. **Independência de Ambiente**:
   - Em desenvolvimento local: aponta para a pasta física de trabalho do desenvolvedor.
   - Em homologação/produção: aponta para o diretório no servidor de aplicação onde o clone do repositório foi realizado (ex: `/app/src/loja` ou `C:\app\desenvolvimento\loja`).
   - Isso permite rodar em qualquer máquina ou servidor sem alteração no código do RAG.

### B. Comparação Técnica: API Direta do DevOps vs. Sincronização Local (Clone)

| Critério | Consulta Direta via API DevOps (Tempo de Busca) | Sincronização Local / Indexação Vetorial (Recomendado) |
| :--- | :--- | :--- |
| **Consumo de Tokens** | **Muito Alto**: Precisa enviar buscas amplas, carregar múltiplos arquivos inteiros da API e repassá-los ao contexto do LLM. | **Baixo/Otimizado**: Apenas os trechos de código/regras altamente relevantes são extraídos do banco de dados local. |
| **Tempo de Resposta** | **Lento**: Múltiplas chamadas HTTP sequenciais à API do DevOps (autenticação, busca de arquivos, download de conteúdo). | **Instantâneo**: Busca vetorial local com latência de milissegundos. |
| **Resiliência e Limites** | **Frágil**: Sujeito a limites de requisição (*rate limit*) do DevOps e indisponibilidade de rede. | **Robusto**: Banco de dados local sempre disponível, independente de conexão externa na busca. |
| **Custo de Operação** | **Elevado**: Consumo excessivo de chamadas de API e processamento de tokens. | **Mínimo**: Processamento único de indexação no push e buscas locais baratas. |

### C. Solução Proposta para Produção: Sincronização e Indexação
1. **Clone Local Superficial (Shallow Clone)**: O servidor de produção mantém um clone de leitura do código fonte do ERP usando `git clone --depth 1` para economizar espaço e carregar apenas a branch principal (`main`).
2. **Webhook do Azure DevOps**: Um webhook é configurado no repositório do DevOps para disparar um alerta à aplicação RAG a cada novo Deploy ou Push na `main`. A aplicação roda um `git pull` automático para se manter em sincronia.
3. **Indexação Vetorial das Regras**: 
   - Um script offline lê os arquivos de código (ex: `Vendas`, `Entregas`, `Caixa`, `Consultas`).
   - Um parser simples identifica validações e mensagens de erro (ex: `throw new Exception` e `uExceptionSeTrue`).
   - Esses trechos são armazenados em um banco vetorial local (como SQLite com extensão vetorial ou ChromaDB).
   - Na busca do usuário, o RAG consulta a base vetorial local e anexa ao contexto do LLM apenas as linhas de código exatas que validam aquele erro.

---

## 2. Diferenciação de Perfis (Suporte vs Cliente Externo)

É crítico que a aplicação não exponha termos técnicos do código fonte, dados confidenciais do banco de dados (scripts, inserts), numerações de casos ou links do CRM para clientes externos.

```mermaid
graph TD
    A[Usuário faz busca] --> B{Qual o perfil?}
    B -->|Suporte| C[Envia Casos + Código Fonte no Contexto]
    C --> D[System Prompt Técnico]
    D --> E[Diagnóstico Avançado com Links e Linhas de Código]
    
    B -->|Cliente Externo| F[Envia Apenas Resumos de Negócio Sanitizados]
    F --> G[System Prompt Funcional/Comercial]
    G --> H[Diagnóstico Simples de Negócio sem Códigos, Links ou Casos]
```

### Abordagem de Implementação:

### A. Controle de Payload no Backend
Ao receber a busca, o frontend deve enviar o perfil do usuário ativo (`perfil: "suporte"` ou `perfil: "cliente"`):
- **Perfil "Suporte"**: O backend carrega o código fonte associado à validação e os casos resolvidos detalhados (assunto, problema, solução e histórico de comentários).
- **Perfil "Cliente"**: O backend realiza a busca apenas em resumos funcionais de negócio, omitindo IDs de CRM, logs brutos do histórico técnico e referências a arquivos de código.

### B. Prompts do Sistema Dinâmicos (Dynamic System Prompts)
A chamada ao LLM no backend utilizará instruções de sistema customizadas de acordo com o perfil:

- **Prompt do Sistema para Suporte (Técnico)**:
  > *"Você é um engenheiro de suporte nível 2. Ajude o analista a diagnosticar o problema de forma técnica. Cite os casos de referência com hyperlinks direcionando ao CRM de suporte e aponte os arquivos de código e linhas que contêm a regra violada."*

- **Prompt do Sistema para Cliente (Funcional/Negócio)**:
  > *"Você é um assistente virtual especialista no ERP. Ajude o cliente a resolver uma dúvida ou erro operacional. Explique a causa de forma simples e sob a ótica de negócios (ex: 'Verifique se o saldo a faturar não é menor do que zero'). Não cite caminhos de código fonte, nomes de classes técnicas, numerações de casos de suporte ou links do CRM. Fale apenas sobre as regras do sistema."*

### C. Segurança e Ocultação Estrita para Clientes
Para garantir que nenhuma informação interna vaze para o cliente final:
1. **Ocultação de Links e Numerações**: No perfil do cliente, os IDs do CRM e links para o sistema de suporte são completamente omitidos. A interface não exibe a aba lateral de "Casos de Referência".
2. **Sanitização de Saída (Filtro de Segurança)**: O backend atua como uma barreira de segurança, validando a resposta gerada pelo modelo antes de enviá-la ao frontend:
   - Qualquer link para o domínio do CRM (`https://useallcloud.com.br/crm/`) ou menção a formatos de casos (ex: "Caso #1027595") é removido programaticamente ou substituído por explicações genéricas.

