@echo off
REM Sobe o servico WhatsApp <-> Gmail em http://localhost:8000
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements-whatsapp.txt

if not exist ".env" (
    echo.
    echo AVISO: .env nao encontrado. Copie .env.example para .env e preencha.
    echo.
)

python -m uvicorn whatsapp.webhook:app --host 0.0.0.0 --port 8000 --reload
endlocal
