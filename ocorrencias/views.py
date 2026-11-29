import json

from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from .models import Ocorrencia


def ocorrencia_para_dict(ocorrencia):
    """Converte uma instância de Ocorrencia em dicionário serializável para JSON."""
    return {
        "id": ocorrencia.id,
        "bairro": ocorrencia.bairro,
        "motivo": ocorrencia.motivo,
        "unidades_afetadas": ocorrencia.unidades_afetadas,
        "energia_ativa": ocorrencia.energia_ativa,
    }


def _ler_json_dict(request):
    """Lê e valida o corpo JSON da requisição como um dicionário Python."""
    try:
        dados = json.loads(request.body)
    except json.JSONDecodeError:
        return None, JsonResponse({"erro": "JSON inválido."}, status=400)

    if not isinstance(dados, dict):
        return None, JsonResponse({"erro": "JSON inválido."}, status=400)

    return dados, None


def _converter_inteiro(valor):
    """Converte o valor de unidades_afetadas para inteiro ou retorna resposta 400."""
    if isinstance(valor, bool):
        return None, JsonResponse(
            {"erro": "O campo unidades_afetadas deve ser um número inteiro."},
            status=400,
        )
    try:
        return int(valor), None
    except (ValueError, TypeError):
        return None, JsonResponse(
            {"erro": "O campo unidades_afetadas deve ser um número inteiro."},
            status=400,
        )


@csrf_exempt
def ocorrencias(request):
    """Lista todas as ocorrências (GET) ou cadastra uma nova ocorrência (POST)."""
    if request.method == "GET":
        lista = []
        for ocorrencia in Ocorrencia.objects.all().order_by("bairro"):
            lista.append(ocorrencia_para_dict(ocorrencia))
        return JsonResponse({"ocorrencias": lista})

    if request.method == "POST":
        dados, erro = _ler_json_dict(request)
        if erro:
            return erro

        for campo in ["bairro", "motivo", "unidades_afetadas"]:
            valor = dados.get(campo)
            if not valor or (isinstance(valor, str) and not valor.strip()):
                return JsonResponse(
                    {"erro": f"O campo {campo} é obrigatório."}, status=400
                )

        unidades, erro = _converter_inteiro(dados["unidades_afetadas"])
        if erro:
            return erro

        ocorrencia = Ocorrencia.objects.create(
            bairro=str(dados["bairro"]).strip(),
            motivo=str(dados["motivo"]).strip(),
            unidades_afetadas=unidades,
            energia_ativa=bool(dados.get("energia_ativa", False)),
        )
        return JsonResponse(ocorrencia_para_dict(ocorrencia), status=201)

    return JsonResponse({"erro": "Método não permitido."}, status=405)


@csrf_exempt
def ocorrencia_detalhe(request, id):
    """Busca (GET), altera (PUT) ou exclui (DELETE) uma ocorrência pelo id."""
    try:
        ocorrencia = Ocorrencia.objects.get(id=id)
    except Ocorrencia.DoesNotExist:
        return JsonResponse({"erro": "Ocorrência não encontrada."}, status=404)

    if request.method == "GET":
        return JsonResponse(ocorrencia_para_dict(ocorrencia))

    if request.method == "PUT":
        dados, erro = _ler_json_dict(request)
        if erro:
            return erro

        for campo in ["bairro", "motivo"]:
            if campo in dados:
                valor = dados[campo]
                if not valor or (isinstance(valor, str) and not valor.strip()):
                    return JsonResponse(
                        {"erro": f"O campo {campo} não pode ficar vazio."},
                        status=400,
                    )
                setattr(ocorrencia, campo, str(valor).strip())

        if "unidades_afetadas" in dados:
            unidades, erro = _converter_inteiro(dados["unidades_afetadas"])
            if erro:
                return erro
            ocorrencia.unidades_afetadas = unidades

        if "energia_ativa" in dados:
            ocorrencia.energia_ativa = bool(dados["energia_ativa"])

        ocorrencia.save()
        return JsonResponse(ocorrencia_para_dict(ocorrencia))

    if request.method == "DELETE":
        ocorrencia.delete()
        return HttpResponse(status=204)

    return JsonResponse({"erro": "Método não permitido."}, status=405)


def pagina(request):
    """Renderiza a página web que consome a API via fetch."""
    return render(request, "ocorrencias/index.html")
