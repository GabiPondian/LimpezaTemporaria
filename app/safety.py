# -*- coding: utf-8 -*-
"""
Camada de segurança: validação obrigatória antes de qualquer exclusão.

Toda exclusão do programa passa por `validar_exclusao()`. Se qualquer verificação
falhar, o item é preservado e o motivo é registrado no relatório.
"""

from __future__ import annotations

import os

from . import config
from .utils import cadeia_sem_reparse, caminho_dentro, eh_reparse_point, normalizar

# Caminhos que jamais podem ser alvo de exclusão (nem eles, nem seus conteúdos
# como "pasta a apagar"). Comparados já normalizados.
_RAIZES_PROTEGIDAS: tuple[str, ...] = tuple(
    os.path.abspath(p)
    for p in (
        os.environ.get("SystemDrive", "C:") + os.sep,
        os.environ.get("WINDIR", r"C:\Windows"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "SysWOW64"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "WinSxS"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
        os.environ.get("USERPROFILE", ""),
        os.environ.get("APPDATA", ""),
        os.environ.get("LOCALAPPDATA", ""),
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("ProgramData", r"C:\ProgramData"),
        config.USER_TEMP,
        config.LOCALAPP_TEMP,
        config.WINDOWS_TEMP,
    )
    if p
)

# Pastas que não podem ser apagadas, mesmo dentro de uma TEMP.
_NOMES_PROIBIDOS = config.PROTECTED_DIR_NAMES


def _raiz_bloqueada(caminho: str) -> bool:
    """Verdadeiro se o caminho for uma raiz crítica do sistema ou de dados."""
    alvo = normalizar(caminho)
    for raiz in _RAIZES_PROTEGIDAS:
        if alvo == normalizar(raiz):
            return True
    return False


def raiz_autorizada(raiz: str) -> tuple[bool, str]:
    """
    Confirma que a pasta autorizada é realmente uma pasta temporária conhecida.

    Impede que um caminho inesperado (por exemplo, uma variável de ambiente
    alterada) seja tratado como área de limpeza.
    """
    if not raiz:
        return False, "pasta temporária não encontrada"
    try:
        if not os.path.isdir(raiz):
            return False, "pasta temporária não existe"
    except OSError:
        return False, "pasta temporária inacessível"

    if eh_reparse_point(raiz):
        return False, "a pasta temporária é um atalho"

    autorizadas = {
        normalizar(caminho)
        for _, caminho in config.pastas_temporarias()
        if caminho
    }
    if normalizar(raiz) not in autorizadas:
        return False, "pasta não está na lista de temporários autorizados"
    return True, ""


def validar_exclusao(caminho: str, raiz: str) -> tuple[bool, str]:
    """
    Verificações obrigatórias antes de excluir um arquivo/pasta.

    `raiz` é a pasta temporária autorizada que contém o alvo.

    Retorna (permitido, motivo_da_recusa).
    """
    if not caminho or not raiz:
        return False, "caminho inválido"

    alvo = os.path.abspath(caminho)
    base = os.path.abspath(raiz)

    # 1. O alvo precisa existir de fato.
    try:
        os.lstat(alvo)
    except OSError:
        return False, "item não existe mais"

    # 2. Não pode ser a raiz autorizada em si (jamais apagar a pasta TEMP toda).
    if normalizar(alvo) == normalizar(base):
        return False, "é a própria pasta temporária"

    # 3. Precisa estar dentro da raiz autorizada.
    if not caminho_dentro(alvo, base):
        return False, "fora da pasta temporária autorizada"

    # 4. Nenhum link simbólico/junção no caminho (impede redirecionamento).
    if eh_reparse_point(alvo):
        return False, "link simbólico ou atalho"

    # 5. Caminho real (após resolver links) deve continuar dentro da raiz.
    if not caminho_dentro(real_de(alvo), base):
        return False, "atalho aponta para fora da pasta temporária"

    if not cadeia_sem_reparse(alvo, base):
        return False, "caminho contém atalho/junção"

    # 6. Locais críticos do Windows nunca são apagados.
    if _raiz_bloqueada(alvo):
        return False, "local protegido do Windows"

    # 7. Nome de pasta protegida (documentos, projetos, configs, ...).
    if os.path.isdir(alvo) and os.path.basename(alvo).strip().lower() in _NOMES_PROIBIDOS:
        return False, "pasta com conteúdo do usuário"

    return True, ""


def real_de(caminho: str) -> str:
    """Caminho real (links resolvidos) com proteção contra erros do sistema."""
    try:
        return os.path.realpath(caminho)
    except OSError:
        return os.path.abspath(caminho)
