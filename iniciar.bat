@echo off
chcp 65001 >nul
setlocal
title Analisador de Faturamento CT-e / MDF-e
cd /d "%~dp0"

set PORTA=8765
set URL=http://127.0.0.1:%PORTA%
set PY=backend\.venv\Scripts\python.exe

echo.
echo  Analisador de Faturamento CT-e / MDF-e
echo  ======================================
echo.

rem Já está aberto? Só abre o navegador.
curl.exe -s -o nul "%URL%/api/opcoes" && (
    echo  O sistema já está rodando. Abrindo o navegador...
    start "" "%URL%"
    "%SystemRoot%\System32\timeout.exe" /t 3 >nul
    exit /b 0
)

rem ---------- Python (servidor) ----------
if not exist "%PY%" (
    echo  [1/3] Primeira execução: preparando o Python...
    where py >nul 2>nul && (py -3 -m venv backend\.venv) || (python -m venv backend\.venv)
    if not exist "%PY%" (
        echo.
        echo  ERRO: Python não encontrado. Instale o Python 3.11 ou mais novo em https://www.python.org/downloads/
        echo  marcando a opção "Add python.exe to PATH", e rode este arquivo de novo.
        pause
        exit /b 1
    )
    "%PY%" -m pip install --disable-pip-version-check -q -r backend\requirements.txt || goto :erro_instalar
) else (
    "%PY%" -c "import fastapi, uvicorn, sqlalchemy, lxml, openpyxl, multipart" 2>nul || (
        echo  [1/3] Instalando dependências do servidor...
        "%PY%" -m pip install --disable-pip-version-check -q -r backend\requirements.txt || goto :erro_instalar
    )
)

rem ---------- Telas (compiladas só quando houver mudança) ----------
"%PY%" -c "import pathlib,sys; d=pathlib.Path('frontend/dist/index.html'); fs=[p for p in pathlib.Path('frontend').glob('*') if p.is_file()]+list(pathlib.Path('frontend/src').rglob('*')); sys.exit(0 if d.exists() and d.stat().st_mtime>=max(p.stat().st_mtime for p in fs) else 1)"
if errorlevel 1 (
    where npm >nul 2>nul || (
        echo.
        echo  ERRO: Node.js não encontrado. Instale a versão LTS em https://nodejs.org e rode este arquivo de novo.
        pause
        exit /b 1
    )
    if not exist "frontend\node_modules" (
        echo  [2/3] Instalando dependências das telas, só na primeira vez...
        call npm --prefix frontend install --no-audit --no-fund --loglevel=error || goto :erro_instalar
    )
    echo  [2/3] Preparando as telas...
    call npm --prefix frontend run build --silent || goto :erro_instalar
)

rem ---------- Inicia ----------
echo  [3/3] Iniciando em %URL%
echo.
echo  Deixe esta janela aberta enquanto usa o sistema. Para encerrar, feche a janela ou aperte Ctrl+C.
echo.
start "" /b powershell -NoProfile -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing '%URL%/api/opcoes' -TimeoutSec 1 | Out-Null; Start-Process '%URL%'; break}catch{Start-Sleep -Milliseconds 500}}"
"%PY%" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port %PORTA% --log-level warning
echo.
echo  O sistema foi encerrado.
pause
exit /b 0

:erro_instalar
echo.
echo  ERRO ao instalar ou preparar o sistema. Confira a mensagem acima (sem internet?) e tente de novo.
pause
exit /b 1
