@echo off
REM ==========================================================================
REM  Gera dist\LimpezaSeguraTemporarios.exe (arquivo unico, sem janela de console).
REM  Requer Python 3.10+ instalado com Tkinter (incluido no instalador oficial).
REM ==========================================================================
setlocal
cd /d "%~dp0"

echo [1/3] Verificando o Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERRO: Python nao encontrado no PATH. Instale em https://python.org
    pause
    exit /b 1
)

echo [2/3] Verificando o PyInstaller...
python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo      Instalando PyInstaller ^(somente para compilar^)...
    python -m pip install --disable-pip-version-check pyinstaller
    if errorlevel 1 (
        echo ERRO: nao foi possivel instalar o PyInstaller.
        pause
        exit /b 1
    )
)

echo [3/3] Compilando...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name LimpezaSeguraTemporarios main.py
if errorlevel 1 (
    echo ERRO: a compilacao falhou.
    pause
    exit /b 1
)

echo.
echo Concluido: dist\LimpezaSeguraTemporarios.exe
pause
endlocal
