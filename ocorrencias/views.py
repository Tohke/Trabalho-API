import json
import time

from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from .models import Ocorrencia
from .services import (
    obter_bairros_oficiais_bandeirantes,
    sincronizar_bandeirantes_copel,
)

_ultima_sincronizacao: float | None = None
INTERVALO_SYNC_SEGUNDOS = 900


def _garantir_dados_atualizados(forcar: bool = False):
    global _ultima_sincronizacao
    agora = time.monotonic()
    precisa_sincronizar = (
        forcar
        or _ultima_sincronizacao is None
        or (agora - _ultima_sincronizacao >= INTERVALO_SYNC_SEGUNDOS)
    )
    if precisa_sincronizar:
        _ultima_sincronizacao = agora
        try:
            sincronizar_bandeirantes_copel()
        except Exception:
            pass


def _registrar_alteracao_manual():
    global _ultima_sincronizacao
    _ultima_sincronizacao = time.monotonic()


def ocorrencia_para_dict(ocorrencia):
    return {
        "id": ocorrencia.id,
        "bairro": ocorrencia.bairro,
        "motivo": ocorrencia.motivo,
        "unidades_afetadas": ocorrencia.unidades_afetadas,
        "energia_ativa": ocorrencia.energia_ativa,
    }


def _ler_json_dict(request):
    try:
        dados = json.loads(request.body)
    except json.JSONDecodeError:
        return None, JsonResponse({"erro": "JSON inválido."}, status=400)

    if not isinstance(dados, dict):
        return None, JsonResponse({"erro": "JSON inválido."}, status=400)

    return dados, None


def _converter_inteiro(valor):
    if isinstance(valor, bool):
        return None, JsonResponse(
            {"erro": "O campo unidades_afetadas deve ser um número inteiro."},
            status=400,
        )
    try:
        numero = int(valor)
    except (ValueError, TypeError):
        return None, JsonResponse(
            {"erro": "O campo unidades_afetadas deve ser um número inteiro."},
            status=400,
        )

    if numero < 0:
        return None, JsonResponse(
            {"erro": "O campo unidades_afetadas não pode ser negativo."},
            status=400,
        )
    return numero, None


@csrf_exempt
def ocorrencias(request):
    if request.method == "GET":
        forcar_sync = request.GET.get("sincronizar") == "1"
        _garantir_dados_atualizados(forcar=forcar_sync)

        lista = []
        for ocorrencia in Ocorrencia.objects.all().order_by("energia_ativa", "bairro"):
            lista.append(ocorrencia_para_dict(ocorrencia))
        return JsonResponse({"ocorrencias": lista})

    if request.method == "POST":
        dados, erro = _ler_json_dict(request)
        if erro:
            return erro

        for campo in ["bairro", "motivo", "unidades_afetadas"]:
            valor = dados.get(campo)
            if (
                valor is None
                or valor == ""
                or (isinstance(valor, str) and not valor.strip())
            ):
                return JsonResponse(
                    {"erro": f"O campo {campo} é obrigatório."}, status=400
                )

        unidades, erro = _converter_inteiro(dados["unidades_afetadas"])
        if erro:
            return erro

        if "energia_ativa" in dados:
            energia_ativa = bool(dados["energia_ativa"])
        else:
            energia_ativa = unidades == 0

        ocorrencia = Ocorrencia.objects.create(
            bairro=str(dados["bairro"]).strip(),
            motivo=str(dados["motivo"]).strip(),
            unidades_afetadas=unidades,
            energia_ativa=energia_ativa,
        )
        _registrar_alteracao_manual()
        return JsonResponse(ocorrencia_para_dict(ocorrencia), status=201)

    return JsonResponse({"erro": "Método não permitido."}, status=405)


@csrf_exempt
def ocorrencia_detalhe(request, id):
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
                if (
                    valor is None
                    or valor == ""
                    or (isinstance(valor, str) and not valor.strip())
                ):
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
            novo_estado = bool(dados["energia_ativa"])
            ocorrencia.energia_ativa = novo_estado

            if not novo_estado:
                if "motivo" not in dados and ocorrencia.motivo.lower().startswith(
                    "fornecimento normal"
                ):
                    ocorrencia.motivo = "Queda de energia registrada"
                if "unidades_afetadas" not in dados and ocorrencia.unidades_afetadas <= 0:
                    ocorrencia.unidades_afetadas = 1
            else:
                if "motivo" not in dados:
                    ocorrencia.motivo = "Fornecimento normal"
                if "unidades_afetadas" not in dados:
                    ocorrencia.unidades_afetadas = 0

        ocorrencia.save()
        _registrar_alteracao_manual()
        return JsonResponse(ocorrencia_para_dict(ocorrencia))

    if request.method == "DELETE":
        ocorrencia.delete()
        _registrar_alteracao_manual()
        return HttpResponse(status=204)

    return JsonResponse({"erro": "Método não permitido."}, status=405)


def pagina(request):
    return render(
        request,
        "ocorrencias/index.html",
        {"bairros": obter_bairros_oficiais_bandeirantes()},
    )
