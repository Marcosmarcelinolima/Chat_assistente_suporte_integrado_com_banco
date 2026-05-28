import os
import re
import json
import psycopg2
from flask import Flask, request, jsonify, render_template
import anthropic
import openai

# Inicializar Flask
app = Flask(__name__, template_folder='templates', static_folder='static')

# Carregar variáveis do arquivo .env manualmente
def load_env():
    env_path = ".env"
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    if "=" in line:
                        key, val = line.split("=", 1)
                        os.environ[key.strip()] = val.strip()

# Carregar as variáveis de ambiente
load_env()

# Inicializar cliente Anthropic (Claude)
anthropic_client = None
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY")

if ANTHROPIC_KEY:
    try:
        # Cria o cliente usando o SDK oficial
        anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        print("-> Cliente Anthropic (Claude) inicializado.")
    except Exception as e:
        print(f"-> Erro ao inicializar o cliente Anthropic: {e}")

# Inicializar cliente OpenAI (Fallback)
openai_client = None
OPENAI_KEY = os.environ.get("CHAVE_OPEN_IA_RODRIGO") or os.environ.get("CHAVE_OPEN_IA")

if OPENAI_KEY:
    try:
        # Cria o cliente usando o SDK oficial
        openai_client = openai.OpenAI(api_key=OPENAI_KEY)
        print("-> Cliente OpenAI inicializado com sucesso!")
    except Exception as e:
        print(f"-> Erro ao inicializar o cliente OpenAI: {e}")
else:
    print("-> AVISO: 'CHAVE_OPEN_IA_RODRIGO' ou 'CHAVE_OPEN_IA' não encontrada no arquivo .env.")

def connect_db():
    """
    Estabelece conexão com o banco de dados PostgreSQL local na porta 5433.
    """
    try:
        conn = psycopg2.connect(
            host=os.environ.get("DB_HOST", "localhost"),
            database=os.environ.get("DB_NAME", "postgres"),
            user=os.environ.get("DB_USER", "postgres"),
            password=os.environ.get("DB_PASSWORD", ""),
            port=os.environ.get("DB_PORT", "5433")
        )
        return conn
    except Exception as e:
        print(f"Erro ao conectar ao banco de dados PostgreSQL: {e}")
        return None

def search_tickets(query, cursor, produto_filtro=None):
    """
    Realiza busca textual otimizada no banco de dados usando correspondência
    por palavra-chave e pontuação de relevância (Score), opcionalmente filtrando por produto.
    Retorna uma lista de tuplas contendo as informações dos tickets encontrados.
    """
    # 1. Tentar detectar e buscar por ID de ticket (ex: 1011837 ou 1.011.837)
    # Extrair todos os blocos contendo números de 4 a 8 dígitos (ignorando pontos/traços)
    numbers_in_query = []
    for part in re.split(r'[\s,;!?]+', query):
        clean_num = re.sub(r'\D', '', part)
        if len(clean_num) >= 4 and len(clean_num) <= 8:
            numbers_in_query.append(clean_num)
            
    if numbers_in_query:
        ticket_ids_to_search = []
        for num in numbers_in_query:
            ticket_ids_to_search.append(num)
            # Tentar formatar com pontos caso tenha 7 dígitos (ex: 1011837 -> 1.011.837)
            if len(num) == 7:
                formatted = f"{num[0]}.{num[1:4]}.{num[4:]}"
                ticket_ids_to_search.append(formatted)
            # Tentar formatar com pontos caso tenha 6 dígitos (ex: 101430 -> 101.430)
            elif len(num) == 6:
                formatted = f"{num[0:3]}.{num[3:]}"
                ticket_ids_to_search.append(formatted)
                
        placeholders = ", ".join(["%s"] * len(ticket_ids_to_search))
        if produto_filtro:
            sql_id = f"""
                SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo
                FROM public.tickets
                WHERE (id IN ({placeholders}) OR REPLACE(id, '.', '') IN ({placeholders})
                   OR id_caso IN ({placeholders}) OR REPLACE(id_caso, '.', '') IN ({placeholders}))
                   AND produto = %s;
            """
            params_id = (ticket_ids_to_search * 4) + [produto_filtro]
        else:
            sql_id = f"""
                SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo
                FROM public.tickets
                WHERE id IN ({placeholders}) OR REPLACE(id, '.', '') IN ({placeholders})
                   OR id_caso IN ({placeholders}) OR REPLACE(id_caso, '.', '') IN ({placeholders});
            """
            params_id = ticket_ids_to_search * 4
        try:
            cursor.execute(sql_id, params_id)
            results_id = cursor.fetchall()
            if results_id:
                print(f"Busca Híbrida: Encontrados {len(results_id)} tickets por correspondência de ID.")
                return results_id
        except Exception as e:
            print(f"Erro na busca direta por ID de ticket: {e}")

    # 2. Busca convencional por palavras-chave
    # Limpar query e extrair palavras relevantes de tamanho maior que 2
    words = [w.strip().lower() for w in re.split(r'\W+', query) if len(w.strip()) > 2]
    
    if not words:
        # Se não houver palavras úteis, traz os 3 tickets mais recentes como fallback
        if produto_filtro:
            cursor.execute("""
                SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo
                FROM public.tickets
                WHERE produto = %s
                LIMIT 3;
            """, (produto_filtro,))
        else:
            cursor.execute("""
                SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo
                FROM public.tickets
                LIMIT 3;
            """)
        return cursor.fetchall()
        
    # ETAPA 1: Busca conjuntiva restrita (AND)
    # Tenta trazer registros onde TODAS as palavras estão presentes em algum dos campos do ticket
    conditions = []
    params = []
    for w in words:
        cond = (
            "(assunto ILIKE %s OR resumo_executivo ILIKE %s OR problema_relatado ILIKE %s "
            "OR solucao_aplicada ILIKE %s OR tags ILIKE %s OR historico_completo ILIKE %s)"
        )
        conditions.append(cond)
        like_val = f"%{w}%"
        params.extend([like_val, like_val, like_val, like_val, like_val, like_val])
        
    if produto_filtro:
        sql_and = """
            SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo
            FROM public.tickets
            WHERE (""" + " AND ".join(conditions) + """) AND produto = %s
            LIMIT 5;
        """
        params.append(produto_filtro)
    else:
        sql_and = """
            SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo
            FROM public.tickets
            WHERE """ + " AND ".join(conditions) + """
            LIMIT 5;
        """
    
    try:
        cursor.execute(sql_and, params)
        results = cursor.fetchall()
        if results:
            print(f"Busca Híbrida: Encontrados {len(results)} tickets no modo AND (combinação exata).")
            return results
    except Exception as e:
        print(f"Aviso na busca AND: {e}")
        
    # ETAPA 2: Busca disjuntiva com cálculo de score (OR)
    # Se a busca AND não retornar nada, fazemos busca OR e pontuamos pela ocorrência das palavras.
    # Assunto e Tags têm maior peso (peso 2), descrição e histórico têm peso 1.
    or_conditions = []
    or_params = []
    for w in words:
        cond = (
            "(CASE WHEN assunto ILIKE %s THEN 2 ELSE 0 END + "
            "CASE WHEN tags ILIKE %s THEN 2 ELSE 0 END + "
            "CASE WHEN resumo_executivo ILIKE %s THEN 1 ELSE 0 END + "
            "CASE WHEN problema_relatado ILIKE %s THEN 1 ELSE 0 END + "
            "CASE WHEN solucao_aplicada ILIKE %s THEN 1 ELSE 0 END)"
        )
        or_conditions.append(cond)
        like_val = f"%{w}%"
        or_params.extend([like_val, like_val, like_val, like_val, like_val])
        
    score_expr = " + ".join(or_conditions)
    if produto_filtro:
        sql_or = f"""
            SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo,
                   ({score_expr}) as score
            FROM public.tickets
            WHERE ({score_expr}) > 0 AND produto = %s
            ORDER BY score DESC
            LIMIT 5;
        """
        full_params = or_params + or_params + [produto_filtro]
    else:
        sql_or = f"""
            SELECT id, id_caso, assunto, status, tipo, resumo_executivo, problema_relatado, solucao_aplicada, tags, historico_completo,
                   ({score_expr}) as score
            FROM public.tickets
            WHERE ({score_expr}) > 0
            ORDER BY score DESC
            LIMIT 5;
        """
        full_params = or_params + or_params
    
    try:
        cursor.execute(sql_or, full_params)
        results = cursor.fetchall()
        # Remove a coluna adicional 'score' antes de retornar para manter compatibilidade
        cleaned_results = [r[:-1] for r in results]
        print(f"Busca Híbrida: Encontrados {len(cleaned_results)} tickets no modo OR (pontuação de relevância).")
        return cleaned_results
    except Exception as e:
        print(f"Erro na busca OR: {e}")
        return []

def search_source_code(query, limit=3):
    """
    Realiza busca textual inteligente nos arquivos de código do ERP.
    Varre as pastas recursivamente a partir de ERP_SOURCE_CODE_PATH (lido do .env).
    """
    source_path = os.environ.get("ERP_SOURCE_CODE_PATH", "D:\\Desenvolvimento\\Loja")
    if not os.path.exists(source_path):
        print(f"Aviso: Caminho do código fonte não encontrado: {source_path}")
        return []
        
    # Extensões de arquivos relevantes
    valid_extensions = {'.cs', '.py', '.ts', '.js', '.json', '.txt', '.md'}
    # Pastas principais a serem escaneadas
    allowed_dirs = {'Vendas', 'Entregas', 'Caixa', 'Consultas', 'IntegracaoLoja', 'Integração'}
    
    # Quebrar query em palavras-chave relevantes (maiores que 3 caracteres)
    # Evita palavras muito genéricas para não dar falsos positivos em excesso
    stop_words = {'como', 'para', 'onde', 'qual', 'pode', 'erro', 'mensagem', 'sistema', 'loja', 'arquivo', 'codigo', 'fonte', 'caso', 'tickets', 'pedido', 'faturar', 'negativo'}
    keywords = [
        w.strip().lower() 
        for w in re.split(r'\W+', query) 
        if len(w.strip()) > 3 and w.strip().lower() not in stop_words
    ]
    
    # Se a lista de palavras-chave filtradas ficou vazia, pega as palavras genéricas mesmo (maiores que 2 letras)
    if not keywords:
        keywords = [w.strip().lower() for w in re.split(r'\W+', query) if len(w.strip()) > 2]
        
    if not keywords:
        return []
        
    results = []
    
    # Busca por padrão exato (ex: frases como "saldo a faturar não pode ser negativo")
    # Para capturar mensagens literais de erro do ERP
    exact_phrase = None
    clean_query = query.strip()
    if '"' in clean_query:
        matches = re.findall(r'"([^"]+)"', clean_query)
        if matches:
            exact_phrase = matches[0].lower()
    elif len(clean_query) > 10:
        # Extrai uma frase limpa
        exact_phrase = re.sub(r'[^\w\s]', '', clean_query).lower()

    # Escanear os arquivos de forma recursiva
    for root, dirs, files in os.walk(source_path):
        # Filtrar diretórios para focar apenas nas pastas permitidas no primeiro nível do walk
        # (isso evita gastar tempo varrendo pastas ocultas, build, node_modules, etc.)
        rel_path = os.path.relpath(root, source_path)
        parts = rel_path.split(os.sep)
        
        # Ignorar diretórios ocultos (começados com ponto) e pastas como bin, obj, node_modules, etc.
        if any(p.startswith('.') or p.lower() in {'bin', 'obj', 'node_modules', 'dist', 'out', 'packages'} for p in parts):
            continue
            
        # Se for o nível raiz ou o primeiro subnível, restringe às pastas permitidas
        if rel_path != '.' and parts[0] not in allowed_dirs:
            continue
            
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext not in valid_extensions:
                continue
                
            file_path = os.path.join(root, file)
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    
                content_lower = content.lower()
                matches_score = 0
                match_lines = []
                
                # 1. Se houver uma frase exata na query (como a mensagem de erro do ERP), verifica se ela está no arquivo
                if exact_phrase and exact_phrase in content_lower:
                    matches_score += 10
                    # Encontrar a linha da ocorrência
                    lines = content.splitlines()
                    for idx, line in enumerate(lines):
                        if exact_phrase in line.lower():
                            match_lines.append((idx + 1, line))
                            
                # 2. Verifica presença de palavras-chave individuais para pontuar relevância
                matched_keywords = []
                for kw in keywords:
                    if kw in content_lower:
                        matched_keywords.append(kw)
                
                if len(matched_keywords) > 0:
                    keyword_ratio = len(matched_keywords) / len(keywords)
                    matches_score += int(keyword_ratio * 5)
                    
                    # Se não encontramos linhas pela frase exata, encontrar linhas pelas palavras-chave
                    if not match_lines:
                        lines = content.splitlines()
                        for idx, line in enumerate(lines):
                            line_lower = line.lower()
                            # Se a linha contiver a maioria das palavras chave combinadas
                            matched_in_line = [kw for kw in matched_keywords if kw in line_lower]
                            if len(matched_in_line) >= min(2, len(matched_keywords)):
                                match_lines.append((idx + 1, line))
                                
                if matches_score > 0 and match_lines:
                    # Ler snippet ao redor da primeira linha correspondente
                    first_line_num, matched_line_content = match_lines[0]
                    lines = content.splitlines()
                    
                    # Contexto: 10 linhas antes e 10 linhas depois
                    start_ctx = max(0, first_line_num - 11)
                    end_ctx = min(len(lines), first_line_num + 10)
                    
                    snippet_lines = []
                    for i in range(start_ctx, end_ctx):
                        line_num = i + 1
                        prefix = "-> " if line_num == first_line_num else "   "
                        snippet_lines.append(f"{prefix}{line_num:4d} | {lines[i]}")
                        
                    snippet = "\n".join(snippet_lines)
                    
                    results.append({
                        "arquivo": os.path.relpath(file_path, source_path).replace("\\", "/"),
                        "caminho_completo": file_path.replace("\\", "/"),
                        "linha": first_line_num,
                        "conteudo_linha": matched_line_content.strip(),
                        "snippet": snippet,
                        "score": matches_score
                    })
            except Exception as e:
                # Silencioso para falhas de leitura individuais de arquivo
                continue
                
    # Ordenar por score decrescente e retornar os limit
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]

@app.route('/')
def home():
    """
    Rota principal que renderiza a interface do frontend.
    """
    return render_template('index.html')

@app.route('/api/produtos', methods=['GET'])
def list_produtos():
    """
    Retorna uma lista JSON contendo os nomes dos produtos distintos e válidos
    cadastrados na base de dados.
    """
    conn = connect_db()
    if not conn:
        return jsonify({"error": "Erro de conexão com o banco de dados."}), 500
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT DISTINCT produto 
            FROM public.tickets 
            WHERE produto IS NOT NULL AND produto != '' 
            ORDER BY produto;
        """)
        produtos = [row[0] for row in cursor.fetchall()]
        return jsonify(produtos)
    except Exception as e:
        print(f"Erro ao listar produtos: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/search', methods=['POST'])
def search():
    """
    API Endpoint para processar a busca em linguagem natural.
    Combina a busca no Postgres com a geração de diagnóstico pelo Claude/OpenAI.
    Filtra os dados e adapta a resposta com base no perfil do usuário (suporte vs cliente).
    """
    data = request.json or {}
    query = data.get("query", "").strip()
    perfil = data.get("perfil", "suporte").strip().lower()
    produto_filtro = data.get("produto", "").strip()
    
    if not query:
        return jsonify({"error": "A pesquisa não pode estar vazia."}), 400
        
    if perfil not in {"suporte", "cliente"}:
        perfil = "suporte"
        
    conn = connect_db()
    if not conn:
        return jsonify({"error": "Erro de conexão com o banco de dados local."}), 500
        
    cursor = conn.cursor()
    casos_encontrados = []
    codigo_encontrado = []
    diagnostico = ""
    
    try:
        # 1. Recuperar os casos relevantes no Postgres
        raw_casos = search_tickets(query, cursor, produto_filtro=produto_filtro)
        
        # 2. Formatar os casos para retorno e contexto da IA
        contexto_casos = []
        for row in raw_casos:
            chamado_id, id_caso, assunto, status, tipo, resumo, problema, solucao, tags, historico = row
            
            # Limpar pontos dos IDs para apresentação visual limpa
            chamado_id_limpo = chamado_id.replace(".", "") if chamado_id else ""
            id_caso_limpo = (id_caso or "").replace(".", "") if id_caso else ""
            
            # Se for perfil cliente, omitimos os IDs técnicos no payload de retorno da API por segurança
            caso_data = {
                "id": chamado_id_limpo if perfil == "suporte" else "",
                "id_caso": id_caso_limpo if perfil == "suporte" else "",
                "assunto": assunto,
                "status": status if perfil == "suporte" else "Resolvido",
                "tipo": tipo if perfil == "suporte" else "",
                "resumo_executivo": resumo or "Sem resumo gerado.",
                "problema_relatado": problema or "Sem detalhamento do problema.",
                "solucao_aplicada": solucao or "Sem solução documentada.",
                "tags": tags or "",
                "historico_completo": historico or "" if perfil == "suporte" else ""
            }
            casos_encontrados.append(caso_data)
            
            # Formatação do contexto da IA dependendo do perfil
            if perfil == "suporte":
                contexto_casos.append(
                    f"--- CASO {chamado_id_limpo} (ID CRM: {id_caso_limpo}) ---\n"
                    f"Assunto: {assunto}\n"
                    f"Módulos/Tags: {tags}\n"
                    f"Problema: {problema}\n"
                    f"Solução Documentada: {solucao}\n"
                    f"Resumo do Caso: {resumo}\n"
                )
            else:
                # Perfil cliente: sanitizado de IDs e referências técnicas
                contexto_casos.append(
                    f"--- CASO DE REFERÊNCIA ---\n"
                    f"Assunto: {assunto}\n"
                    f"Módulos/Tags: {tags}\n"
                    f"Problema do Cliente: {problema}\n"
                    f"Solução Funcional: {resumo or solucao}\n"
                )
                
        contexto_str = "\n".join(contexto_casos) if contexto_casos else "Nenhum caso resolvido correspondente encontrado na base."
        
        # 3. Realizar busca no código-fonte se for perfil suporte
        contexto_codigo_str = ""
        if perfil == "suporte":
            codigo_encontrado = search_source_code(query)
            contexto_codigo = []
            for item in codigo_encontrado:
                contexto_codigo.append(
                    f"--- REGRA DE NEGÓCIO NO CÓDIGO FONTE ({item['arquivo']}) ---\n"
                    f"Arquivo: {item['arquivo']}\n"
                    f"Linha aproximada da regra: {item['linha']}\n"
                    f"Trecho de Código:\n{item['snippet']}\n"
                )
            contexto_codigo_str = "\n".join(contexto_codigo) if contexto_codigo else "Nenhuma regra de negócio correspondente localizada diretamente no código fonte."

        # 4. Definir prompts de acordo com o perfil
        if perfil == "suporte":
            system_prompt = (
                "Você é o assistente virtual especialista de suporte técnico de nível 2 para o nosso sistema ERP.\n"
                "O seu objetivo é ajudar o analista a diagnosticar e propor uma solução rápida para o problema relatado com base nos casos resolvidos semelhantes e no código fonte do ERP fornecido.\n\n"
                "Instruções obrigatórias:\n"
                "1. Classifique a sua resposta no topo começando EXATAMENTE com uma destas três tags em maiúsculas:\n"
                "   - [CLASSIFICAÇÃO: CONFIGURAÇÃO] -> Se o caso for resolvido ajustando parâmetros, permissões, cadastros ou regras no sistema.\n"
                "   - [CLASSIFICAÇÃO: ATUALIZAÇÃO] -> Se for necessário atualizar a versão do ERP ou baixar patches porque era um bug corrigido.\n"
                "   - [CLASSIFICAÇÃO: SUPORTE NÍVEL 2] -> Se a solução exigir alguma ação manual no banco de dados do cliente (scripts, inserts), liberação especial ou infraestrutura.\n\n"
                "2. Redija um diagnóstico claro, estruturado e resumido explicando o que está acontecendo e o passo a passo para resolver o problema, baseando-se nas soluções encontradas nos casos de referência e nas regras/validações identificadas no código fonte fornecido.\n"
                "3. Se as referências fornecidas não contiverem a solução ou não forem relevantes para o caso, classifique como [CLASSIFICAÇÃO: SUPORTE NÍVEL 2] e informe que não há histórico idêntico na base, propondo uma investigação genérica.\n"
                "4. Escreva em Português do Brasil de forma extremamente amigável, clara e objetiva. Use formatação Markdown (negritos, listas) para estruturar a resposta.\n"
                "5. REGRAS ESTRITAS DE NOMENCLATURA E FORMATAÇÃO:\n"
                "   - NUNCA use os termos 'ticket' ou 'tickets' na sua resposta (seja em maiúsculas, minúsculas ou misto). Use sempre 'Caso' ou 'Casos'.\n"
                "   - NUNCA formate números de casos ou chamados com pontos. Exiba-os sempre de forma limpa (ex: escreva '1027595' e nunca '1.027.595').\n"
                "   - Sempre que você fizer referência a um caso do contexto na sua explicação, adicione um hyperlink markdown no padrão: `[Caso #<chamado_id>](https://useallcloud.com.br/crm/#casos/acompanhamento/<id_caso_crm>)` usando o respectivo 'ID CRM' associado. Caso o ID CRM não esteja disponível, use o próprio chamado_id no link.\n"
                "   - Se citar regras do código fonte, aponte qual arquivo (ex: `ValidadorPedido.cs`) e as linhas correspondentes para orientar o analista."
            )
            
            produto_contexto = f"PRODUTO SELECIONADO: {produto_filtro}\n" if produto_filtro else ""
            user_prompt = (
                f"SITUAÇÃO DO USUÁRIO NO ERP:\n{query}\n\n"
                f"{produto_contexto}"
                f"CASOS DE REFERÊNCIA ENCONTRADOS NO BANCO:\n{contexto_str}\n\n"
                f"CÓDIGO FONTE E REGRAS DE SISTEMA ENCONTRADOS:\n{contexto_codigo_str}\n\n"
                "Por favor, elabore o diagnóstico técnico agora."
            )
        else:
            # Perfil Cliente: Funcional/Comercial, focado em negócios, sem código, sem IDs de casos, sem links
            system_prompt = (
                "Você é o assistente virtual especialista no nosso sistema ERP.\n"
                "O seu objetivo é ajudar o cliente final a resolver uma dúvida ou entender um erro operacional de forma simples, clara e sob a ótica de negócios (como um consultor funcional faria).\n\n"
                "Instruções obrigatórias:\n"
                "1. Explique a causa e a solução do problema de forma puramente funcional, em linguagem de negócios compreensível para qualquer usuário do sistema (ex: 'Verifique se o valor faturado não ultrapassa o saldo restante').\n"
                "2. Escreva em Português do Brasil de forma extremamente amigável, acolhedora e prestativa. Use formatação Markdown (negritos, listas) para estruturar a resposta.\n"
                "3. REGRAS ESTRITAS DE SEGURANÇA E PRIVACIDADE:\n"
                "   - NUNCA mencione caminhos de arquivos de código fonte, nomes de classes técnicas (.cs, .py, etc.), tabelas do banco de dados ou detalhes de lógica de programação.\n"
                "   - NUNCA exiba ou mencione numerações de casos de suporte interno ou chamados (ex: não escreva 'Caso #1027595' ou similar). Fale sobre 'instruções de uso' ou 'situações semelhantes' se necessário.\n"
                "   - NUNCA inclua links, URLs ou caminhos direcionados para o sistema de suporte ou CRM da empresa (ex: useallcloud.com.br/crm/...). O cliente externo não tem acesso a essas plataformas.\n"
                "   - NUNCA use a palavra 'ticket' ou 'tickets'. Fale sobre a sua situação ou dúvida de forma geral."
            )
            
            produto_contexto = f"PRODUTO SELECIONADO: {produto_filtro}\n" if produto_filtro else ""
            user_prompt = (
                f"DÚVIDA OU SITUAÇÃO DO CLIENTE NO ERP:\n{query}\n\n"
                f"{produto_contexto}"
                f"REGRAS E HISTÓRICOS DE NEGÓCIO DE REFERÊNCIA:\n{contexto_str}\n\n"
                "Por favor, elabore a explicação funcional agora."
            )

        # 5. Chamar a API do Claude ou OpenAI (fallback) para gerar o diagnóstico sintetizado
        diagnostico = ""
        openai_fallback = False
        
        if anthropic_client:
            try:
                # Tenta requisição com o Claude Haiku 4.5
                response = anthropic_client.messages.create(
                    model="claude-haiku-4-5-20251001",
                    max_tokens=1500,
                    temperature=0.1,
                    system=system_prompt,
                    messages=[
                        {"role": "user", "content": user_prompt}
                    ]
                )
                diagnostico = response.content[0].text
                print(f"Diagnóstico gerado via Claude Haiku 4.5 com sucesso ({perfil}).")
            except Exception as anth_err:
                print(f"Erro na API da Anthropic (Claude): {anth_err}. Acionando fallback para OpenAI...")
                openai_fallback = True
        else:
            openai_fallback = True
            
        if openai_fallback:
            if openai_client:
                try:
                    # Requisição com a OpenAI usando gpt-4o-mini
                    response = openai_client.chat.completions.create(
                        model="gpt-4o-mini",
                        max_tokens=1500,
                        temperature=0.1,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ]
                    )
                    diagnostico = response.choices[0].message.content
                    print(f"Diagnóstico gerado via OpenAI (gpt-4o-mini) com sucesso ({perfil}).")
                except Exception as open_err:
                    print(f"Erro na API da OpenAI: {open_err}")
                    diagnostico = (
                        "[CLASSIFICAÇÃO: SUPORTE NÍVEL 2]\n\n"
                        f"Erro de comunicação com as APIs de IA (Claude e OpenAI).\n\n"
                        f"Detalhe OpenAI: {open_err}\n\n"
                        "O banco de dados retornou os casos de referência, mas não foi possível gerar o diagnóstico por IA."
                    )
            else:
                diagnostico = (
                    "[CLASSIFICAÇÃO: CONFIGURAÇÃO]\n\n"
                    "**Aviso**: Nenhuma chave de API de IA funcional (Claude ou OpenAI) foi encontrada no arquivo `.env`.\n\n"
                    f"Para fins de visualização do MVP, encontramos os seguintes registros no banco. "
                    "Por favor, insira chaves ativas no arquivo .env para habilitar o diagnóstico gerado por IA."
                )
                
        # 6. Sanitização de Segurança Pós-IA para o Perfil do Cliente
        if perfil == "cliente":
            # Remove qualquer hyperlink completo apontando para o CRM de suporte
            diagnostico = re.sub(r'https?://[^\s)]*useallcloud\.com\.br/crm/[^\s)]*', '', diagnostico)
            # Remove qualquer menção explícita a Caso #XXXXX ou Ticket #XXXXX para evitar vazamento
            diagnostico = re.sub(r'(?:caso|ticket|chamado)\s*#?\s*\d+\.?\d*?\.?\d*?', 'caso de referência', diagnostico, flags=re.IGNORECASE)
            # Limpa links vazios decorrentes da remoção da URL, ex: [caso de referência]() ou []()
            diagnostico = re.sub(r'\[([^\]]*)\]\(\s*\)', r'\1', diagnostico)
                
    except Exception as err:
        print(f"Erro ao processar busca: {err}")
        return jsonify({"error": f"Erro interno no processamento da busca: {err}"}), 500
    finally:
        cursor.close()
        conn.close()
        
    return jsonify({
        "query": query,
        "perfil": perfil,
        "produto": produto_filtro,
        "diagnostico": diagnostico,
        "casos": casos_encontrados if perfil == "suporte" else [], # Oculta lista lateral no cliente
        "codigo_fonte": codigo_encontrado if perfil == "suporte" else [] # Oculta arquivos no cliente
    })

if __name__ == '__main__':
    print("Iniciando o servidor Flask RAG na porta 5000...")
    app.run(host='0.0.0.0', debug=True, port=5000)
