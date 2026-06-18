@echo off
REM Inicializa o ambiente e abre o app Streamlit.
setlocal

cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python nao encontrado. Instale do site oficial:
    echo   https://www.python.org/downloads/windows/
    echo Marque "Add python.exe to PATH" durante a instalacao.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [setup] Criando ambiente virtual...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo [setup] Instalando dependencias...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt

echo [run] Abrindo Streamlit em http://localhost:8501 ...
streamlit run app.py

endlocal
