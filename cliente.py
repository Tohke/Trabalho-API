import requests

URL = "http://127.0.0.1:8000/api/ocorrencias/"

resposta = requests.get(URL)
print("Status:", resposta.status_code)

dados = resposta.json()
for ocorrencia in dados["ocorrencias"]:
    estado = "Normalizada" if ocorrencia["energia_ativa"] else "Sem energia"
    print(
        ocorrencia["id"],
        "-",
        ocorrencia["bairro"],
        "-",
        estado,
        f"({ocorrencia['unidades_afetadas']} unidades)",
    )

nova = {
    "bairro": "Jardim Bela Vista",
    "motivo": "Desligamento programado para poda de árvores (Protocolo Copel #2026-130)",
    "unidades_afetadas": 110,
}
resposta = requests.post(URL, json=nova)
print("Status:", resposta.status_code)
print(resposta.json())
