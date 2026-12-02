# Limpeza Segura de Temporários

Ferramenta para Windows 10/11 que remove **apenas arquivos temporários** — nada
de CapCut, nada de Lixeira, nada de programas instalados.

> Regra do programa: **em caso de dúvida, o arquivo é preservado.**

## O que ele limpa

Somente o conteúdo das pastas temporárias do Windows:

| Local | Caminho |
|---|---|
| Temporários do usuário | `%TEMP%` |
| Temporários do Windows | `%WINDIR%\Temp` (administrador recomendado) |

Se `%TEMP%` e `%LOCALAPPDATA%\Temp` forem a mesma pasta, ela aparece uma única vez.

## O que ele NUNCA apaga

- Documentos, planilhas, apresentações, PDFs, `.txt`, `.csv`, `.rtf`, `.md`.
- Bancos de dados (`.db`, `.sqlite`, `.accdb`, …), configurações (`.ini`, `.cfg`,
  `.reg`, `.toml`, …) e credenciais (`.pem`, `.key`, `.pfx`, …).
- Instaladores e cópias de segurança (`.msi`, `.bak`, `.old`).
- Mídias grandes (100 MB ou mais): podem ser arquivos pessoais em edição.
- Qualquer arquivo modificado nos últimos 10 minutos.
- Qualquer arquivo em uso por outro programa (abertura exclusiva é testada).
- Pastas com nome de conteúdo do usuário (`Documentos`, `backup`, `config`,
  `projetos`, `meus_documentos`, …), inclusive dentro de subpastas temporárias.
- Atalhos, links simbólicos e junções — nunca são seguidos nem apagados.
- As próprias pastas temporárias, `C:\`, `C:\Windows`, `System32` e afins.

O programa também **não** altera permissões, não muda variáveis de ambiente, não
usa curingas, não força a exclusão de arquivos em uso, não acessa a internet e
não roda nada em segundo plano.

## Como usar

1. Abra `dist\LimpezaSeguraTemporarios.exe`.
2. Clique em **Analisar arquivos** (somente leitura).
3. Confira os cartões, a lista e, se quiser, **Revisar exclusões**.
4. Clique em **Iniciar limpeza** e confirme.
5. O relatório final abre automaticamente (com opção de copiar).

Sem privilégios de administrador, os arquivos de `%WINDIR%\Temp` que exigem
permissão apenas aparecem como ignorados no relatório. O botão **Executar como
administrador** reabre o programa elevado (opcional).

## Gerar o executável

```bat
build.bat
```

Ou manualmente:

```bat
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name LimpezaSeguraTemporarios main.py
```

Requisitos: Python 3.10+ com Tkinter (já incluído no instalador oficial do
Python) e PyInstaller apenas para compilar. O `.exe` não precisa de Python
instalado.

## Testes

```bat
python testes\verificacao.py
```

Os testes rodam em uma pasta temporária isolada (nunca nas pastas reais do
usuário) e verificam as regras de proteção, a limpeza e o relatório.

## Solução de problemas

- **O programa fechou sozinho?** Erros inesperados são gravados em
  `%LOCALAPPDATA%\LimpezaSeguraTemporarios\erros.log` e exibidos em uma caixa de
  mensagem.
- **Muitos arquivos ignorados em `%WINDIR%\Temp`:** execute como administrador.
- **Pouco espaço liberado:** é normal. Temporários realmente livres são poucos;
  arquivos em uso e recentes são preservados de propósito.

## Estrutura

```
main.py              ponto de entrada
app/config.py        caminhos autorizados e listas de proteção
app/utils.py         caminhos longos, links, teste de arquivo em uso
app/safety.py        validação obrigatória antes de cada exclusão
app/scanner.py       análise (somente leitura) e execução da limpeza
app/report.py        relatório final em texto
app/processes.py     verificação de privilégios (não encerra programas)
app/ui.py            interface Tkinter
testes/verificacao.py  testes automatizados em sandbox
```
