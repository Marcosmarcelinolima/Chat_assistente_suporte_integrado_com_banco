import requests
import json

try:
    print("Enviando requisição para a API local...")
    response = requests.post(
        "http://127.0.0.1:5000/api/search",
        json={"query": "Caixa travado na filial 11"}
    )
    print("Status Code:", response.status_code)
    if response.status_code == 200:
        data = response.json()
        with open("api_response.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        print("Resposta salva com sucesso em api_response.json!")
    else:
        print("Erro:", response.text)
except Exception as e:
    print("Erro no script de teste:", e)
