"""Diagramas de arquitetura: validação do arquivo, armazenamento ligado ao projeto e preparo para a leitura pela IA.

O arquivo fica na coleção `diagramas` (até 10 MB cabe num documento do MongoDB). Enquanto não é ligado a um
projeto, tem `expira_em`: um índice TTL apaga sozinho o que foi enviado e abandonado.
"""
import base64
import io
import logging
from typing import Any, Dict, List, Optional, Tuple

from defusedxml import ElementTree as ET

logger = logging.getLogger("diagramas")

TAMANHO_MAXIMO = 10 * 1024 * 1024
TIPOS = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
}
HORAS_ATE_EXPIRAR_SEM_PROJETO = 24

# Limites da leitura pela IA: imagem grande é reduzida; SVG grande vai só com os rótulos.
IMAGEM_BYTES_MAXIMO = 3_500_000
IMAGEM_LADO_MAXIMO = 2576
SVG_FONTE_MAXIMA = 300_000


class ArquivoInvalido(ValueError):
    pass


def _svg_raiz(dados: bytes):
    """Lê o SVG com o defusedxml: entidades externas e 'billion laughs' são recusadas."""
    try:
        raiz = ET.fromstring(dados)
    except Exception as e:
        raise ArquivoInvalido("SVG inválido") from e
    if not str(raiz.tag).lower().endswith("svg"):
        raise ArquivoInvalido("o arquivo não é um SVG")
    return raiz


def validar(extensao: str, dados: bytes) -> str:
    """Confere que o conteúdo é mesmo do tipo que a extensão diz. Devolve o content-type."""
    if extensao not in TIPOS:
        raise ArquivoInvalido("Formato de arquivo não permitido")
    if not dados:
        raise ArquivoInvalido("Arquivo vazio")
    ok = {
        ".png": dados.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": dados.startswith(b"\xff\xd8\xff"),
        ".jpeg": dados.startswith(b"\xff\xd8\xff"),
        ".webp": dados[:4] == b"RIFF" and dados[8:12] == b"WEBP",
        ".pdf": dados.startswith(b"%PDF-"),
        ".svg": True,
    }[extensao]
    if not ok:
        raise ArquivoInvalido("O conteúdo do arquivo não corresponde à extensão")
    if extensao == ".svg":
        _svg_raiz(dados)
    return TIPOS[extensao]


def _imagem_para_ia(dados: bytes, content_type: str) -> Tuple[bytes, str]:
    """Imagens muito grandes passam do limite da API: reduz o lado maior e regrava em PNG."""
    from PIL import Image

    with Image.open(io.BytesIO(dados)) as img:
        if len(dados) <= IMAGEM_BYTES_MAXIMO and max(img.size) <= IMAGEM_LADO_MAXIMO:
            return dados, content_type
        img = img.convert("RGB") if img.mode not in ("RGB", "L") else img
        img.thumbnail((IMAGEM_LADO_MAXIMO, IMAGEM_LADO_MAXIMO))
        saida = io.BytesIO()
        img.save(saida, format="PNG", optimize=True)
        if saida.tell() > IMAGEM_BYTES_MAXIMO:
            saida = io.BytesIO()
            img.save(saida, format="JPEG", quality=85)
            return saida.getvalue(), "image/jpeg"
        return saida.getvalue(), "image/png"


def rotulos_svg(dados: bytes) -> List[str]:
    rotulos = []
    for el in _svg_raiz(dados).iter():
        texto = " ".join("".join(el.itertext()).split()) if str(el.tag).lower().endswith(("text", "title", "desc")) else ""
        if texto and texto not in rotulos:
            rotulos.append(texto)
    return rotulos


def blocos_para_ia(diagrama: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Conteúdo do diagrama no formato de entrada do modelo e os avisos sobre o que foi reduzido."""
    dados: bytes = bytes(diagrama["dados"])
    tipo = diagrama["content_type"]
    avisos: List[str] = []
    if tipo == "application/pdf":
        return [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                 "data": base64.standard_b64encode(dados).decode()}}], avisos
    if tipo == "image/svg+xml":
        rotulos = rotulos_svg(dados)
        texto = "Rótulos encontrados no SVG:\n" + "\n".join(f"- {r}" for r in rotulos)
        if len(dados) <= SVG_FONTE_MAXIMA:
            texto += "\n\nCódigo-fonte do SVG:\n" + dados.decode("utf-8", errors="replace")
        else:
            avisos.append("O SVG é grande demais para ser lido inteiro; a IA leu só os rótulos do desenho.")
        return [{"type": "text", "text": texto}], avisos
    try:
        conteudo, tipo_final = _imagem_para_ia(dados, tipo)
    except Exception as e:
        raise ArquivoInvalido("Não foi possível abrir a imagem do diagrama") from e
    if conteudo is not dados:
        avisos.append("A imagem do diagrama foi reduzida para a leitura pela IA; detalhes muito pequenos podem ter se perdido.")
    return [{"type": "image", "source": {"type": "base64", "media_type": tipo_final,
                                          "data": base64.standard_b64encode(conteudo).decode()}}], avisos


def publico(diagrama: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """O que a API devolve sobre um diagrama (nunca os bytes)."""
    if not diagrama:
        return None
    return {"id": diagrama["id"], "filename": diagrama["filename"], "size": diagrama["size"],
            "content_type": diagrama["content_type"]}
