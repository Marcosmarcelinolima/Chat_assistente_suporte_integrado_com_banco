import pandas as pd
import os
import re
from bs4 import BeautifulSoup

# ========= CONFIG =========

CSV_PATH = "CasosComComentarios.csv"
OUTPUT_DIR = "casos_md"

# ==========================

os.makedirs(OUTPUT_DIR, exist_ok=True)

# Ler CSV
df = pd.read_csv(CSV_PATH, dtype=str)

# -------- LIMPEZA HTML --------

def limpar_html(texto):

    if pd.isna(texto):
        return ""

    # remove html
    texto = BeautifulSoup(texto, "html.parser").get_text("\n")

    # remove múltiplas linhas
    texto = re.sub(r'\n+', '\n', texto)

    # remove assinaturas comuns
    remover = [
        "Atenciosamente",
        "Useall Software",
        "Para que possamos melhorar nosso atendimento",
    ]

    linhas = texto.splitlines()

    linhas_filtradas = []

    for linha in linhas:

        ignorar = False

        for r in remover:
            if r.lower() in linha.lower():
                ignorar = True

        if not ignorar:
            linhas_filtradas.append(linha)

    return "\n".join(linhas_filtradas).strip()

# -------- GERAR MARKDOWN --------

for _, row in df.iterrows():

    numero = str(row["NUMERO"]).strip() if pd.notna(row["NUMERO"]) else ""
    id_caso = str(row["IDCASO"]).strip() if "IDCASO" in row and pd.notna(row["IDCASO"]) else ""
    assunto = str(row["ASSUNTO"]).strip() if pd.notna(row["ASSUNTO"]) else "Sem Assunto"
    status = str(row["STATUS"]).strip() if pd.notna(row["STATUS"]) else "Sem Status"
    tipo = str(row["TIPO"]).strip() if pd.notna(row["TIPO"]) else "Sem Tipo"

    comentarios = limpar_html(row["COMENTARIOS"])

    # Gerar link do caso de suporte se id_caso existir
    link_caso_section = ""
    if id_caso:
        id_caso_limpo = re.sub(r'\D', '', id_caso)
        link_caso_section = f"\n## Caso CRM\n[{id_caso}](https://useallcloud.com.br/crm/#casos/acompanhamento/{id_caso_limpo})\n"

    # Remover pontos do número do caso
    numero_limpo = numero.replace(".", "")

    markdown = f"""# Caso {numero_limpo}

## Assunto
{assunto}

## Status
{status}

## Tipo
{tipo}
{link_caso_section}
---

## Histórico Completo

{comentarios}

"""

    caminho = os.path.join(OUTPUT_DIR, f"{numero_limpo}.md")

    with open(caminho, "w", encoding="utf-8") as f:
        f.write(markdown)

print("Markdowns gerados com sucesso.")