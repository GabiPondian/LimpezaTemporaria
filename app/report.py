# -*- coding: utf-8 -*-
"""Montagem do relatório final em texto (exibido na interface e copiável)."""

from __future__ import annotations

import datetime

from . import config
from .scanner import Analise, ResultadoLimpeza
from .utils import formatar_bytes, formatar_numero


def _linha_separadora(caractere: str = "─", tamanho: int = 52) -> str:
    return caractere * tamanho


def motivo_resumido(motivo: str) -> str:
    """Normaliza o motivo para agrupar itens iguais no relatório."""
    return (motivo or "não informado").strip().capitalize()


def gerar_relatorio(
    resultado: ResultadoLimpeza,
    analise: Analise | None = None,
    limite_exemplos: int = 8,
) -> str:
    """Produz o relatório final completo, em português."""
    agora = datetime.datetime.now().strftime("%d/%m/%Y às %H:%M")
    linhas: list[str] = []

    linhas.append("RELATÓRIO FINAL DA LIMPEZA")
    linhas.append(f"{config.APP_TITLE} · v{config.APP_VERSION}")
    linhas.append(f"Execução: {agora}")
    linhas.append(_linha_separadora())

    linhas.append("RESUMO")
    linhas.append(f"  Arquivos excluídos .....: {formatar_numero(resultado.arquivos_excluidos)}")
    linhas.append(f"  Pastas removidas .......: {formatar_numero(resultado.pastas_removidas)}")
    linhas.append(f"  Espaço total liberado ..: {formatar_bytes(resultado.bytes_liberados)}")
    linhas.append(f"  Arquivos ignorados .....: {formatar_numero(len(resultado.ignorados))}")
    if analise is not None:
        linhas.append(
            f"  Preservados por segurança: {formatar_numero(len(analise.preservados()))}"
        )
    linhas.append("")

    linhas.append("ESPAÇO LIBERADO POR LOCAL")
    for chave in ("temp_user", "temp_local", "temp_win"):
        quantidade = resultado.arquivos_por_categoria.get(chave, 0)
        tamanho = resultado.bytes_por_categoria.get(chave, 0)
        linhas.append(
            f"  {config.CATEGORIAS[chave]:.<32} {formatar_bytes(tamanho):>10}"
            f"  ({formatar_numero(quantidade)} arquivos)"
        )
    linhas.append("")

    if analise is not None:
        preservados = analise.preservados()
        linhas.append("PROTEÇÃO DE ARQUIVOS")
        linhas.append(f"  Itens preservados na análise: {formatar_numero(len(preservados))}")
        linhas.append(
            "  Documentos, bancos de dados, configurações, mídias grandes e arquivos "
            "em uso nunca são tocados."
        )

        if preservados:
            linhas.append("")
            linhas.append("MOTIVOS DAS PRESERVAÇÕES")
            agrupados_analise: dict[str, list[str]] = {}
            for item in preservados:
                agrupados_analise.setdefault(
                    motivo_resumido(item.motivo), []
                ).append(item.caminho)
            for motivo, caminhos in sorted(
                agrupados_analise.items(), key=lambda par: len(par[1]), reverse=True
            ):
                linhas.append(f"  • {motivo}: {len(caminhos)} item(ns)")
                for caminho in caminhos[: limite_exemplos // 2]:
                    linhas.append(f"      {caminho}")

        if analise.avisos:
            linhas.append("")
            linhas.append("OBSERVAÇÕES DA ANÁLISE")
            for aviso in analise.avisos:
                linhas.append(f"  • {aviso}")
        linhas.append("")

    if resultado.ignorados:
        linhas.append("ARQUIVOS NÃO EXCLUÍDOS (E POR QUÊ)")
        agrupados: dict[str, list[str]] = {}
        for caminho, motivo in resultado.ignorados:
            agrupados.setdefault(motivo_resumido(motivo), []).append(caminho)

        for motivo, caminhos in sorted(
            agrupados.items(), key=lambda par: len(par[1]), reverse=True
        ):
            linhas.append(f"  • {motivo}: {len(caminhos)} item(ns)")
            for caminho in caminhos[:limite_exemplos]:
                linhas.append(f"      {caminho}")
            if len(caminhos) > limite_exemplos:
                linhas.append(f"      ... e mais {len(caminhos) - limite_exemplos}")
        linhas.append("")

    if resultado.arquivos_excluidos == 0 and resultado.bytes_liberados == 0:
        linhas.append("Nenhum arquivo foi excluído nesta execução.")
        linhas.append("")

    linhas.append(_linha_separadora())
    linhas.append("Nenhum dado do usuário foi enviado para a internet.")
    return "\n".join(linhas)
