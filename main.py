# -*- coding: utf-8 -*-
"""
Limpeza Segura de Temporários — ponto de entrada.

Execute com `python main.py` ou gere um executável com `build.bat`.
O programa não acessa a internet e não envia nenhum dado do usuário.
"""

from __future__ import annotations

import sys
import threading
import traceback


def _habilitar_dpi() -> None:
    """Melhora a nitidez da interface em telas com escala alta."""
    if not sys.platform.startswith("win"):
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def _instalar_captura_de_erros() -> None:
    """
    Registra erros em arquivo em vez de deixar o programa fechar em silêncio.

    Em executáveis sem console, uma falha não tratada poderia encerrar a janela
    sem nenhuma explicação; aqui a falha fica salva em erros.log.
    """
    from app.utils import registrar_erro

    def ao_erro_python(tipo, valor, tb):
        detalhes = "".join(traceback.format_exception(tipo, valor, tb))
        registrar_erro("Erro não tratado", detalhes)

    def ao_erro_thread(args):
        detalhes = "".join(
            traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)
        )
        registrar_erro(f"Erro na thread {args.thread.name}", detalhes)

    sys.excepthook = ao_erro_python
    threading.excepthook = ao_erro_thread


def main() -> int:
    _habilitar_dpi()
    try:
        _instalar_captura_de_erros()
        from app.ui import Aplicativo

        aplicativo = Aplicativo()
        aplicativo.mainloop()
        return 0
    except Exception:  # exibe o erro em vez de fechar silenciosamente
        detalhes = traceback.format_exc()
        try:
            from app.utils import registrar_erro

            registrar_erro("Erro ao iniciar", detalhes)
        except Exception:
            pass
        try:
            import tkinter.messagebox as caixa

            caixa.showerror(
                "Erro ao iniciar",
                "Não foi possível abrir o programa.\n\n" + detalhes,
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
