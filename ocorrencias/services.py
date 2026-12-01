import re
import time
import unicodedata

import requests
from django.db import transaction

from ocorrencias.models import Ocorrencia

URL_OCORRENCIAS = "https://cdn.copel.com/aneel-informacoes/api/portal/mapa_poligonos_data"
URL_BAIRROS = "https://cdn.copel.com/aneel-informacoes/static/mapas/finais/bairros_index.json"
MUNICIPIO_ALVO = "BANDEIRANTES"

BAIRROS_OFICIAIS_BANDEIRANTES = [
    "ALPHAVILLE",
    "ANA ROSA",
    "BELA VISTA",
    "BELEVILLE",
    "CARVALHO HENRIQUES",
    "CELSO FONTES",
    "CENTRO",
    "CIDADE NOVA",
    "DAS DALIAS",
    "DEIJO MINEIRO",
    "DOS PASSAROS",
    "DST NS DA CANDELARIA",
    "EURIPEDES RODRIGUES",
    "HABITAR BRASIL",
    "HUMBERTO TEIXEIRA",
    "INVERNADA",
    "JD CASTANHO",
    "JOAO TEODORO",
    "JULIETA LORDANI",
    "LORDANI",
    "MACEDO",
    "MARIA",
    "MARIO SERGIO",
    "MATIDA",
    "MONTE SANTO",
    "MORETTI",
    "NS APARECIDA",
    "OURO VERDE",
    "PARAISO",
    "PEROBINHA",
    "POMPEIA",
    "PRIMAVERA",
    "PRQ INDUSTRIAL",
    "RURAL",
    "SAN RAFAEL",
    "SANTA MARIA",
    "SAO FRANCISCO",
    "SAO GERALDO",
    "SAO PEDRO",
    "TONICO MATHEUS",
    "TORRES",
    "UNIAO",
    "VITORIA",
    "YARA",
    "ZAMBON",
    "ZEQUINHA RESENDE",
]

BAIRROS_INICIAIS = [
    "CENTRO",
    "JD CASTANHO",
    "PRQ INDUSTRIAL",
    "LORDANI",
    "MARIA",
    "YARA",
]

_bairros_cache: list[str] | None = None

NOMES_EXIBICAO_BAIRROS = {
    "DAS DALIAS": "Jardim das Dálias",
    "DOS PASSAROS": "Jardim dos Pássaros",
    "DST NS DA CANDELARIA": "Distrito N. Sra. da Candelária",
    "EURIPEDES RODRIGUES": "Eurípedes Rodrigues",
    "JD CASTANHO": "Jardim Castanho",
    "JOAO TEODORO": "João Teodoro",
    "LORDANI": "Vila Lordani",
    "MARIA": "Vila Maria",
    "MARIO SERGIO": "Mário Sérgio",
    "NS APARECIDA": "Nossa Senhora Aparecida",
    "PARAISO": "Paraíso",
    "POMPEIA": "Pompéia",
    "PRQ INDUSTRIAL": "Parque Industrial",
    "SAO FRANCISCO": "São Francisco",
    "SAO GERALDO": "São Geraldo",
    "SAO PEDRO": "São Pedro",
    "UNIAO": "União",
    "VITORIA": "Vitória",
    "YARA": "Vila Yara",
}


def normalize_key(texto: str) -> str:
    if not texto:
        return "DESCONHECIDO"
    sem_acentos = "".join(
        c
        for c in unicodedata.normalize("NFD", str(texto))
        if unicodedata.category(c) != "Mn"
    )
    limpo = re.sub(r"['´`\-.]", "", sem_acentos.upper()).strip()
    return re.sub(r"\s+", " ", limpo)


_REVERSO_EXIBICAO = {
    normalize_key(nome_exibicao): chave_oficial
    for chave_oficial, nome_exibicao in NOMES_EXIBICAO_BAIRROS.items()
}


def chave_canonica_bairro(texto: str) -> str:
    chave = normalize_key(texto)
    return _REVERSO_EXIBICAO.get(chave, chave)


def formatar_nome_bairro(chave_oficial: str) -> str:
    if chave_oficial in NOMES_EXIBICAO_BAIRROS:
        return NOMES_EXIBICAO_BAIRROS[chave_oficial]
    preps = {"da", "de", "do", "das", "dos", "e"}
    palavras = chave_oficial.lower().split()
    return " ".join(
        p if (i > 0 and p in preps) else p.capitalize()
        for i, p in enumerate(palavras)
    )


def _carregar_bairros_bandeirantes() -> list[str]:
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
                bairros.add(chave_canonica_bairro(bairro))

    _bairros_cache = sorted(bairros)
    return _bairros_cache


def obter_bairros_oficiais_bandeirantes() -> list[str]:
    if _bairros_cache is not None:
        chaves = _bairros_cache
    else:
        chaves = BAIRROS_OFICIAIS_BANDEIRANTES
    return sorted({formatar_nome_bairro(c) for c in chaves})


def _montar_motivo(registros: list[dict]) -> str:
    if not registros:
        return "Fornecimento normal"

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


def sincronizar_bandeirantes_copel(incluir_iniciais: bool = False) -> dict:
    try:
        _carregar_bairros_bandeirantes()
    except requests.RequestException:
        pass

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

        b_key = chave_canonica_bairro(r.get("bairro") or "CENTRO")
        ativas_por_bairro.setdefault(b_key, []).append(r)

    criados = 0
    atualizados = 0
    bairros_sem_energia = 0

    with transaction.atomic():
        existentes: dict[str, list[Ocorrencia]] = {}
        for obj in Ocorrencia.objects.all():
            existentes.setdefault(chave_canonica_bairro(obj.bairro), []).append(obj)

        todos_bairros = set(existentes.keys()) | set(ativas_por_bairro.keys())
        if incluir_iniciais or not existentes:
            todos_bairros |= set(BAIRROS_INICIAIS)

        for b_key in sorted(todos_bairros):
            registros = ativas_por_bairro.get(b_key, [])
            unidades = sum(int(r.get("qtd_consumidores") or 0) for r in registros)
            tem_queda = len(registros) > 0 and unidades > 0
            energia_ativa = not tem_queda
            if tem_queda:
                bairros_sem_energia += 1
            motivo = _montar_motivo(registros if tem_queda else [])
            nome_bairro = formatar_nome_bairro(b_key)[:150]

            if b_key in existentes:
                for obj in existentes[b_key]:
                    mudou = (
                        obj.bairro != nome_bairro
                        or obj.energia_ativa != energia_ativa
                        or obj.unidades_afetadas != unidades
                        or obj.motivo != motivo
                    )
                    if mudou:
                        obj.bairro = nome_bairro
                        obj.energia_ativa = energia_ativa
                        obj.unidades_afetadas = unidades
                        obj.motivo = motivo
                        obj.save(
                            update_fields=[
                                "bairro",
                                "energia_ativa",
                                "unidades_afetadas",
                                "motivo",
                            ]
                        )
                        atualizados += 1
            else:
                Ocorrencia.objects.create(
                    bairro=nome_bairro,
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
