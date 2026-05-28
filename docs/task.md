# Lista de Tarefas (Busca no Código e Perfis de Usuário)

- [x] Configurações Iniciais
  - [x] Adicionar `ERP_SOURCE_CODE_PATH` no arquivo `.env`
- [x] Backend (`app.py`)
  - [x] Implementar a lógica de busca textual inteligente no código-fonte (`search_source_code`)
  - [x] Modificar a rota `/api/search` para aceitar `perfil` e controlar condicionalmente as buscas
  - [x] Adaptar o prompt técnico (Suporte) e o prompt de negócios (Cliente)
  - [x] Implementar o filtro de segurança (sanitização pós-IA) para o perfil do cliente

- [x] Frontend (`templates/index.html`)
  - [x] Adicionar o seletor visual de Perfil (Suporte vs Cliente)
  - [x] Modificar as chamadas de busca JavaScript para passar o perfil selecionado
  - [x] Ocultar e exibir dinamicamente a área lateral de referências dependendo do perfil
  - [x] Adicionar renderização de arquivos de código-fonte encontrados na barra lateral de referências (somente no perfil Suporte)

- [x] Verificação e Testes
  - [x] Executar testes de API com ambos os perfis
  - [x] Testar cenários na interface web local


