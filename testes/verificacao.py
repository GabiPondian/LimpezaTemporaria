# -*- coding: utf-8 -*-
"""
Teste automatizado das regras de segurança (não usa as pastas reais do usuário).

Monta uma pasta temporária falsa em um ambiente isolado, executa a análise e a
limpeza e confirma que:

  • arquivos temporários comuns são removidos;
  • documentos, bancos de dados, configurações e mídias grandes são preservados;
  • arquivos recém-modificados e arquivos em uso são ignorados;
  • pastas com nome de conteúdo do usuário não são tocadas;
  • atalhos/junções não são seguidos nem apagados;
  • nada fora das pastas autorizadas é tocado e a raiz nunca é apagada.

Uso:  python testes/verificacao.py
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import shutil
import sys
import tempfile
import time

RAIZ_PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ_PROJETO)

falhas: list[str] = []


def verificar(condicao: bool, descricao: str) -> None:
    if condicao:
        print(f"  OK   {descricao}")
    else:
        print(f"  FALHA {descricao}")
        falhas.append(descricao)


def criar_arquivo(caminho: str, tamanho: int = 64, idade_dias: float = 0) -> str:
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "wb") as arquivo:
        arquivo.write(b"0" * tamanho)
    if idade_dias:
        antigo = time.time() - idade_dias * 86400
        os.utime(caminho, (antigo, antigo))
    return caminho


def criar_juncao(destino: str, alvo: str) -> bool:
    """Cria uma junção NTFS (não exige administrador)."""
    try:
        import subprocess

        resultado = subprocess.run(
            ["cmd", "/c", "mklink", "/J", destino, alvo],
            capture_output=True,
        )
        return resultado.returncode == 0 and os.path.exists(destino)
    except OSError:
        return False


def abrir_com_exclusividade(caminho: str):
    """Abre um arquivo sem compartilhamento para simular 'em uso'."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wt.HANDLE
    kernel32.CreateFileW.argtypes = [
        wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE
    ]
    handle = kernel32.CreateFileW(
        caminho, 0x80000000, 0, None, 3, 0x80, None
    )
    return kernel32, handle


def main() -> int:
    raiz = tempfile.mkdtemp(prefix="limpeza_temp_teste_")
    temp_user = os.path.join(raiz, "TempUsuario")
    temp_win = os.path.join(raiz, "TempWindows")
    os.makedirs(temp_user, exist_ok=True)
    os.makedirs(temp_win, exist_ok=True)

    # As variáveis de ambiente são apontadas para o sandbox ANTES de importar o
    # programa, para que nenhuma pasta real seja analisada.
    os.environ["TEMP"] = temp_user
    os.environ["TMP"] = temp_user
    os.environ["LOCALAPPDATA"] = os.path.join(raiz, "LocalAppData")

    from app import config, report, scanner  # noqa: E402

    # A pasta TEMP do Windows é fictícia neste teste.
    config.WINDOWS_TEMP = temp_win
    # Limite de mídia reduzido para o teste ser rápido (2 MB em vez de 100 MB).
    config.MEDIA_PROTECT_MIN_BYTES = 2 * 1024 * 1024

    print(f"Ambiente de teste: {raiz}\n")

    try:
        # ------------------------------------------------------- arquivos comuns
        lixo1 = criar_arquivo(os.path.join(temp_user, "a.tmp"), 100, idade_dias=2)
        lixo2 = criar_arquivo(os.path.join(temp_user, "pasta", "sub", "b.tmp"), 200, idade_dias=2)
        lixo_win = criar_arquivo(os.path.join(temp_win, "setup.tmp"), 300, idade_dias=2)

        # Conteúdo que NUNCA pode ser tocado.
        pdf = criar_arquivo(os.path.join(temp_user, "contrato.pdf"), 128, idade_dias=3)
        docx = criar_arquivo(os.path.join(temp_user, "curriculo.docx"), 128, idade_dias=3)
        banco = criar_arquivo(os.path.join(temp_user, "dados.db"), 4096, idade_dias=3)
        ini = criar_arquivo(os.path.join(temp_user, "app.ini"), 128, idade_dias=3)
        msi = criar_arquivo(os.path.join(temp_user, "instalador.msi"), 128, idade_dias=3)
        media = criar_arquivo(
            os.path.join(temp_user, "video_pessoal.mp4"), 3 * 1024 * 1024, idade_dias=3
        )
        recente = criar_arquivo(os.path.join(temp_user, "acabou_de_gravar.tmp"), 128)
        em_uso = criar_arquivo(os.path.join(temp_user, "em_uso.tmp"), 300, idade_dias=2)
        pasta_documentos = criar_arquivo(
            os.path.join(temp_user, "Documentos", "notas.tmp"), 100, idade_dias=3
        )
        pasta_protegida = criar_arquivo(
            os.path.join(temp_user, "sub", "meus_documentos", "x.tmp"), 100, idade_dias=3
        )

        kernel32, handle = abrir_com_exclusividade(em_uso)

        # Junção dentro da TEMP apontando para uma pasta externa com dados.
        externo = os.path.join(raiz, "Externo")
        arquivo_externo = criar_arquivo(os.path.join(externo, "importante.txt"), 128)
        juncao = os.path.join(temp_user, "LinkExterno")
        tem_juncao = criar_juncao(juncao, externo)

        # ------------------------------------------------------------- análise
        print("== Análise ==")
        analise = scanner.analisar_temp("temp_user", temp_user)

        def acao_de(lista, caminho):
            alvo = os.path.normcase(os.path.abspath(caminho))
            for item in lista:
                if os.path.normcase(os.path.abspath(item.caminho)) == alvo:
                    return item.acao
            return "ausente"

        verificar(acao_de(analise.itens, lixo1) == "excluir", "Arquivo .tmp marcado para exclusão")
        verificar(
            acao_de(analise.itens, os.path.join(temp_user, "pasta")) == "excluir",
            "Subpasta temporária marcada para exclusão",
        )
        verificar(acao_de(analise.itens, pdf) == "preservar", "PDF preservado")
        verificar(acao_de(analise.itens, docx) == "preservar", "Documento .docx preservado")
        verificar(acao_de(analise.itens, banco) == "preservar", "Banco de dados preservado")
        verificar(acao_de(analise.itens, ini) == "preservar", "Arquivo .ini preservado")
        verificar(acao_de(analise.itens, msi) == "preservar", "Instalador .msi preservado")
        verificar(acao_de(analise.itens, media) == "preservar", "Mídia grande preservada")
        verificar(acao_de(analise.itens, recente) == "preservar", "Arquivo recém-gravado preservado")
        verificar(
            acao_de(analise.itens, os.path.dirname(pasta_documentos)) == "preservar",
            "Pasta 'Documentos' preservada",
        )
        item_uso = next((i for i in analise.itens if i.caminho == em_uso), None)
        verificar(
            item_uso is not None and item_uso.acao == "preservar" and "uso" in item_uso.motivo,
            "Arquivo em uso preservado na análise, com motivo informado",
        )

        # A pasta temporária do Windows só é analisada se estiver autorizada.
        analise_win = scanner.analisar_temp("temp_win", temp_win)
        verificar(
            acao_de(analise_win.itens, lixo_win) == "excluir",
            "Temporários do Windows analisados quando autorizados",
        )

        # ------------------------------------------------------------- limpeza
        print("\n== Limpeza ==")
        resultado = scanner.executar_limpeza(analise.itens + analise_win.itens)
        print(
            f"  Excluídos: {resultado.arquivos_excluidos} · "
            f"Liberado: {resultado.bytes_liberados} bytes · "
            f"Ignorados: {len(resultado.ignorados)}"
        )

        verificar(not os.path.exists(lixo1), "Arquivo .tmp foi removido")
        verificar(not os.path.exists(os.path.dirname(lixo2)), "Subpasta temporária foi removida")
        verificar(not os.path.exists(lixo_win), "Temporário do Windows foi removido")

        verificar(os.path.exists(pdf), "PDF continua existindo")
        verificar(os.path.exists(docx), "Documento .docx continua existindo")
        verificar(os.path.exists(banco), "Banco de dados continua existindo")
        verificar(os.path.exists(ini), "Arquivo .ini continua existindo")
        verificar(os.path.exists(msi), "Instalador .msi continua existindo")
        verificar(os.path.exists(media), "Mídia grande continua existindo")
        verificar(os.path.exists(recente), "Arquivo recém-gravado continua existindo")
        verificar(os.path.exists(em_uso), "Arquivo em uso continua existindo")
        verificar(os.path.exists(pasta_documentos), "Pasta 'Documentos' continua existindo")
        verificar(os.path.exists(pasta_protegida), "Subpasta com nome protegido continua existindo")

        if tem_juncao:
            verificar(os.path.exists(arquivo_externo), "Arquivo atrás da junção não foi tocado")
            verificar(os.path.exists(juncao), "A própria junção não foi apagada")
        else:
            print("  (junções indisponíveis neste sistema — verificação ignorada)")

        verificar(os.path.isdir(temp_user), "A pasta temporária em si nunca é apagada")

        # Caminho fora das raízes autorizadas nunca é apagado.
        intruso = criar_arquivo(os.path.join(raiz, "ForaDaRaiz.tmp"), 64, idade_dias=2)
        falso = scanner.Item(categoria="temp_user", caminho=intruso, raiz=pasta_documentos, tamanho=64)
        scanner.executar_limpeza([falso])
        verificar(os.path.exists(intruso), "Item fora da pasta temporária autorizada foi recusado")

        # Uma "raiz" que não é temporária é recusada na análise.
        analise_falsa = scanner.analisar_temp("temp_user", externo)
        verificar(
            analise_falsa.itens == [] and bool(analise_falsa.avisos),
            "Pasta que não é temporária é recusada com aviso",
        )

        kernel32.CloseHandle(handle)

        # ------------------------------------------------------------ relatório
        texto = report.gerar_relatorio(resultado, analise)
        verificar(
            "RELATÓRIO FINAL" in texto and "ESPAÇO LIBERADO" in texto,
            "Relatório final é gerado",
        )
        verificar("PROTEÇÃO DE ARQUIVOS" in texto, "Relatório inclui a seção de proteção")

    finally:
        try:
            os.remove(os.path.join(raiz, "ForaDaRaiz.tmp"))
        except OSError:
            pass
        shutil.rmtree(raiz, ignore_errors=True)

    print("\n" + "=" * 60)
    if falhas:
        print(f"{len(falhas)} verificação(ões) falharam:")
        for falha in falhas:
            print(f"  - {falha}")
        return 1
    print("Todas as verificações passaram.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
