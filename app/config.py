# -*- coding: utf-8 -*-
"""
Constantes, caminhos autorizados e listas de proteção.

Regra central deste programa: EM CASO DE DÚVIDA, O ARQUIVO É PRESERVADO.

Este aplicativo limpa SOMENTE pastas de arquivos temporários do Windows. Ele não
toca em nada do CapCut, não esvazia a Lixeira e não mexe em pastas de programas.
"""

from __future__ import annotations

import os

# --------------------------------------------------------------------- programa
APP_TITLE = "Limpeza Segura de Temporários"
APP_VERSION = "1.0.0"
APP_SUBTITLE = (
    "Remove apenas arquivos temporários do Windows. Documentos, mídias, "
    "configurações e pastas de programas são preservados."
)

# ---------------------------------------------------------------------- caminhos
LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")
USER_TEMP = os.environ.get("TEMP") or os.environ.get("TMP") or ""
LOCALAPP_TEMP = os.path.join(LOCALAPPDATA, "Temp") if LOCALAPPDATA else ""
WINDIR = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
WINDOWS_TEMP = os.path.join(WINDIR, "Temp")

# Pastas que o programa examina (ordem oficial).
# Percentuais, variáveis de ambiente e nomes de sistema NÃO são alterados.
def pastas_temporarias() -> list[tuple[str, str]]:
    """Lista (categoria, caminho) das pastas temporárias autorizadas."""
    candidatos = [
        ("temp_user", USER_TEMP),
        ("temp_local", LOCALAPP_TEMP),
        ("temp_win", WINDOWS_TEMP),
    ]
    vistos: set[str] = set()
    resultado: list[tuple[str, str]] = []
    for categoria, caminho in candidatos:
        if not caminho:
            continue
        try:
            # O caminho real evita duplicar a mesma pasta escrita de formas
            # diferentes (%TEMP% costuma ser um caminho curto do tipo GABIPO~1).
            real = os.path.realpath(caminho)
        except OSError:
            real = os.path.abspath(caminho)
        chave = os.path.normcase(os.path.abspath(real))
        if chave in vistos:
            continue  # %TEMP% e %LOCALAPPDATA%\Temp costumam ser a mesma pasta
        vistos.add(chave)
        resultado.append((categoria, real))
    return resultado


# Categorias exibidas na interface (ordem oficial).
CATEGORIAS: dict[str, str] = {
    "temp_user": "Temporários do usuário",
    "temp_local": "Temporários locais",
    "temp_win": "Temporários do Windows",
}

# Pastas que NUNCA podem ser apagadas, mesmo que apareçam dentro de uma TEMP.
# A comparação é feita com o nome em minúsculas.
PROTECTED_DIR_NAMES: frozenset[str] = frozenset(
    {
        "documentos",
        "documents",
        "desktop",
        "area de trabalho",
        "área de trabalho",
        "downloads",
        "imagens",
        "pictures",
        "fotos",
        "videos",
        "musicas",
        "music",
        "projects",
        "projetos",
        "presets",
        "templates",
        "backup",
        "backups",
        "config",
        "configs",
        "settings",
        "dados",
        "data",
        "database",
        "databases",
        "db",
        "account",
        "accounts",
        "login",
        "session",
        "sessions",
        "recovery",
        "autosave",
        "trash",
        "lixeira",
    }
)

# Extensões que representam documentos, bancos de dados, configurações ou
# credenciais. Arquivos com estas extensões jamais são apagados por este programa,
# mesmo dentro de uma pasta temporária.
PROTECTED_FILE_EXT: frozenset[str] = frozenset(
    {
        # bancos de dados
        ".db", ".db3", ".dbv", ".sqlite", ".sqlite3", ".sqlite-journal",
        ".db-shm", ".db-wal", ".db-journal", ".ldb", ".mdb", ".accdb",
        # configurações e credenciais
        ".ini", ".cfg", ".conf", ".toml", ".yaml", ".yml", ".reg",
        ".pem", ".key", ".pfx", ".cer", ".crt", ".p12",
        # documentos
        ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
        ".odt", ".ods", ".odp", ".rtf", ".txt", ".csv", ".md",
        # projetos e afins
        ".proj", ".draft", ".psd", ".ai", ".aep", ".prproj", ".veg",
        # instaladores/backups compactados (podem ser cópias de segurança)
        ".msi", ".msp", ".bak", ".old",
    }
)

# Extensões de mídia. Dentro de pastas temporárias, arquivos de mídia acima do
# limite abaixo são preservados (podem ser material pessoal em edição/aberto).
MEDIA_EXT: frozenset[str] = frozenset(
    {
        ".mp4", ".mov", ".mkv", ".avi", ".webm", ".flv", ".wmv", ".m4v", ".mpg",
        ".mpeg", ".ts", ".mts", ".mxf", ".3gp", ".mp3", ".wav", ".aac", ".m4a",
        ".flac", ".ogg", ".wma", ".aiff", ".aif", ".opus",
        ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff",
        ".heic", ".svg", ".ttf", ".otf", ".ttc", ".woff", ".woff2",
    }
)

# Arquivos de mídia maiores que este tamanho são preservados.
MEDIA_PROTECT_MIN_BYTES = 100 * 1024 * 1024  # 100 MB

# Pedaços de nome que indicam conteúdo do usuário (documentos, contas, backups).
SUSPICIOUS_NAME_TOKENS: tuple[str, ...] = (
    "draft", "project", "projet", "preset", "template", "backup", "autosave",
    "recovery", "config", "setting", "account", "login", "token", "session",
    "sessao", "credencial", "password", "senha", "user_data", "userdata",
    "documento", "document", "curriculo", "contrato", "relatorio",
)

# --------------------------------------------------------------- proteções gerais
# Profundidade máxima de varredura dentro de uma pasta autorizada.
MAX_DEPTH = 12

# Arquivos alterados nos últimos N minutos não são apagados (podem estar sendo
# gravados por outro programa neste momento).
RECENT_GRACE_MINUTES = 10
