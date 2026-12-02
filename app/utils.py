# -*- coding: utf-8 -*-
"""
Utilitários de baixo nível: tamanhos, caminhos longos, detecção de links
simbólicos/junções e verificação de arquivos em uso.

Nada aqui apaga arquivos: estas funções apenas informam e validam.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import datetime
import os
import stat
import sys
import time

# Constantes da API do Windows usadas abaixo.
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
FILE_ATTRIBUTE_NORMAL = 0x80
GENERIC_READ = 0x80000000
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
ERROR_SHARING_VIOLATION = 32
ERROR_LOCK_VIOLATION = 33
ERROR_ACCESS_DENIED = 5

_EM_WINDOWS = sys.platform.startswith("win")

if _EM_WINDOWS:
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _CreateFileW = _kernel32.CreateFileW
    _CreateFileW.argtypes = [
        wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE
    ]
    _CreateFileW.restype = wt.HANDLE
    _CloseHandle = _kernel32.CloseHandle
    _CloseHandle.argtypes = [wt.HANDLE]
    _CloseHandle.restype = wt.BOOL


# ------------------------------------------------------------------- diagnóstico
def registrar_erro(titulo: str, detalhes: str) -> str:
    """
    Grava uma falha em %LOCALAPPDATA%\\LimpezaSeguraTemporarios\\erros.log.

    Serve para diagnosticar problemas (inclusive em versões sem console, onde
    a mensagem de erro poderia desaparecer). Retorna o caminho do arquivo ou
    string vazia quando não foi possível gravar.
    """
    try:
        base = os.path.join(
            os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
            "LimpezaSeguraTemporarios",
        )
        os.makedirs(base, exist_ok=True)
        caminho = os.path.join(base, "erros.log")
        agora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        with open(caminho, "a", encoding="utf-8") as arquivo:
            arquivo.write(f"\n===== {agora} · {titulo} =====\n{detalhes}\n")
        return caminho
    except OSError:
        return ""


# --------------------------------------------------------------------- formatação
def formatar_bytes(valor: int | float) -> str:
    """Converte bytes em texto legível (B, KB, MB, GB, TB)."""
    tamanho = float(max(0, valor))
    for unidade in ("B", "KB", "MB", "GB", "TB"):
        if tamanho < 1024 or unidade == "TB":
            if unidade == "B":
                return f"{int(tamanho)} B"
            return f"{tamanho:.2f} {unidade}".replace(".", ",")
        tamanho /= 1024.0
    return f"{tamanho:.2f} TB"


def formatar_numero(valor: int) -> str:
    """Formata inteiros com separador de milhar no padrão brasileiro."""
    return f"{valor:,}".replace(",", ".")


# ----------------------------------------------------------------------- caminhos
def caminho_estendido(caminho: str) -> str:
    """
    Prefixa o caminho com \\\\?\\ para suportar caminhos acima de 260 caracteres.

    Só é aplicado a caminhos absolutos locais (com letra de unidade).
    """
    if not _EM_WINDOWS:
        return caminho
    if caminho.startswith("\\\\?\\"):
        return caminho
    absoluto = os.path.abspath(caminho)
    if len(absoluto) >= 4 and absoluto[1] == ":" and absoluto[0].isalpha():
        return "\\\\?\\" + absoluto
    return caminho


def normalizar(caminho: str) -> str:
    """Normaliza para comparação: caminho real (sem links) em minúsculas."""
    try:
        real = os.path.realpath(caminho)
    except OSError:
        real = os.path.abspath(caminho)
    return os.path.normcase(os.path.normpath(real))


def caminho_dentro(caminho: str, raiz: str) -> bool:
    """
    Informa se `caminho` está dentro de `raiz` (usando caminhos reais).

    Considera apenas comparação por diretório: "C:\\A\\B2" não está em "C:\\A\\B".
    """
    if not caminho or not raiz:
        return False
    try:
        alvo = normalizar(caminho)
        base = normalizar(raiz)
    except OSError:
        return False
    if alvo == base:
        return True
    return alvo.startswith(base + os.sep)


def eh_reparse_point(caminho: str) -> bool:
    """
    Detecta links simbólicos, junções (junction points) e outros pontos de
    reanálise do NTFS que poderiam redirecionar a limpeza para fora das pastas
    autorizadas.
    """
    try:
        info = os.lstat(caminho)
    except OSError:
        return False
    atributos = getattr(info, "st_file_attributes", 0)
    if atributos & FILE_ATTRIBUTE_REPARSE_POINT:
        return True
    return stat.S_ISLNK(info.st_mode)


def cadeia_sem_reparse(caminho: str, raiz: str) -> bool:
    """
    Verifica se nenhum elemento do caminho, entre `raiz` (inclusive) e o alvo,
    é um link simbólico/junção. Impede que a limpeza "escape" via atalhos.
    """
    try:
        relativo = os.path.relpath(os.path.abspath(caminho), os.path.abspath(raiz))
    except ValueError:
        return False
    if relativo.startswith(".."):
        return False
    atual = os.path.abspath(raiz)
    if eh_reparse_point(atual):
        return False
    partes = [] if relativo in (".", "") else relativo.split(os.sep)
    for parte in partes:
        atual = os.path.join(atual, parte)
        if eh_reparse_point(atual):
            return False
    return True


# ------------------------------------------------------------ verificação de uso
def verificar_uso(caminho: str) -> tuple[bool, str]:
    """
    Tenta abrir o arquivo com acesso exclusivo (sem compartilhamento).

    Retorna (em_uso, motivo). Quando outro programa mantém o arquivo aberto, a
    abertura falha com violação de compartilhamento e nada é apagado depois.
    """
    if not _EM_WINDOWS:
        return False, ""
    try:
        handle = _CreateFileW(
            caminho_estendido(caminho),
            GENERIC_READ,
            0,  # dwShareMode = 0 -> acesso exclusivo
            None,
            OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL,
            None,
        )
    except OSError:
        return False, ""

    if handle == INVALID_HANDLE_VALUE:
        erro = ctypes.get_last_error()
        if erro == ERROR_SHARING_VIOLATION:
            return True, "em uso por outro programa"
        if erro == ERROR_LOCK_VIOLATION:
            return True, "bloqueado por outro programa"
        if erro == ERROR_ACCESS_DENIED:
            return True, "sem permissão de acesso"
        # Outros erros não indicam uso: a tentativa de exclusão decide.
        return False, ""

    _CloseHandle(handle)
    return False, ""


def modificado_ha_pouco(caminho: str, minutos: int) -> bool:
    """Informa se o caminho foi modificado nos últimos `minutos`."""
    if minutos <= 0:
        return False
    try:
        return (time.time() - os.path.getmtime(caminho)) < (minutos * 60)
    except OSError:
        return False


def idade_em_dias(caminho: str) -> float:
    """Idade aproximada do caminho, em dias (usa a data de modificação)."""
    try:
        return max(0.0, (time.time() - os.path.getmtime(caminho)) / 86400.0)
    except OSError:
        return 0.0
