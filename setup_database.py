import os
import psycopg2
from psycopg2 import OperationalError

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

# Carregar variáveis de ambiente
load_env()

def connect_db():
    """
    Tenta conectar ao PostgreSQL local usando credenciais do arquivo .env.
    """
    try:
        host = os.environ.get("DB_HOST", "localhost")
        port = os.environ.get("DB_PORT", "5433")
        print(f"Conectando ao PostgreSQL local em {host}:{port}...")
        conn = psycopg2.connect(
            host=host,
            database=os.environ.get("DB_NAME", "postgres"),
            user=os.environ.get("DB_USER", "postgres"),
            password=os.environ.get("DB_PASSWORD", ""),
            port=port
        )
        print("Conexão estabelecida com sucesso!")
        return conn
    except OperationalError as e:
        print(f"Erro ao se conectar: {e}")
        return None

def main():
    conn = connect_db()
    if not conn:
        return
    
    # Ativa o modo autocommit para comandos DDL
    conn.autocommit = True
    cursor = conn.cursor()
    
    print("Conectado ao PostgreSQL com sucesso!")
    
    # 0. Assegurar que o schema 'public' existe e está selecionado
    try:
        cursor.execute("CREATE SCHEMA IF NOT EXISTS public;")
        cursor.execute("SET search_path TO public;")
        print("Sucesso: Schema 'public' verificado e selecionado.")
    except Exception as e:
        print(f"Aviso ao verificar schema 'public': {e}")

    # 1. Tentar ativar a extensão pgvector
    has_vector = False
    try:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;")
        print("Sucesso: Extensão 'pgvector' ativada ou já existente no banco de dados!")
        has_vector = True
    except Exception as e:
        print("\n--- AVISO SOBRE PGVECTOR ---")
        print(f"Não foi possível ativar a extensão 'vector': {e}")
        print("Motivo: A biblioteca física do pgvector não está instalada no seu servidor PostgreSQL.")
        print("Solução: Você pode instalar copiando os arquivos de DLL do pgvector para a pasta do PostgreSQL no Windows.")
        print("Prosseguindo com a criação das tabelas usando Array de Floats nativo como alternativa.")
        print("----------------------------\n")
        
    # 2. Criar a tabela 'tickets' (Tabela Pai)
    try:
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS public.tickets (
            id VARCHAR(50) PRIMARY KEY,
            id_caso VARCHAR(50),
            produto VARCHAR(100),
            assunto TEXT,
            status VARCHAR(50),
            tipo VARCHAR(50),
            historico_completo TEXT,
            resumo_executivo TEXT,
            problema_relatado TEXT,
            solucao_aplicada TEXT,
            tags TEXT
        );
        """)
        
        # Garantir a adição das colunas se a tabela já existir no banco local
        cursor.execute("ALTER TABLE public.tickets ADD COLUMN IF NOT EXISTS id_caso VARCHAR(50);")
        cursor.execute("ALTER TABLE public.tickets ADD COLUMN IF NOT EXISTS produto VARCHAR(100);")
        cursor.execute("ALTER TABLE public.tickets ADD COLUMN IF NOT EXISTS resumo_executivo TEXT;")
        cursor.execute("ALTER TABLE public.tickets ADD COLUMN IF NOT EXISTS problema_relatado TEXT;")
        cursor.execute("ALTER TABLE public.tickets ADD COLUMN IF NOT EXISTS solucao_aplicada TEXT;")
        cursor.execute("ALTER TABLE public.tickets ADD COLUMN IF NOT EXISTS tags TEXT;")
        
        print("Sucesso: Tabela 'public.tickets' (Pai) criada e atualizada com colunas de resumo e ID do caso.")
    except Exception as e:
        print(f"Erro crítico ao criar tabela 'public.tickets': {e}")
        cursor.close()
        conn.close()
        return

    # 3. Criar a tabela 'ticket_chunks' (Tabela Filho)
    try:
        if has_vector:
            # Cria a tabela com a coluna nativa 'vector' do pgvector
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS public.ticket_chunks (
                id SERIAL PRIMARY KEY,
                ticket_id VARCHAR(50) REFERENCES public.tickets(id) ON DELETE CASCADE,
                conteudo_chunk TEXT,
                embedding vector(1536) -- Dimensão padrão para modelos de RAG (ex: OpenAI)
            );
            """)
            print("Sucesso: Tabela 'public.ticket_chunks' (Filho) criada com a coluna vetorial 'vector(1536)'.")
            
            # Tentar criar índice HNSW
            try:
                cursor.execute("""
                CREATE INDEX IF NOT EXISTS ticket_chunks_embedding_hnsw_idx 
                ON public.ticket_chunks USING hnsw (embedding vector_cosine_ops);
                """)
                print("Sucesso: Índice HNSW vetorial de alta performance criado.")
            except Exception as hnsw_err:
                print(f"Aviso ao criar índice HNSW: {hnsw_err}")
                print("Tentando criar índice IVFFlat como alternativa...")
                try:
                    cursor.execute("""
                    CREATE INDEX IF NOT EXISTS ticket_chunks_embedding_ivfflat_idx 
                    ON public.ticket_chunks USING ivfflat (embedding vector_cosine_ops);
                    """)
                    print("Sucesso: Índice IVFFlat criado como alternativa.")
                except Exception as ivf_err:
                    print(f"Aviso: Não foi possível criar índices espaciais (não é crítico para poucos dados): {ivf_err}")
        else:
            # Alternativa sem pgvector: usa arrays nativos DOUBLE PRECISION[]
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS public.ticket_chunks (
                id SERIAL PRIMARY KEY,
                ticket_id VARCHAR(50) REFERENCES public.tickets(id) ON DELETE CASCADE,
                conteudo_chunk TEXT,
                embedding DOUBLE PRECISION[] -- Array de floats nativo como fallback
            );
            """)
            print("Sucesso: Tabela 'public.ticket_chunks' (Filho) criada usando DOUBLE PRECISION[] como alternativa.")
            
    except Exception as e:
        print(f"Erro ao criar tabela 'public.ticket_chunks': {e}")

    cursor.close()
    conn.close()
    print("\nConfiguração do banco de dados concluída!")

if __name__ == "__main__":
    main()
