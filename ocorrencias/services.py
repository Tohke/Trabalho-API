import re
import time
import unicodedata

import requests
from django.db import transaction

from ocorrencias.models import Ocorrencia

URL_OCORRENCIAS = "https://cdn.copel.com/aneel-informacoes/api/portal/mapa_poligonos_data"
URL_BAIRROS = "https://cdn.copel.com/aneel-informacoes/static/mapas/finais/bairros_index.json"
MUNICIPIO_ALVO = "BANDEIRANTES"

_bairros_cache: list[str] | None = None


def normalize_key(texto: str) -> str:
    """Normaliza nomes de municípios e bairros (maiúsculas, sem acentos ou hífens)."""
    if not texto:
        return "DESCONHECIDO"
    sem_acentos = "".join(
        c
        for c in unicodedata.normalize("NFD", str(texto))
        if unicodedata.category(c) != "Mn"
    )
    limpo = re.sub(r"['´`\-]", "", sem_acentos.upper()).strip()
    return re.sub(r"\s+", " ", limpo)


def formatar_nome_bairro(texto: str) -> str:
    """Formata o nome do bairro em Title Case preservando preposições em minúsculas."""
    preps = {"da", "de", "do", "das", "dos", "e"}
    palavras = texto.lower().split()
    return " ".join(
        p if (i > 0 and p in preps) else p.capitalize()
        for i, p in enumerate(palavras)
    )


def _carregar_bairros_bandeirantes() -> list[str]:
    """Busca e armazena em cache a lista oficial de bairros de Bandeirantes na Copel."""
    global _bairros_cache
    if _bairros_cache is not None:
        return _bairros_cache

    bairros = set()
    resp = requests.get(URL_BAIRROS, timeout=15)
    resp.raise_for_status()
    indice = resp.json()

    for chave in indice.keys():
        if " - " in chave:
            mun, bairro = chave.split(" - ", 1)
            if normalize_key(mun) == MUNICIPIO_ALVO:
                bairros.add(normalize_key(bairro))

    _bairros_cache = sorted(bairros)
    return _bairros_cache


def _montar_motivo(registros: list[dict]) -> str:
    """Gera a descrição do motivo e protocolo Copel a partir dos registros ativos."""
    if not registros:
        return "Fornecimento normal (Copel)"

    primeiro = registros[0]
    eh_prog = (
        primeiro.get("eh_programada") is True
        or str(primeiro.get("tipo_interrupcao", "")).upper() == "PROGRAMADA"
    )
    tipo = "Desligamento programado" if eh_prog else "Interrupção não programada"
    status = (primeiro.get("status_equipe") or "Em apuração").strip()

    codigos = sorted(
        {
            str(r.get("numero_sequencial") or r.get("id_ocorrencia"))
            for r in registros
            if (r.get("numero_sequencial") or r.get("id_ocorrencia"))
            not in (None, "", "N/A", "SEM_OC")
        }
    )
    protocolos = f" (OC-PR-{', OC-PR-'.join(codigos[:3])})" if codigos else ""

    return f"{tipo} - {status}{protocolos}"[:200]


def sincronizar_bandeirantes_copel() -> dict:
    """Busca dados em tempo real da Copel e popula/atualiza as ocorrências de Bandeirantes."""
    bairros_conhecidos = _carregar_bairros_bandeirantes()

    cb = int(time.time() // 30)
    resp = requests.get(URL_OCORRENCIAS, params={"_": cb}, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    ocorrencias_raw = (
        payload if isinstance(payload, list) else payload.get("ocorrencias", [])
    )

    ativas_por_bairro: dict[str, list[dict]] = {}
    for r in ocorrencias_raw:
        tipo_princ = str(r.get("tipo_principal", "")).upper()
        if "INTERRUPCAO" not in tipo_princ and "EMERGENCIA" not in tipo_princ:
            continue
        if normalize_key(r.get("municipio")) != MUNICIPIO_ALVO:
            continue

        b_key = normalize_key(r.get("bairro") or "CENTRO")
        ativas_por_bairro.setdefault(b_key, []).append(r)

    todos_bairros = set(bairros_conhecidos) | set(ativas_por_bairro.keys())

    criados = 0
    atualizados = 0
    bairros_sem_energia = 0

    with transaction.atomic():
        existentes = {
            normalize_key(obj.bairro): obj for obj in Ocorrencia.objects.all()
        }
        todos_bairros |= set(existentes.keys())

        for b_key in sorted(todos_bairros):
            registros = ativas_por_bairro.get(b_key, [])
            unidades = sum(int(r.get("qtd_consumidores") or 0) for r in registros)
            tem_queda = len(registros) > 0 and unidades > 0
            energia_ativa = not tem_queda
            if tem_queda:
                bairros_sem_energia += 1
            motivo = _montar_motivo(registros if tem_queda else [])

            if b_key in existentes:
                obj = existentes[b_key]
                mudou = (
                    obj.energia_ativa != energia_ativa
                    or obj.unidades_afetadas != unidades
                    or obj.motivo != motivo
                )
                if mudou:
                    obj.energia_ativa = energia_ativa
                    obj.unidades_afetadas = unidades
                    obj.motivo = motivo
                    obj.save(
                        update_fields=[
                            "energia_ativa",
                            "unidades_afetadas",
                            "motivo",
                        ]
                    )
                    atualizados += 1
            else:
                Ocorrencia.objects.create(
                    bairro=formatar_nome_bairro(b_key)[:150],
                    motivo=motivo,
                    unidades_afetadas=unidades,
                    energia_ativa=energia_ativa,
                )
                criados += 1

    return {
        "total_bairros": len(todos_bairros),
        "bairros_sem_energia": bairros_sem_energia,
        "criados": criados,
        "atualizados": atualizados,
    }
