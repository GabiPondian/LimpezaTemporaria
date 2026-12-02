# -*- coding: utf-8 -*-
"""
Interface gráfica (Tkinter) — Limpeza Segura de Temporários.

A interface apenas coordena: toda a lógica destrutiva está em `scanner.py` e
sempre passa por confirmação explícita. Nada é apagado silenciosamente.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
import time
import traceback
from tkinter import messagebox, ttk

from . import config, processes, report
from .scanner import Analise, Item, analisar_tudo, executar_limpeza
from .utils import formatar_bytes, formatar_numero, registrar_erro

# ------------------------------------------------------------------- identidade
BG = "#0d1117"
BG2 = "#131a22"
CARD = "#161e27"
CARD_HOVER = "#1c2530"
BORDE = "#243040"
TEXTO = "#e6edf3"
TEXTO_FRACO = "#8b98a9"
ACENTO = "#31c48d"
ACENTO_ESCURO = "#249b6d"
AZUL = "#4a90e2"
AVISO = "#f0a742"
PERIGO = "#ef5f5f"
FONTE = "Segoe UI"

LIMITE_LINHAS = 3000  # linhas exibidas na lista (o relatório usa todos os itens)

_TITULOS_CARTAO = {
    "temp_user": "Usuário · %TEMP%",
    "temp_local": "Local · %LOCALAPPDATA%\\Temp",
    "temp_win": "Windows · %WINDIR%\\Temp",
}
_CORES_CARTAO = {
    "temp_user": "#9b8cff",
    "temp_local": AZUL,
    "temp_win": ACENTO,
}


# --------------------------------------------------------------------- widgets
def criar_botao(master, texto, comando, tipo="primario", largura=None):
    """Cria um botão achatado, com cores por tipo e efeito de foco."""
    paletas = {
        "primario": (ACENTO, "#ffffff", ACENTO_ESCURO),
        "secundario": (CARD_HOVER, TEXTO, "#25313f"),
        "perigo": ("#3a1e22", PERIGO, "#4a2529"),
        "fantasma": (CARD, TEXTO_FRACO, CARD_HOVER),
    }
    fundo, frente, hover = paletas.get(tipo, paletas["primario"])
    botao = tk.Button(
        master,
        text=texto,
        command=comando,
        bg=fundo,
        fg=frente,
        activebackground=hover,
        activeforeground=frente,
        disabledforeground="#5c6874",
        relief="flat",
        bd=0,
        padx=20,
        pady=9,
        font=(FONTE, 10, "bold"),
        cursor="hand2",
        highlightthickness=0,
    )
    if largura:
        botao.configure(width=largura)

    def ao_entrar(_evento):
        if botao["state"] != "disabled":
            botao.configure(bg=hover)

    def ao_sair(_evento):
        if botao["state"] != "disabled":
            botao.configure(bg=fundo)

    botao.bind("<Enter>", ao_entrar)
    botao.bind("<Leave>", ao_sair)
    return botao


def criar_chip(master, texto):
    """Pequeno selo de status ao lado do título."""
    return tk.Label(
        master,
        text=texto,
        bg=CARD_HOVER,
        fg=TEXTO_FRACO,
        font=(FONTE, 9),
        padx=10,
        pady=4,
    )


class CartaoCategoria(tk.Frame):
    """Cartão de uma pasta temporária."""

    def __init__(self, master, titulo: str, cor: str, descricao: str):
        super().__init__(
            master, bg=CARD, highlightbackground=BORDE, highlightthickness=1
        )
        faixa = tk.Frame(self, bg=cor, width=4)
        faixa.pack(side="left", fill="y")

        corpo = tk.Frame(self, bg=CARD)
        corpo.pack(side="left", fill="both", expand=True, padx=14, pady=12)

        tk.Label(
            corpo, text=titulo, bg=CARD, fg=TEXTO, font=(FONTE, 10, "bold"), anchor="w"
        ).pack(fill="x")

        self.valor = tk.Label(
            corpo, text="—", bg=CARD, fg=TEXTO, font=(FONTE, 19, "bold"), anchor="w"
        )
        self.valor.pack(fill="x", pady=(4, 0))

        self.detalhe = tk.Label(
            corpo,
            text=descricao,
            bg=CARD,
            fg=TEXTO_FRACO,
            font=(FONTE, 8),
            anchor="w",
            justify="left",
            wraplength=240,
        )
        self.detalhe.pack(fill="x", pady=(2, 0))
        self._descricao = descricao

    def atualizar(self, valor: str, detalhe: str | None = None, cor: str = TEXTO) -> None:
        self.valor.configure(text=valor, fg=cor)
        self.detalhe.configure(text=detalhe if detalhe is not None else self._descricao)

    def limpar(self) -> None:
        self.atualizar("—", self._descricao, TEXTO_FRACO)


class _DialogoBase(tk.Toplevel):
    """Janela modal escura reutilizada pelas confirmações."""

    def __init__(self, master, titulo: str, largura: int = 600):
        super().__init__(master)
        self.resultado: bool | None = None
        self.configure(bg=BG2)
        self.title(titulo)
        self.resizable(False, False)
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self._cancelar)
        self._largura = largura
        self._conteudo = tk.Frame(self, bg=BG2, padx=26, pady=22)
        self._conteudo.pack(fill="both", expand=True)
        self._rodape = tk.Frame(self, bg=BG2, padx=26, pady=0)
        self._rodape.pack(fill="x", pady=(0, 22))

        self.after(50, self._centralizar)

    def _centralizar(self) -> None:
        self.update_idletasks()
        largura = max(self._largura, self.winfo_reqwidth())
        altura = self.winfo_reqheight()
        mestre = self.master
        x = mestre.winfo_rootx() + (mestre.winfo_width() - largura) // 2
        y = mestre.winfo_rooty() + (mestre.winfo_height() - altura) // 3
        self.geometry(f"{largura}x{altura}+{max(0, x)}+{max(0, y)}")
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def _titulo(self, texto: str, cor: str = TEXTO) -> tk.Label:
        rotulo = tk.Label(
            self._conteudo,
            text=texto,
            bg=BG2,
            fg=cor,
            font=(FONTE, 14, "bold"),
            anchor="w",
            justify="left",
            wraplength=self._largura - 60,
        )
        rotulo.pack(fill="x", pady=(0, 10))
        return rotulo

    def _texto(self, texto: str, cor: str = TEXTO_FRACO, tamanho: int = 9) -> tk.Label:
        rotulo = tk.Label(
            self._conteudo,
            text=texto,
            bg=BG2,
            fg=cor,
            font=(FONTE, tamanho),
            anchor="w",
            justify="left",
            wraplength=self._largura - 60,
        )
        rotulo.pack(fill="x", pady=(0, 6))
        return rotulo

    def _cancelar(self) -> None:
        self.resultado = False
        self.destroy()

    def esperar(self) -> bool:
        self.wait_window(self)
        return bool(self.resultado)


# --------------------------------------------------------------------- diálogos
class DialogoResumo(_DialogoBase):
    """Confirmação da limpeza com resumo do que será excluído."""

    def __init__(self, master, linhas_categorias: list[str], total_texto: str, total_itens: int):
        super().__init__(master, "Confirmar limpeza", largura=640)
        self._titulo("Confirmar limpeza")
        self._texto(
            f"{formatar_numero(total_itens)} arquivo(s) poderão ser excluídos, liberando "
            f"cerca de {total_texto}.",
            cor=TEXTO,
            tamanho=10,
        )

        caixa = tk.Frame(self._conteudo, bg=CARD, highlightbackground=BORDE, highlightthickness=1)
        caixa.pack(fill="x", pady=(8, 12))
        for linha in linhas_categorias:
            tk.Label(
                caixa,
                text=linha,
                bg=CARD,
                fg=TEXTO_FRACO,
                font=(FONTE, 9),
                anchor="w",
                justify="left",
                wraplength=560,
            ).pack(fill="x", padx=14, pady=3)

        self._texto(
            "• Somente pastas temporárias do Windows são limpas.\\n"
            "• Arquivos em uso, bloqueados ou com qualquer dúvida serão ignorados.\\n"
            "• Documentos, configurações, bancos de dados e mídias grandes são preservados.",
            cor=TEXTO_FRACO,
        )

        criar_botao(self._rodape, "Cancelar", self._cancelar, "secundario").pack(side="right")
        criar_botao(self._rodape, "Iniciar limpeza", self._confirmar, "primario").pack(
            side="right", padx=(0, 10)
        )

    def _confirmar(self) -> None:
        self.resultado = True
        self.destroy()


class JanelaRelatorio(tk.Toplevel):
    """Relatório final em texto, com opção de copiar."""

    def __init__(self, master, texto: str, titulo: str = "Relatório final"):
        super().__init__(master)
        self.configure(bg=BG2)
        self.title(titulo)
        self.transient(master)
        self.geometry("820x620")
        self.minsize(600, 400)

        cabecalho = tk.Frame(self, bg=BG2, padx=22, pady=16)
        cabecalho.pack(fill="x")
        tk.Label(
            cabecalho, text=titulo, bg=BG2, fg=TEXTO, font=(FONTE, 15, "bold"), anchor="w"
        ).pack(side="left")

        corpo = tk.Frame(self, bg=BG2, padx=22, pady=0)
        corpo.pack(fill="both", expand=True)

        area = tk.Frame(corpo, bg=CARD, highlightbackground=BORDE, highlightthickness=1)
        area.pack(fill="both", expand=True)

        barra = ttk.Scrollbar(area, orient="vertical")
        barra.pack(side="right", fill="y")

        self.texto = tk.Text(
            area,
            bg=CARD,
            fg=TEXTO,
            insertbackground=TEXTO,
            relief="flat",
            bd=0,
            padx=16,
            pady=14,
            wrap="word",
            font=("Consolas", 9),
            yscrollcommand=barra.set,
        )
        self.texto.pack(side="left", fill="both", expand=True)
        barra.configure(command=self.texto.yview)
        self.texto.insert("1.0", texto)
        self.texto.configure(state="disabled")
        self._texto_original = texto

        rodape = tk.Frame(self, bg=BG2, padx=22, pady=16)
        rodape.pack(fill="x")
        criar_botao(rodape, "Fechar", self.destroy, "secundario").pack(side="right")
        criar_botao(rodape, "Copiar relatório", self._copiar, "primario").pack(
            side="right", padx=(0, 10)
        )

        self.after(50, lambda: self._centralizar(master))

    def _centralizar(self, master) -> None:
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _copiar(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self._texto_original)
        messagebox.showinfo(
            "Relatório copiado",
            "O relatório foi copiado para a área de transferência.",
            parent=self,
        )


class JanelaExclusoes(tk.Toplevel):
    """Pré-visualização somente dos itens que serão apagados."""

    def __init__(self, master, itens: list[Item]):
        super().__init__(master)
        self.configure(bg=BG2)
        self.title("Revisar exclusões")
        self.transient(master)
        self.geometry("900x600")
        self.minsize(640, 420)

        total = sum(i.tamanho for i in itens)
        cabecalho = tk.Frame(self, bg=BG2, padx=20, pady=16)
        cabecalho.pack(fill="x")
        tk.Label(
            cabecalho,
            text="Itens que serão excluídos",
            bg=BG2,
            fg=TEXTO,
            font=(FONTE, 14, "bold"),
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            cabecalho,
            text=(
                f"{formatar_numero(len(itens))} item(ns) · {formatar_bytes(total)} · "
                "tudo dentro das pastas temporárias autorizadas"
            ),
            bg=BG2,
            fg=TEXTO_FRACO,
            font=(FONTE, 9),
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        corpo = tk.Frame(self, bg=BG2, padx=20)
        corpo.pack(fill="both", expand=True)

        colunas = ("categoria", "caminho", "tamanho")
        self.arvore = ttk.Treeview(corpo, columns=colunas, show="headings")
        self.arvore.heading("categoria", text="Local")
        self.arvore.heading("caminho", text="Caminho")
        self.arvore.heading("tamanho", text="Tamanho")
        self.arvore.column("categoria", width=170, anchor="w")
        self.arvore.column("caminho", width=580, anchor="w")
        self.arvore.column("tamanho", width=110, anchor="e")

        barra = ttk.Scrollbar(corpo, orient="vertical", command=self.arvore.yview)
        self.arvore.configure(yscrollcommand=barra.set)
        self.arvore.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")

        for item in sorted(itens, key=lambda i: (i.categoria, i.caminho.lower()))[:LIMITE_LINHAS]:
            self.arvore.insert(
                "",
                "end",
                values=(
                    config.CATEGORIAS.get(item.categoria, item.categoria),
                    self._caminho(item),
                    formatar_bytes(item.tamanho),
                ),
            )

        rodape = tk.Frame(self, bg=BG2, padx=20, pady=14)
        rodape.pack(fill="x")
        criar_botao(rodape, "Fechar", self.destroy, "secundario").pack(side="right")

    @staticmethod
    def _caminho(item: Item) -> str:
        texto = item.caminho
        if item.eh_pasta:
            texto += f"  (pasta, {item.arquivos_internos} arquivo(s))"
        return texto


# ------------------------------------------------------------------ app principal
class Aplicativo(tk.Tk):
    """Janela principal da ferramenta."""

    def __init__(self):
        super().__init__()
        self.title(f"{config.APP_TITLE} · v{config.APP_VERSION}")
        self.geometry("1120x820")
        self.minsize(960, 700)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar)

        # Estado da aplicação.
        self.analise: Analise | None = None
        self.resultado = None
        self.filtro = "todos"
        self._ocupado = False
        self._relatorio_texto = ""
        self._inicio_analise = 0.0
        self.pastas = config.pastas_temporarias()

        self._configurar_estilo()
        self._montar_interface()
        self.after(200, self._atualizar_chips)

    # ------------------------------------------------------------------ estilo
    def _configurar_estilo(self) -> None:
        estilo = ttk.Style(self)
        try:
            estilo.theme_use("clam")
        except tk.TclError:
            pass

        estilo.configure(
            "Limpeza.Horizontal.TProgressbar",
            troughcolor=CARD,
            background=ACENTO,
            bordercolor=CARD,
            lightcolor=ACENTO,
            darkcolor=ACENTO,
            thickness=10,
        )
        estilo.configure(
            "Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=TEXTO,
            borderwidth=0,
            rowheight=26,
            font=(FONTE, 9),
        )
        estilo.configure(
            "Treeview.Heading",
            background=BG2,
            foreground=TEXTO_FRACO,
            relief="flat",
            font=(FONTE, 9, "bold"),
            padding=(6, 6),
        )
        estilo.map("Treeview", background=[("selected", "#1f3a4d")])
        estilo.map("Treeview.Heading", background=[("active", CARD_HOVER)])
        estilo.configure(
            "Vertical.TScrollbar",
            background=CARD,
            troughcolor=BG,
            bordercolor=BG,
            arrowcolor=TEXTO_FRACO,
            relief="flat",
        )

    # ------------------------------------------------------------------ layout
    def _montar_interface(self) -> None:
        externo = tk.Frame(self, bg=BG, padx=26, pady=20)
        externo.pack(fill="both", expand=True)

        self._montar_cabecalho(externo)
        self._montar_aviso_seguranca(externo)
        self._montar_cartoes(externo)
        self._montar_acoes(externo)
        self._montar_progresso(externo)
        self._montar_lista(externo)
        self._montar_rodape(externo)

    def _montar_cabecalho(self, master) -> None:
        cabecalho = tk.Frame(master, bg=BG)
        cabecalho.pack(fill="x")

        esquerda = tk.Frame(cabecalho, bg=BG)
        esquerda.pack(side="left", anchor="w")

        tk.Label(
            esquerda,
            text=config.APP_TITLE,
            bg=BG,
            fg=TEXTO,
            font=(FONTE, 19, "bold"),
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            esquerda,
            text=config.APP_SUBTITLE,
            bg=BG,
            fg=TEXTO_FRACO,
            font=(FONTE, 9),
            anchor="w",
            justify="left",
            wraplength=660,
        ).pack(anchor="w", pady=(4, 0))

        direita = tk.Frame(cabecalho, bg=BG)
        direita.pack(side="right", anchor="e")

        self.chip_admin = criar_chip(direita, "Verificando privilégios...")
        self.chip_admin.pack(side="right")

        self.btn_elevar = criar_botao(
            direita, "Executar como administrador", self._elevar, "secundario"
        )
        self.btn_elevar.pack(side="right", padx=(0, 8))

    def _montar_aviso_seguranca(self, master) -> None:
        faixa = tk.Frame(master, bg="#15211b", highlightbackground="#1f3a2c", highlightthickness=1)
        faixa.pack(fill="x", pady=(16, 14))
        tk.Label(
            faixa,
            text="🛡",
            bg="#15211b",
            fg=ACENTO,
            font=(FONTE, 13),
        ).pack(side="left", padx=(14, 8), pady=10)
        tk.Label(
            faixa,
            text=(
                "Modo seguro: nada é excluído sem sua confirmação. Este aplicativo limpa "
                "somente pastas temporárias — ele não mexe no CapCut, em programas instalados "
                "nem na Lixeira."
            ),
            bg="#15211b",
            fg="#b9d6c6",
            font=(FONTE, 9),
            anchor="w",
            justify="left",
            wraplength=940,
        ).pack(side="left", pady=10, padx=(0, 14))

    def _montar_cartoes(self, master) -> None:
        area = tk.Frame(master, bg=BG)
        area.pack(fill="x", pady=(0, 14))

        self.cartoes: dict[str, CartaoCategoria] = {}
        for indice, (categoria, caminho) in enumerate(self.pastas):
            area.columnconfigure(indice, weight=1, uniform="cartao")
            cartao = CartaoCategoria(
                area,
                _TITULOS_CARTAO.get(categoria, categoria),
                _CORES_CARTAO.get(categoria, ACENTO),
                caminho,
            )
            cartao.grid(row=0, column=indice, sticky="nsew", padx=(0 if indice == 0 else 10, 0))
            self.cartoes[categoria] = cartao

    def _montar_acoes(self, master) -> None:
        acoes = tk.Frame(master, bg=BG)
        acoes.pack(fill="x", pady=(0, 12))

        self.btn_analisar = criar_botao(acoes, "Analisar arquivos", self.iniciar_analise, "primario")
        self.btn_analisar.pack(side="left")

        self.btn_limpar = criar_botao(acoes, "Iniciar limpeza", self.iniciar_limpeza, "secundario")
        self.btn_limpar.pack(side="left", padx=(10, 0))
        self.btn_limpar.configure(state="disabled")

        self.btn_ver = criar_botao(acoes, "Revisar exclusões", self.mostrar_exclusoes, "secundario")
        self.btn_ver.pack(side="left", padx=(10, 0))
        self.btn_ver.configure(state="disabled")

        self.btn_relatorio = criar_botao(
            acoes, "Ver relatório", self.mostrar_relatorio, "fantasma"
        )
        self.btn_relatorio.pack(side="right")
        self.btn_relatorio.configure(state="disabled")

    def _montar_progresso(self, master) -> None:
        area = tk.Frame(master, bg=BG)
        area.pack(fill="x", pady=(0, 14))

        self.progresso = ttk.Progressbar(
            area, style="Limpeza.Horizontal.TProgressbar", maximum=100, value=0
        )
        self.progresso.pack(fill="x")

        linha = tk.Frame(area, bg=BG)
        linha.pack(fill="x", pady=(6, 0))
        self.lbl_status = tk.Label(
            linha,
            text="Pronto. Clique em “Analisar arquivos” para começar.",
            bg=BG,
            fg=TEXTO_FRACO,
            font=(FONTE, 9),
            anchor="w",
            justify="left",
            wraplength=900,
        )
        self.lbl_status.pack(side="left")
        self.lbl_pct = tk.Label(
            linha, text="", bg=BG, fg=TEXTO_FRACO, font=(FONTE, 9, "bold")
        )
        self.lbl_pct.pack(side="right")

    def _montar_lista(self, master) -> None:
        area = tk.Frame(master, bg=BG)
        area.pack(fill="both", expand=True)

        topo = tk.Frame(area, bg=BG)
        topo.pack(fill="x", pady=(0, 8))
        tk.Label(
            topo,
            text="Arquivos encontrados",
            bg=BG,
            fg=TEXTO,
            font=(FONTE, 11, "bold"),
        ).pack(side="left")

        self.lbl_resumo_lista = tk.Label(
            topo, text="", bg=BG, fg=TEXTO_FRACO, font=(FONTE, 9)
        )
        self.lbl_resumo_lista.pack(side="left", padx=(12, 0))

        filtros = tk.Frame(topo, bg=BG)
        filtros.pack(side="right")
        self.botoes_filtro: dict[str, tk.Button] = {}
        for chave, rotulo in (
            ("todos", "Tudo"),
            ("excluir", "Será excluído"),
            ("preservar", "Preservado"),
        ):
            botao = criar_botao(
                filtros, rotulo, lambda c=chave: self.definir_filtro(c), "fantasma"
            )
            botao.pack(side="left", padx=(8, 0))
            botao.configure(pady=4, padx=12, font=(FONTE, 8, "bold"))
            self.botoes_filtro[chave] = botao

        quadro = tk.Frame(area, bg=CARD, highlightbackground=BORDE, highlightthickness=1)
        quadro.pack(fill="both", expand=True)

        colunas = ("categoria", "caminho", "tamanho", "situacao")
        self.arvore = ttk.Treeview(quadro, columns=colunas, show="headings")
        for chave, titulo, largura, alinhamento in (
            ("categoria", "Local", 185, "w"),
            ("caminho", "Caminho", 590, "w"),
            ("tamanho", "Tamanho", 100, "e"),
            ("situacao", "Situação", 260, "w"),
        ):
            self.arvore.heading(chave, text=titulo)
            self.arvore.column(
                chave, width=largura, anchor=alinhamento, stretch=(chave == "caminho")
            )

        self.arvore.tag_configure("excluir", foreground=ACENTO)
        self.arvore.tag_configure("preservar", foreground=TEXTO_FRACO)

        barra = ttk.Scrollbar(quadro, orient="vertical", command=self.arvore.yview)
        self.arvore.configure(yscrollcommand=barra.set)
        self.arvore.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")

    def _montar_rodape(self, master) -> None:
        rodape = tk.Frame(master, bg=BG)
        rodape.pack(fill="x", pady=(10, 0))
        tk.Label(
            rodape,
            text=(
                "Ferramenta 100% local · nenhum arquivo é enviado para a internet · "
                "em caso de dúvida, o arquivo é preservado"
            ),
            bg=BG,
            fg="#5c6874",
            font=(FONTE, 8),
            anchor="w",
        ).pack(side="left")

    # --------------------------------------------------------------- utilidades
    def _atualizar_chips(self) -> None:
        if processes.eh_administrador():
            self.chip_admin.configure(text="Administrador: sim", fg=ACENTO)
            self.btn_elevar.pack_forget()
        else:
            self.chip_admin.configure(text="Administrador: não", fg=TEXTO_FRACO)
            if not self.btn_elevar.winfo_ismapped():
                self.btn_elevar.pack(side="right", padx=(0, 8), before=self.chip_admin)

    def _definir_status(self, texto: str, cor: str = TEXTO_FRACO) -> None:
        self.lbl_status.configure(text=texto, fg=cor)

    def _definir_botoes(self) -> None:
        ocupado = self._ocupado
        tem_analise = self.analise is not None and bool(self.analise.itens)

        self.btn_analisar.configure(state="disabled" if ocupado else "normal")

        pode_limpar = tem_analise and not ocupado and bool(self.analise.excluiveis())
        self.btn_limpar.configure(state="normal" if pode_limpar else "disabled")
        self.btn_ver.configure(
            state="normal" if (tem_analise and not ocupado) else "disabled"
        )
        self.btn_relatorio.configure(
            state="normal" if (self._relatorio_texto and not ocupado) else "disabled"
        )

    def _rodar_em_thread(self, tarefa, ao_terminar) -> None:
        """
        Executa `tarefa(fila)` em segundo plano e devolve o resultado na thread
        da interface. A fila transporta eventos de progresso.
        """
        fila: queue.Queue = queue.Queue()

        def alvo():
            try:
                fila.put(("fim", tarefa(fila)))
            except Exception as erro:  # nunca deixa a interface travada
                fila.put(("erro", erro))

        threading.Thread(target=alvo, daemon=True).start()

        def verificar():
            try:
                while True:
                    tipo, valor = fila.get_nowait()
                    if tipo == "progresso":
                        fracao, mensagem = valor
                        self._atualizar_progresso(fracao, mensagem)
                    elif tipo == "fim":
                        self._encerrar_operacao()
                        ao_terminar(valor)
                        return
                    else:
                        self._encerrar_operacao()
                        messagebox.showerror(
                            "Erro inesperado",
                            "A operação foi interrompida por um erro:\n\n"
                            f"{valor}\n\nNenhuma exclusão adicional foi feita.",
                        )
                        self._definir_status("Operação interrompida.", PERIGO)
                        return
            except queue.Empty:
                pass
            self.after(80, verificar)

        self.after(80, verificar)

    def _iniciar_progresso_indeterminado(self, mensagem: str) -> None:
        self.progresso.configure(mode="indeterminate", value=0)
        self.progresso.start(18)
        self.lbl_pct.configure(text="")
        self._definir_status(mensagem, TEXTO)

    def _atualizar_progresso(self, fracao: float, mensagem: str) -> None:
        if fracao < 0:
            return
        valor = max(0.0, min(100.0, fracao))
        self.progresso.configure(mode="determinate", value=valor)
        self.lbl_pct.configure(text=f"{valor:.0f}%")
        self._definir_status(mensagem, TEXTO_FRACO)

    def _encerrar_operacao(self) -> None:
        self._ocupado = False
        try:
            self.progresso.stop()
        except tk.TclError:
            pass
        self.progresso.configure(mode="determinate")
        self.lbl_pct.configure(text="")
        self._definir_botoes()

    # --------------------------------------------------------------- análise
    def iniciar_analise(self) -> None:
        if self._ocupado:
            return

        self._ocupado = True
        self._definir_botoes()
        self._iniciar_progresso_indeterminado("Analisando pastas temporárias...")
        self._inicio_analise = time.time()

        pastas = list(self.pastas)
        self._rodar_em_thread(
            lambda fila: analisar_tudo(pastas),
            self._concluir_analise,
        )

    def _concluir_analise(self, analise: Analise) -> None:
        self.analise = analise
        self.progresso.configure(value=100)
        self.lbl_pct.configure(text="100%")

        total = analise.total_excluivel()
        excluiveis = analise.excluiveis()
        preservados = analise.preservados()

        for chave, cartao in self.cartoes.items():
            itens = [i for i in analise.por_categoria(chave) if i.excluir]
            tamanho = sum(i.tamanho for i in itens)
            cartao.atualizar(
                formatar_bytes(tamanho),
                f"{formatar_numero(len(itens))} item(ns) podem ser excluídos"
                if itens
                else "Nada descartável encontrado",
                ACENTO if itens else TEXTO_FRACO,
            )

        self._preencher_lista()

        duracao = time.time() - self._inicio_analise
        if excluiveis:
            self._definir_status(
                f"Análise concluída em {duracao:.1f}s: "
                f"{formatar_numero(len(excluiveis))} item(ns) podem ser excluídos "
                f"({formatar_bytes(total)}). {formatar_numero(len(preservados))} "
                "item(ns) serão preservados.",
                TEXTO,
            )
        else:
            self._definir_status(
                "Análise concluída: nenhum arquivo descartável encontrado. "
                "Nada será excluído.",
                TEXTO,
            )

        if analise.avisos:
            self._definir_status(
                self.lbl_status["text"] + " · " + analise.avisos[0],
                AVISO,
            )

        self._definir_botoes()

    def _itens_filtrados(self) -> list[Item]:
        if not self.analise:
            return []
        if self.filtro == "excluir":
            itens = self.analise.excluiveis()
        elif self.filtro == "preservar":
            itens = self.analise.preservados()
        else:
            itens = list(self.analise.itens)
        return sorted(itens, key=lambda i: (i.categoria, i.caminho.lower()))

    def _preencher_lista(self) -> None:
        self.arvore.delete(*self.arvore.get_children())
        itens = self._itens_filtrados()

        for item in itens[:LIMITE_LINHAS]:
            if item.excluir:
                situacao = "Será excluído"
                marca = "excluir"
            else:
                situacao = f"Preservado · {item.motivo}"
                marca = "preservar"
            self.arvore.insert(
                "",
                "end",
                values=(
                    config.CATEGORIAS.get(item.categoria, item.categoria),
                    self._caminho_curto(item.caminho),
                    formatar_bytes(item.tamanho),
                    situacao,
                ),
                tags=(marca,),
            )

        if self.analise:
            excluiveis = self.analise.excluiveis()
            resumo = (
                f"{formatar_numero(len(excluiveis))} a excluir · "
                f"{formatar_bytes(self.analise.total_excluivel())} · "
                f"{formatar_numero(len(self.analise.preservados()))} preservados"
            )
            if len(itens) > LIMITE_LINHAS:
                resumo += f" · exibindo {LIMITE_LINHAS} de {formatar_numero(len(itens))}"
            self.lbl_resumo_lista.configure(text=resumo)
        else:
            self.lbl_resumo_lista.configure(text="")

    @staticmethod
    def _caminho_curto(caminho: str, limite: int = 96) -> str:
        if len(caminho) <= limite:
            return caminho
        metade = (limite - 3) // 2
        return caminho[:metade] + "..." + caminho[-metade:]

    def definir_filtro(self, chave: str) -> None:
        self.filtro = chave
        self._preencher_lista()

    # --------------------------------------------------------------- exclusões
    def mostrar_exclusoes(self) -> None:
        if not self.analise:
            return
        itens = self.analise.excluiveis()
        if not itens:
            messagebox.showinfo(
                "Nada a excluir",
                "Nenhum arquivo descartável foi encontrado na análise.",
            )
            return
        JanelaExclusoes(self, itens)

    def iniciar_limpeza(self) -> None:
        if self._ocupado or not self.analise:
            return

        excluiveis = self.analise.excluiveis()
        if not excluiveis:
            messagebox.showinfo(
                "Nada a excluir",
                "Nenhum arquivo descartável foi encontrado. Nada será apagado.",
            )
            return

        linhas: list[str] = []
        for chave in ("temp_user", "temp_local", "temp_win"):
            itens = [i for i in excluiveis if i.categoria == chave]
            if itens:
                linhas.append(
                    f"• {config.CATEGORIAS[chave]}: {formatar_numero(len(itens))} "
                    f"item(ns) · {formatar_bytes(sum(i.tamanho for i in itens))}"
                )
        if not linhas:
            linhas.append("• Nenhum item selecionado.")

        dialogo = DialogoResumo(
            self, linhas, formatar_bytes(self.analise.total_excluivel()), len(excluiveis)
        )
        if not dialogo.esperar():
            self._definir_status("Limpeza cancelada pelo usuário.")
            return

        self._ocupado = True
        self._definir_botoes()
        self.progresso.configure(mode="determinate", value=0)
        self._definir_status("Iniciando limpeza...", TEXTO)

        def tarefa(fila):
            def progresso(indice, total, caminho):
                fila.put((
                    "progresso",
                    (
                        indice / max(1, total) * 100.0,
                        f"Excluindo ({indice}/{total}): {caminho}",
                    ),
                ))
            return executar_limpeza(excluiveis, progresso)

        # Navegação é executada fora da thread da interface.
        self._rodar_em_thread(tarefa, self._concluir_limpeza)

    def _concluir_limpeza(self, resultado) -> None:
        analise_anterior = self.analise
        self.resultado = resultado
        self.progresso.configure(value=100)
        self.lbl_pct.configure(text="100%")

        # A análise fica desatualizada após a exclusão.
        self.analise = None
        for cartao in self.cartoes.values():
            cartao.limpar()
        self.arvore.delete(*self.arvore.get_children())
        self.lbl_resumo_lista.configure(text="")

        self._definir_status(
            f"Limpeza concluída: {formatar_numero(resultado.arquivos_excluidos)} "
            f"arquivo(s) excluído(s), {formatar_bytes(resultado.bytes_liberados)} "
            f"liberados. {formatar_numero(len(resultado.ignorados))} item(ns) "
            "ignorado(s) por segurança.",
            ACENTO,
        )

        self._relatorio_texto = report.gerar_relatorio(resultado, analise_anterior)
        self._definir_botoes()
        JanelaRelatorio(self, self._relatorio_texto)

    # -------------------------------------------------------------- relatório
    def mostrar_relatorio(self) -> None:
        if not self._relatorio_texto:
            return
        JanelaRelatorio(self, self._relatorio_texto)

    # ---------------------------------------------------------- administrador
    def _elevar(self) -> None:
        if processes.eh_administrador():
            messagebox.showinfo(
                "Privilégios",
                "O programa já está sendo executado como administrador.",
            )
            return
        if messagebox.askyesno(
            "Executar como administrador",
            "Alguns arquivos de %WINDIR%\\Temp exigem permissão de administrador.\n\n"
            "O programa será reaberto com privilégios elevados (o Windows pedirá "
            "confirmação). Deseja continuar?\n\n"
            "Isso não é obrigatório: sem elevação, esses arquivos apenas serão "
            "ignorados.",
        ):
            if processes.reiniciar_como_administrador():
                self.destroy()
            else:
                messagebox.showwarning(
                    "Elevação cancelada",
                    "Não foi possível reabrir como administrador. "
                    "O programa continua funcionando com as permissões atuais.",
                )

    # ------------------------------------------------------------------- erros
    def report_callback_exception(self, exc, valor, tb) -> None:
        """
        Mostra e registra erros ocorridos em callbacks da interface.

        Sem isso, uma falha em uma ação (por exemplo, ao analisar) poderia
        fechar a janela sem qualquer mensagem.
        """
        detalhes = "".join(traceback.format_exception(exc, valor, tb))
        caminho = registrar_erro("Erro na interface", detalhes)
        try:
            self._encerrar_operacao()
        except tk.TclError:
            pass
        curso = ""
        if caminho:
            curso = f"\n\nDetalhes técnicos salvos em:\n{caminho}"
        try:
            messagebox.showerror(
                "Erro inesperado",
                "Ocorreu um erro e a operação foi interrompida. "
                "Nenhuma exclusão adicional foi feita.\n\n"
                f"{valor}{curso}",
            )
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ fechar
    def _ao_fechar(self) -> None:
        if self._ocupado:
            if not messagebox.askyesno(
                "Operação em andamento",
                "Existe uma operação em andamento. Deseja realmente fechar?",
            ):
                return
        self.destroy()
