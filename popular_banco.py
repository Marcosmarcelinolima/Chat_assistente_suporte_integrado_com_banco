import os
import re
import html
import random
import warnings
import json
import pandas as pd
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning
import psycopg2

# Silenciar avisos do BeautifulSoup sobre textos curtos/sem HTML
warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

# Carregar variáveis do arquivo .env manualmente para evitar dependências adicionais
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

# Carregar variáveis de ambiente
load_env()

# Inicializar cliente OpenAI se a chave estiver presente
openai_client = None
OPENAI_KEY = os.environ.get("OPENAI_API_KEY") or os.environ.get("CHAVE_OPEN_IA")

if OPENAI_KEY:
    # Definir explicitamente no environ para que a lib OpenAI encontre
    os.environ["OPENAI_API_KEY"] = OPENAI_KEY
    try:
        from openai import OpenAI
        openai_client = OpenAI(api_key=OPENAI_KEY)
        print("-> Chave OpenAI encontrada (CHAVE_OPEN_IA). Resumos estruturados e embeddings reais serão gerados.")
    except ImportError:
        print("-> Biblioteca 'openai' não importada corretamente. Usando modo simulação.")
else:
    print("-> AVISO: Nenhuma chave da OpenAI encontrada (.env deve conter OPENAI_API_KEY ou CHAVE_OPEN_IA). Rodando em MODO SIMULAÇÃO.")

def clean_html(html_content):
    """
    Desescapa o conteúdo HTML, converte as tags em quebras de linha adequadas
    e retorna o texto puro com quebras de linha preservadas.
    """
    if not isinstance(html_content, str):
        return ""
    
    html_content = html.unescape(html_content)
    soup = BeautifulSoup(html_content, 'html.parser')
    
    for br in soup.find_all("br"):
        br.replace_with("\n")
        
    block_tags = ["p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote"]
    for tag in soup.find_all(block_tags):
        tag.insert_before("\n")
        tag.insert_after("\n")
        
    text = soup.get_text()
    lines = [line.strip() for line in text.splitlines()]
    cleaned = "\n".join(lines)
    
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    return cleaned.strip()

def clean_signatures_block(text):
    """
    Remove assinaturas comuns e textos institucionais que aparecem no final
    de cada comentário.
    """
    if not text:
        return ""
    
    lower_text = text.lower()
    idx_aten = lower_text.find("atenciosamente")
    idx_melh = lower_text.find("para que possamos melhorar")
    
    cut_idx = -1
    if idx_aten != -1 and idx_melh != -1:
        cut_idx = min(idx_aten, idx_melh)
    elif idx_aten != -1:
        cut_idx = idx_aten
    elif idx_melh != -1:
        cut_idx = idx_melh
        
    if cut_idx != -1:
        text = text[:cut_idx].strip()
        
    text = re.sub(r'(?i)useall software\s*(ltda)?\.?', '', text)
    return text.strip()

def split_into_comment_chunks(raw_comments):
    """
    Divide o histórico completo em comentários individuais por data.
    Retorna uma lista de tuplas (data_header, conteudo_comentario_limpo).
    """
    if not isinstance(raw_comments, str) or not raw_comments.strip():
        return []
        
    date_pattern = r'(\d{2}/\d{2}/\d{4} \d{2}:\d{2} -)'
    matches = list(re.finditer(date_pattern, raw_comments))
    
    if not matches:
        cleaned = clean_html(raw_comments)
        cleaned = clean_signatures_block(cleaned)
        if cleaned:
            return [("Interação", cleaned)]
        return []
        
    chunks = []
    for i in range(len(matches)):
        start_idx = matches[i].start()
        end_idx = matches[i+1].start() if i + 1 < len(matches) else len(raw_comments)
        
        date_header = matches[i].group(1).replace("-", "").strip()
        comment_body = raw_comments[matches[i].end():end_idx]
        
        cleaned_body = clean_html(comment_body)
        cleaned_body = clean_signatures_block(cleaned_body)
        
        if cleaned_body:
            chunks.append((date_header, cleaned_body))
            
    return chunks

def obter_resumo_ia(numero, assunto, tipo, historico_completo):
    """
    Chama a OpenAI usando gpt-4o-mini com JSON Mode para obter o resumo estruturado.
    Retorna uma tupla (resumo_executivo, problema_relatado, solucao_aplicada, tags_str).
    """
    if not openai_client:
        # Modo simulação: gera dados de teste fictícios
        tags_simuladas = [tipo, "Simulacao"]
        return (
            f"Resumo simulado por IA para o caso {numero} sobre '{assunto}'.",
            f"Problema simulado: {assunto}",
            "Solução simulada: O caso foi resolvido por simulação de script local.",
            ", ".join(tags_simuladas)
        )
        
    system_prompt = (
        "Você é um assistente especialista em suporte de TI e análise de sistemas.\n"
        "Analise o assunto do caso e o histórico de comentários de interações abaixo e extraia as informações em formato JSON.\n"
        "O JSON de resposta deve conter exatamente as seguintes chaves:\n"
        "- \"resumo_executivo\": um resumo conciso e objetivo de até 3 frases sobre o atendimento geral do caso.\n"
        "- \"problema_relatado\": descrição clara e inteligível do problema técnico, erro ou dúvida que o cliente relatou inicialmente de forma simples.\n"
        "- \"solucao_aplicada\": explicação sucinta de como o problema foi resolvido ou a resposta final dada para solucionar o caso.\n"
        "- \"tags\": uma lista (array de strings) com tags ou palavras-chave curtas associadas ao módulo do sistema, tipo de erro, causa raiz ou assunto (ex: [\"Faturamento\", \"Erro de Conexão\", \"Configuração\"]).\n\n"
        "IMPORTANTE: Retorne APENAS o JSON válido. Não inclua blocos markdown (como ```json) ou qualquer outro texto explicativo antes ou depois."
    )
    
    user_prompt = f"Assunto: {assunto}\nTipo: {tipo}\n\nHistórico de Comentários:\n{historico_completo}"
    
    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"}
        )
        
        content = response.choices[0].message.content.strip()
        data = json.loads(content)
        
        resumo_executivo = data.get("resumo_executivo", "").strip()
        problema_relatado = data.get("problema_relatado", "").strip()
        solucao_aplicada = data.get("solucao_aplicada", "").strip()
        
        tags_list = data.get("tags", [])
        if isinstance(tags_list, list):
            tags_str = ", ".join([str(t).strip() for t in tags_list if t])
        else:
            tags_str = str(tags_list).strip()
            
        return resumo_executivo, problema_relatado, solucao_aplicada, tags_str
        
    except Exception as e:
        print(f"\nErro ao chamar OpenAI para resumo do caso {numero}: {e}")
        # Retorna valores de fallback em caso de erro
        return (
            f"Erro na API ao processar: {e}",
            assunto,
            "Não foi possível extrair a solução automaticamente por IA.",
            tipo
        )

def get_embedding(text):
    """
    Gera o embedding para o texto. Usa OpenAI com fallback automático de modelos.
    Tenta primeiro 'text-embedding-3-small'. Se falhar por falta de permissão ou não encontrado,
    tenta 'text-embedding-ada-002'. Se falhar, usa simulação.
    """
    if not openai_client:
        # Vetor simulado normalizado
        dimension = 1536
        vec = [random.uniform(-1.0, 1.0) for _ in range(dimension)]
        norm = sum(x**2 for x in vec)**0.5
        return [x/norm for x in vec]

    clean_text = text.replace("\n", " ")
    
    # 1. Tentar text-embedding-3-small
    try:
        response = openai_client.embeddings.create(
            input=[clean_text],
            model="text-embedding-3-small"
        )
        return response.data[0].embedding
    except Exception as e:
        err_msg = str(e)
        # Se for erro de modelo não encontrado ou permissão de projeto, tenta o fallback
        if "model_not_found" in err_msg or "403" in err_msg or "access to model" in err_msg:
            print(f"\n[Aviso] Sem acesso ao model 'text-embedding-3-small'. Tentando fallback para 'text-embedding-ada-002'...")
            try:
                response = openai_client.embeddings.create(
                    input=[clean_text],
                    model="text-embedding-ada-002"
                )
                return response.data[0].embedding
            except Exception as e2:
                print(f"[Erro] Falha no fallback 'text-embedding-ada-002': {e2}. Usando vetor simulado.")
        else:
            print(f"\n[Erro] Erro desconhecido de embedding na OpenAI: {e}. Usando vetor simulado.")
            
    # Vetor simulado normalizado como último recurso
    dimension = 1536
    vec = [random.uniform(-1.0, 1.0) for _ in range(dimension)]
    norm = sum(x**2 for x in vec)**0.5
    return [x/norm for x in vec]

def connect_db():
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
        print(f"Erro ao conectar ao banco de dados: {e}")
        return None

def main():
    csv_file = "CasosComComentarios.csv"
    output_dir = "casos_md"
    
    # Garantir que a pasta de saída para os Markdowns exista
    os.makedirs(output_dir, exist_ok=True)
    
    # 1. Conectar ao banco de dados
    conn = connect_db()
    if not conn:
        print("Falha na conexão com o banco. O script foi abortado.")
        return
    
    conn.autocommit = True
    cursor = conn.cursor()
    print("Conectado ao PostgreSQL com sucesso na porta 5433.")
    
    # 2. Ler o CSV
    print(f"Lendo arquivo: {csv_file}")
    try:
        df = pd.read_csv(csv_file, sep=";", encoding="cp1252", dtype=str)
    except Exception as e:
        print(f"Erro ao ler o CSV: {e}")
        cursor.close()
        conn.close()
        return
        
    total_tickets = len(df)
    print(f"Total de tickets para processar: {total_tickets}")
    
    success_count = 0
    chunks_count = 0
    
    # MUDANÇA PARA TESTES PILOTO:
    # Para rodar um teste piloto rápido com poucos registros, defina o número abaixo.
    # Exemplo: LIMITE_TESTE = 3. Para processar todos os tickets da base, mude para None.
    LIMITE_TESTE = None
    
    # Loop de processamento de tickets
    for idx, row in df.iterrows():
        if LIMITE_TESTE is not None and success_count >= LIMITE_TESTE:
            print(f"\n[PILOTO] Limite de teste atingido ({LIMITE_TESTE} tickets). Interrompendo processamento.")
            break
            
        numero = str(row['NUMERO']).strip() if pd.notna(row['NUMERO']) else ""
        id_caso = str(row['IDCASO']).strip() if 'IDCASO' in row and pd.notna(row['IDCASO']) else ""
        produto = str(row['PRODUTO']).strip() if 'PRODUTO' in row and pd.notna(row['PRODUTO']) else ""
        assunto = str(row['ASSUNTO']).strip() if pd.notna(row['ASSUNTO']) else "Sem Assunto"
        status = str(row['STATUS']).strip() if pd.notna(row['STATUS']) else "Sem Status"
        tipo = str(row['TIPO']).strip() if pd.notna(row['TIPO']) else "Sem Tipo"
        raw_comments = row['COMENTARIOS']
        
        if not numero:
            continue
            
        numero_limpo = numero.replace(".", "")
            
        # Obter histórico formatado com quebras de linha
        chunks = split_into_comment_chunks(raw_comments)
        
        historico_completo_list = []
        for date_header, body in chunks:
            historico_completo_list.append(f"{date_header} -\n{body}")
            
        historico_completo = "\n\n".join(historico_completo_list) if historico_completo_list else "Sem histórico."
        
        # 3. Lógica de Checkpoint: verificar se já existe resumo estruturado válido gerado
        resumo_executivo = None
        problema_relatado = None
        solucao_aplicada = None
        tags_str = None
        
        try:
            cursor.execute("""
                SELECT resumo_executivo, problema_relatado, solucao_aplicada, tags 
                FROM public.tickets 
                WHERE id = %s;
            """, (numero,))
            res = cursor.fetchone()
            if res and res[0] and res[1] and res[2]:
                resumo_executivo_db = res[0]
                # Se o resumo existente for do modo de simulação anterior ("Resumo simulado...") 
                # e hoje tivermos a OpenAI Key real, forçamos a regeração.
                if openai_client and resumo_executivo_db.startswith("Resumo simulado por IA"):
                    print(f"Ticket {numero} possui apenas resumo simulado. Forçando regeração real via OpenAI.")
                else:
                    resumo_executivo = res[0]
                    problema_relatado = res[1]
                    solucao_aplicada = res[2]
                    tags_str = res[3] if res[3] else ""
                    print(f"Ticket {numero} já possui resumo estruturado no banco. Reutilizando (checkpoint ativo).")
        except Exception as e:
            # Em caso de qualquer erro no SELECT, segue para gerar de novo
            pass
            
        # 4. Se não possuir resumo estruturado, gera agora
        if not resumo_executivo:
            print(f"Gerando resumo via IA para o ticket {numero}...")
            resumo_executivo, problema_relatado, solucao_aplicada, tags_str = obter_resumo_ia(
                numero, assunto, tipo, historico_completo
            )
            
        # A) Inserir ou atualizar na tabela 'public.tickets' (Pai) com as novas colunas
        try:
            cursor.execute("""
            INSERT INTO public.tickets (id, id_caso, produto, assunto, status, tipo, historico_completo, resumo_executivo, problema_relatado, solucao_aplicada, tags)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                id_caso = EXCLUDED.id_caso,
                produto = EXCLUDED.produto,
                assunto = EXCLUDED.assunto,
                status = EXCLUDED.status,
                tipo = EXCLUDED.tipo,
                historico_completo = EXCLUDED.historico_completo,
                resumo_executivo = EXCLUDED.resumo_executivo,
                problema_relatado = EXCLUDED.problema_relatado,
                solucao_aplicada = EXCLUDED.solucao_aplicada,
                tags = EXCLUDED.tags;
            """, (numero, id_caso, produto, assunto, status, tipo, historico_completo, resumo_executivo, problema_relatado, solucao_aplicada, tags_str))
            
            # Limpar chunks antigos deste ticket antes de cadastrar novos (evita duplicações)
            cursor.execute("DELETE FROM public.ticket_chunks WHERE ticket_id = %s;", (numero,))
            
            # B) Criar o chunk consolidado do resumo estruturado para o RAG
            texto_chunk = (
                f"Caso {numero_limpo} | Produto: {produto} | Assunto: {assunto} | Tipo: {tipo}\n"
                f"Resumo Executivo: {resumo_executivo}\n"
                f"Problema Relatado: {problema_relatado}\n"
                f"Solução Aplicada: {solucao_aplicada}\n"
                f"Tags: {tags_str}"
            )
            
            # Gerar o vetor de embedding (real ou simulado)
            embedding_vector = get_embedding(texto_chunk)
            
            # Inserir o chunk
            cursor.execute("""
            INSERT INTO public.ticket_chunks (ticket_id, conteudo_chunk, embedding)
            VALUES (%s, %s, %s);
            """, (numero, texto_chunk, embedding_vector))
            chunks_count += 1
            
            # Gerar link do caso de suporte se id_caso existir
            link_caso_html = ""
            if id_caso:
                id_caso_limpo = re.sub(r'\D', '', id_caso)
                link_caso_html = f"\n- **Caso CRM**: [{id_caso}](https://useallcloud.com.br/crm/#casos/acompanhamento/{id_caso_limpo})"

            # C) Escrever/Atualizar o arquivo Markdown correspondente
            markdown_content = f"""# Caso {numero_limpo}
 
## Informações Gerais
- **Assunto**: {assunto}
- **Status**: {status}
- **Tipo**: {tipo}
- **Produto**: {produto}
- **Tags**: {tags_str}{link_caso_html}
 
---
 
## Resumo Estruturado (IA)
 
### Resumo Executivo
{resumo_executivo}
 
### Problema Relatado
{problema_relatado}
 
### Solução Aplicada
{solucao_aplicada}
 
---
 
## Histórico Completo de Interações
 
{historico_completo}
"""
            
            # Sanitizar o número do caso para gravação estável no Windows
            safe_numero = re.sub(r'[\\/*?:"<>|]', "_", numero_limpo)
            filename = f"{safe_numero}.md"
            filepath = os.path.join(output_dir, filename)
            
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(markdown_content)
                
            success_count += 1
            
            # Mostrar progresso periódico
            if success_count % 10 == 0 or success_count == total_tickets:
                modo_str = "OpenAI" if openai_client else "SIMULAÇÃO"
                print(f"Progresso: {success_count}/{total_tickets} casos processados | Chunks indexados: {chunks_count} (Modo: {modo_str})")
                
        except Exception as err:
            print(f"Erro crítico ao salvar caso {numero} no banco/markdown: {err}")
            
    cursor.close()
    conn.close()
    
    print("\n=======================================================")
    print("PROCESSO CONCLUÍDO COM SUCESSO!")
    print(f"Total de Tickets inseridos/atualizados: {success_count}")
    print(f"Total de Chunks vetoriais indexados: {chunks_count}")
    print("=======================================================")

if __name__ == "__main__":
    main()
