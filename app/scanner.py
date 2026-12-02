# -*- coding: utf-8 -*-
"""
Análise e execução da limpeza das pastas temporárias.

Fluxo de segurança:
  1. A análise (somente leitura) monta uma lista de itens "excluir"/"preservar".
  2. A exclusão só acontece em `executar_limpeza()`, depois da confirmação do
     usuário, e cada item passa de novo por `safety.validar_exclusao()`.

Nenhuma função apaga uma pasta temporária inteira, não usa curingas, não altera
permissões e não força a remoção de arquivos em uso.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

from . import config, safety
from .utils import eh_reparse_point, formatar_bytes, modificado_ha_pouco, verificar_uso

EXCLUIR = "excluir"
PRESERVAR = "preservar"


# ------------------------------------------------------------------- estruturas
@dataclass
class Item:
    """Um arquivo ou pasta avaliado durante a análise."""

    categoria: str            # "temp_user", "temp_local" ou "temp_win"
    caminho: str
    raiz: str                 # pasta temporária autorizada que contém o item
    tamanho: int = 0
    eh_pasta: bool = False
    arquivos_internos: int = 0
    acao: str = EXCLUIR       # "excluir" ou "preservar"
    motivo: str = ""          # motivo da preservação (ou da falha)

    @property
    def excluir(self) -> bool:
        return self.acao == EXCLUIR


@dataclass
class Analise:
    """Resultado completo de uma análise."""

    itens: list[Item] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    def adicionar(self, item: Item) -> None:
        self.itens.append(item)

    def por_categoria(self, categoria: str) -> list[Item]:
        return [i for i in self.itens if i.categoria == categoria]

    def excluiveis(self) -> list[Item]:
        return [i for i in self.itens if i.excluir]

    def preservados(self) -> list[Item]:
        return [i for i in self.itens if not i.excluir]

    def total_excluivel(self) -> int:
        return sum(i.tamanho for i in self.excluiveis())


@dataclass
class ResultadoLimpeza:
    """Números do relatório final."""

    arquivos_excluidos: int = 0
    bytes_liberados: int = 0
    pastas_removidas: int = 0
    bytes_por_categoria: dict[str, int] = field(default_factory=dict)
    arquivos_por_categoria: dict[str, int] = field(default_factory=dict)
    ignorados: list[tuple[str, str]] = field(default_factory=list)

    def registrar(self, categoria: str, arquivos: int, tamanho: int) -> None:
        self.arquivos_excluidos += arquivos
        self.bytes_liberados += tamanho
        self.bytes_por_categoria[categoria] = (
            self.bytes_por_categoria.get(categoria, 0) + tamanho
        )
        self.arquivos_por_categoria[categoria] = (
            self.arquivos_por_categoria.get(categoria, 0) + arquivos
        )

    def ignorar(self, caminho: str, motivo: str) -> None:
        self.ignorados.append((caminho, motivo))

    def texto_categoria(self, categoria: str) -> str:
        return formatar_bytes(self.bytes_por_categoria.get(categoria, 0))


# ------------------------------------------------------------------- proteções
def _preservar(
    categoria: str, caminho: str, raiz: str, motivo: str,
    tamanho: int = 0, eh_pasta: bool = False, internos: int = 0,
) -> Item:
    return Item(
        categoria=categoria,
        caminho=caminho,
        raiz=raiz,
        tamanho=tamanho,
        eh_pasta=eh_pasta,
        arquivos_internos=internos,
        acao=PRESERVAR,
        motivo=motivo,
    )


def _decidir_arquivo(caminho: str, nome: str, tamanho: int) -> tuple[str, str]:
    """
    Decide se um arquivo dentro de uma pasta temporária pode ser apagado.

    Retorna (acao, motivo). Qualquer dúvida resulta em PRESERVAR.
    """
    extensao = os.path.splitext(nome)[1].lower()
    nome_minusculo = nome.lower()

    # Documentos, bancos de dados, configurações e credenciais nunca são removidos.
    if extensao in config.PROTECTED_FILE_EXT:
        return PRESERVAR, f"arquivo protegido ({extensao})"

    # Nomes que sugerem documentos, projetos, contas ou backups.
    for termo in config.SUSPICIOUS_NAME_TOKENS:
        if termo in nome_minusculo:
            return PRESERVAR, "nome sugere conteúdo do usuário"

    # Mídia grande em pasta temporária pode ser material pessoal em uso.
    if extensao in config.MEDIA_EXT and tamanho >= config.MEDIA_PROTECT_MIN_BYTES:
        return PRESERVAR, (
            f"mídia grande ({formatar_bytes(tamanho)}) preservada por precaução"
        )

    # Arquivo sendo gravado neste instante.
    if modificado_ha_pouco(caminho, config.RECENT_GRACE_MINUTES):
        return PRESERVAR, "modificado há poucos minutos"

    em_uso, motivo = verificar_uso(caminho)
    if em_uso:
        return PRESERVAR, motivo

    return EXCLUIR, ""


def _nome_sensivel(nome: str) -> bool:
    """
    Informa se um nome de pasta sugere conteúdo do usuário.

    Exemplos protegidos: "Documentos", "backup", "meus_documentos",
    "config", "projeto_final". Em caso de dúvida, a pasta não é tocada.
    """
    minusculo = nome.strip().lower()
    if minusculo in config.PROTECTED_DIR_NAMES:
        return True
    return any(termo in minusculo for termo in config.SUSPICIOUS_NAME_TOKENS)


def _pertence_ao_programa(caminho: str) -> bool:
    """Evita apagar arquivos do próprio programa em execução."""
    alvo = os.path.normcase(os.path.abspath(caminho))
    raizes = {
        os.path.normcase(os.path.abspath(os.path.dirname(sys.executable))),
        os.path.normcase(os.path.abspath(getattr(sys, "_MEIPASS", "") or ".")),
        os.path.normcase(os.path.abspath(os.path.dirname(os.path.abspath(__file__)))),
    }
    for raiz in raizes:
        if alvo == raiz or alvo.startswith(raiz + os.sep):
            return True
    return False


def _medir_pasta(pasta: str) -> tuple[int, int]:
    """
    Soma tamanho e quantidade de arquivos de uma pasta, sem seguir links.

    Retorna (bytes, arquivos). Em caso de erro, devolve o que já foi medido.
    """
    total_bytes = 0
    total_arquivos = 0
    pilha = [(pasta, 0)]
    while pilha:
        atual, profundidade = pilha.pop()
        if profundidade > config.MAX_DEPTH:
            continue
        try:
            entradas = list(os.scandir(atual))
        except OSError:
            continue
        for entrada in entradas:
            if eh_reparse_point(entrada.path):
                continue
            try:
                if entrada.is_dir(follow_symlinks=False):
                    pilha.append((entrada.path, profundidade + 1))
                else:
                    total_bytes += entrada.stat(follow_symlinks=False).st_size
                    total_arquivos += 1
            except OSError:
                continue
    return total_bytes, total_arquivos


# ---------------------------------------------------------------------- análise
def analisar_temp(categoria: str, raiz: str) -> Analise:
    """
    Analisa os itens de primeiro nível de uma pasta temporária.

    Arquivos são avaliados individualmente; subpastas são tratadas como um
    conjunto (a exclusão interna acontece no momento da limpeza, sempre pulando
    arquivos em uso, documentos e itens recentes).
    """
    analise = Analise()

    ok, motivo = safety.raiz_autorizada(raiz)
    if not ok:
        analise.avisos.append(f"{raiz or '(sem caminho)'}: {motivo}")
        return analise

    try:
        entradas = list(os.scandir(raiz))
    except OSError as erro:
        analise.avisos.append(f"Não foi possível abrir {raiz}: {erro.strerror}")
        return analise

    for entrada in entradas:
        caminho = entrada.path

        if _pertence_ao_programa(caminho):
            analise.adicionar(
                _preservar(categoria, caminho, raiz,
                           "pasta/arquivo do próprio programa em execução",
                           eh_pasta=True)
            )
            continue

        if entrada.is_symlink() or eh_reparse_point(caminho):
            analise.adicionar(
                _preservar(categoria, caminho, raiz, "atalho/link simbólico",
                           eh_pasta=True)
            )
            continue

        if entrada.is_dir(follow_symlinks=False):
            if _nome_sensivel(entrada.name):
                analise.adicionar(
                    _preservar(categoria, caminho, raiz,
                               "pasta com nome de conteúdo do usuário",
                               eh_pasta=True)
                )
                continue
            bytes_totais, arquivos = _medir_pasta(caminho)
            if arquivos == 0:
                analise.adicionar(
                    Item(categoria=categoria, caminho=caminho, raiz=raiz,
                         eh_pasta=True, acao=EXCLUIR)
                )
                continue
            analise.adicionar(
                Item(
                    categoria=categoria,
                    caminho=caminho,
                    raiz=raiz,
                    tamanho=bytes_totais,
                    eh_pasta=True,
                    arquivos_internos=arquivos,
                    acao=EXCLUIR,
                )
            )
            continue

        try:
            tamanho = entrada.stat(follow_symlinks=False).st_size
        except OSError:
            tamanho = 0

        acao, motivo = _decidir_arquivo(caminho, entrada.name, tamanho)
        analise.adicionar(
            Item(
                categoria=categoria,
                caminho=caminho,
                raiz=raiz,
                tamanho=tamanho,
                acao=acao,
                motivo=motivo,
            )
        )

    return analise


def analisar_tudo(pastas: list[tuple[str, str]] | None = None) -> Analise:
    """Executa a análise de todas as pastas temporárias autorizadas."""
    resultado = Analise()
    for categoria, caminho in (pastas if pastas is not None else config.pastas_temporarias()):
        parte = analisar_temp(categoria, caminho)
        resultado.itens.extend(parte.itens)
        resultado.avisos.extend(parte.avisos)
    return resultado


# --------------------------------------------------------------------- exclusão
def _motivo_do_erro(erro: OSError) -> str:
    """Traduz um erro do sistema em motivo legível para o relatório."""
    if isinstance(erro, PermissionError):
        return "bloqueado por outro programa ou sem permissão"
    codigo = getattr(erro, "winerror", None)
    if codigo == 32:
        return "em uso por outro programa"
    if codigo == 5:
        return "sem permissão (requer administrador)"
    if codigo == 145:
        return "pasta não está vazia (contém arquivos em uso)"
    if codigo == 3:
        return "caminho não existe mais"
    return erro.strerror or "erro desconhecido"


def _tentar_excluir_arquivo(caminho: str, raiz: str) -> tuple[bool, int, str]:
    """
    Exclui um único arquivo após todas as verificações.

    Retorna (excluido, bytes_liberados, motivo_falha).
    """
    ok, motivo = safety.validar_exclusao(caminho, raiz)
    if not ok:
        return False, 0, motivo

    em_uso, motivo_uso = verificar_uso(caminho)
    if em_uso:
        return False, 0, motivo_uso

    try:
        tamanho = os.path.getsize(caminho)
    except OSError:
        tamanho = 0

    try:
        # os.remove não segue links simbólicos: remove apenas o próprio link.
        os.remove(caminho)
    except FileNotFoundError:
        return False, 0, "já não existia"
    except OSError as erro:
        return False, 0, _motivo_do_erro(erro)

    return True, tamanho, ""


def _excluir_pasta(
    pasta: str, raiz: str, resultado: ResultadoLimpeza
) -> tuple[int, int, int]:
    """
    Remove o conteúdo de uma subpasta temporária e, se possível, a pasta.

    Cada arquivo passa pelas mesmas regras da análise (documentos, mídias
    grandes e itens recentes são preservados). Pastas só são removidas quando
    ficam vazias: nada é forçado e nenhuma permissão é alterada.

    Retorna (arquivos_excluidos, bytes_liberados, pastas_removidas).
    """
    arquivos_ok = 0
    bytes_ok = 0
    pastas: list[str] = []

    for atual, subpastas, arquivos in os.walk(pasta, topdown=True, followlinks=False):
        # Subpastas com nome de conteúdo do usuário não são percorridas nem
        # apagadas (ex.: "Documentos", "backup", "meus_documentos").
        for nome_pasta in list(subpastas):
            caminho_pasta = os.path.join(atual, nome_pasta)
            if _nome_sensivel(nome_pasta) or eh_reparse_point(caminho_pasta):
                resultado.ignorar(caminho_pasta, "pasta com conteúdo do usuário")
                subpastas.remove(nome_pasta)

        for nome in arquivos:
            caminho = os.path.join(atual, nome)
            if eh_reparse_point(caminho):
                resultado.ignorar(caminho, "atalho/link simbólico")
                continue

            try:
                tamanho = os.path.getsize(caminho)
            except OSError:
                tamanho = 0

            acao, motivo = _decidir_arquivo(caminho, nome, tamanho)
            if acao != EXCLUIR:
                resultado.ignorar(caminho, motivo)
                continue

            excluido, tamanho_real, motivo_falha = _tentar_excluir_arquivo(caminho, raiz)
            if excluido:
                arquivos_ok += 1
                bytes_ok += tamanho_real
            else:
                resultado.ignorar(caminho, motivo_falha)
        pastas.append(atual)

    pastas_removidas = 0
    for diretorio in reversed(pastas):
        ok, motivo = safety.validar_exclusao(diretorio, raiz)
        if not ok:
            resultado.ignorar(diretorio, motivo)
            continue
        try:
            os.rmdir(diretorio)
            pastas_removidas += 1
        except OSError as erro:
            resultado.ignorar(diretorio, _motivo_do_erro(erro))

    return arquivos_ok, bytes_ok, pastas_removidas


def executar_limpeza(
    itens: list[Item],
    progresso=None,
) -> ResultadoLimpeza:
    """
    Executa a exclusão dos itens marcados como "excluir".

    `progresso(indice, total, mensagem)` é opcional e serve para a interface.
    Retorna os números do relatório final.
    """
    resultado = ResultadoLimpeza()
    para_excluir = [i for i in itens if i.excluir]
    total = len(para_excluir)

    for indice, item in enumerate(para_excluir, start=1):
        if progresso:
            progresso(indice, total, item.caminho)

        # Revalidação obrigatória logo antes de apagar.
        ok, motivo = safety.validar_exclusao(item.caminho, item.raiz)
        if not ok:
            resultado.ignorar(item.caminho, motivo)
            continue

        if item.eh_pasta:
            arquivos, tamanho, pastas = _excluir_pasta(item.caminho, item.raiz, resultado)
            resultado.registrar(item.categoria, arquivos, tamanho)
            resultado.pastas_removidas += pastas
            continue

        excluido, tamanho, motivo = _tentar_excluir_arquivo(item.caminho, item.raiz)
        if excluido:
            resultado.registrar(item.categoria, 1, tamanho)
        else:
            resultado.ignorar(item.caminho, motivo)

    return resultado
