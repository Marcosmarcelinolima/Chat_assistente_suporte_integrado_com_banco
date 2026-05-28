import os
import re
import html
import warnings
import pandas as pd
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

# Silenciar avisos do BeautifulSoup sobre textos curtos/arquivos
warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

def clean_html(html_content):
    """
    Desescapa o conteúdo HTML, converte as tags em quebras de linha adequadas
    e retorna o texto puro com quebras de linha preservadas.
    """
    if not isinstance(html_content, str):
        return ""
    
    # Desescapar entidades HTML (ex: &lt;p&gt; -> <p>)
    html_content = html.unescape(html_content)
    
    # Usar BeautifulSoup para fazer o parsing do HTML
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # Substituir tags <br> por quebras de linha reais
    for br in soup.find_all("br"):
        br.replace_with("\n")
        
    # Adicionar quebras de linha ao redor de tags de bloco para preservar a estrutura visual
    block_tags = ["p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote"]
    for tag in soup.find_all(block_tags):
        tag.insert_before("\n")
        tag.insert_after("\n")
        
    text = soup.get_text()
    
    # Limpar espaços em branco das linhas individualmente
    lines = [line.strip() for line in text.splitlines()]
    cleaned = "\n".join(lines)
    
    # Substituir múltiplas quebras de linha seguidas por no máximo duas (uma linha em branco)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    return cleaned.strip()

def clean_signatures_block(text):
    """
    Remove assinaturas comuns e textos institucionais que aparecem no final
    de cada interação de comentário.
    """
    if not text:
        return ""
    
    # Converter para minúsculo para busca insensível a maiúsculas/minúsculas
    lower_text = text.lower()
    
    # Procurar as expressões de assinatura mais comuns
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
        # Corta o texto a partir da assinatura identificada
        text = text[:cut_idx].strip()
        
    # Remover termos repetitivos soltos que possam ter restado (como o nome da empresa)
    text = re.sub(r'(?i)useall software\s*(ltda)?\.?', '', text)
    
    return text.strip()

def process_comments(raw_comments):
    """
    Divide o histórico completo de comentários em interações individuais por data,
    aplica a limpeza de HTML e assinatura a cada uma delas e reagrupa o histórico.
    """
    if not isinstance(raw_comments, str) or not raw_comments.strip():
        return "Sem histórico de comentários."
        
    # Regex para identificar datas no padrão DD/MM/AAAA HH:MM - que delimitam os comentários
    date_pattern = r'(\d{2}/\d{2}/\d{4} \d{2}:\d{2} -)'
    matches = list(re.finditer(date_pattern, raw_comments))
    
    if not matches:
        # Se não houver padrão de data, trata o bloco como comentário único
        cleaned = clean_html(raw_comments)
        return clean_signatures_block(cleaned)
        
    parts = []
    for i in range(len(matches)):
        start_idx = matches[i].start()
        end_idx = matches[i+1].start() if i + 1 < len(matches) else len(raw_comments)
        
        date_header = matches[i].group(1)
        comment_body = raw_comments[matches[i].end():end_idx]
        
        # Limpar HTML e assinaturas deste bloco de comentário
        cleaned_body = clean_html(comment_body)
        cleaned_body = clean_signatures_block(cleaned_body)
        
        # Adiciona a interação formatada
        if cleaned_body:
            parts.append(f"{date_header}\n{cleaned_body}")
        else:
            parts.append(f"{date_header}")
            
    return "\n\n".join(parts)

def main():
    csv_file = "CasosComComentarios.csv"
    output_dir = "casos_md"
    
    # Criar a pasta de saída se ela não existir
    os.makedirs(output_dir, exist_ok=True)
    
    print(f"Lendo arquivo: {csv_file}")
    
    try:
        # Lendo com codificação CP1252 (adequada para arquivos Windows-1252 / ANSI)
        df = pd.read_csv(csv_file, sep=";", encoding="cp1252", dtype=str)
    except Exception as e:
        print(f"Erro ao ler o CSV: {e}")
        return
        
    print(f"Total de tickets encontrados no CSV: {len(df)}")
    
    success_count = 0
    for idx, row in df.iterrows():
        # Tratar valores nulos de forma robusta
        numero = str(row['NUMERO']).strip() if pd.notna(row['NUMERO']) else ""
        id_caso = str(row['IDCASO']).strip() if 'IDCASO' in row and pd.notna(row['IDCASO']) else ""
        assunto = str(row['ASSUNTO']).strip() if pd.notna(row['ASSUNTO']) else "Sem Assunto"
        status = str(row['STATUS']).strip() if pd.notna(row['STATUS']) else "Sem Status"
        tipo = str(row['TIPO']).strip() if pd.notna(row['TIPO']) else "Sem Tipo"
        raw_comments = row['COMENTARIOS']
        
        if not numero:
            print(f"Linha {idx} ignorada pois a coluna NUMERO está vazia.")
            continue
            
        # Processar e limpar os comentários
        cleaned_comments = process_comments(raw_comments)
        
        # Gerar link do caso de suporte se id_caso existir
        link_caso_section = ""
        if id_caso:
            id_caso_limpo = re.sub(r'\D', '', id_caso)
            link_caso_section = f"\n## Caso CRM\n[{id_caso}](https://useallcloud.com.br/crm/#casos/acompanhamento/{id_caso_limpo})\n"
            
        # Remover pontos do número do caso
        numero_limpo = numero.replace(".", "")

        # Formatar a estrutura do Markdown solicitada
        markdown_content = f"""# Caso {numero_limpo}

## Assunto
{assunto}

## Status
{status}

## Tipo
{tipo}
{link_caso_section}
---

## Histórico Completo

{cleaned_comments}
"""
        
        # Sanitizar o número do caso para ser usado de forma segura como nome de arquivo no Windows
        safe_numero = re.sub(r'[\\/*?:"<>|]', "_", numero_limpo)
        filename = f"{safe_numero}.md"
        filepath = os.path.join(output_dir, filename)
        
        try:
            # Salvar com codificação UTF-8
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(markdown_content)
            success_count += 1
        except Exception as e:
            print(f"Erro ao salvar caso {numero}: {e}")
            
    print(f"\nProcessamento concluído! {success_count} arquivos Markdown foram gerados na pasta '{output_dir}'.")

if __name__ == "__main__":
    main()
