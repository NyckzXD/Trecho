@echo off
chcp 65001 >nul
setlocal
title Trecho - faturamento CT-e / MDF-e
cd /d "%~dp0"

set PORTA=8765
set URL=http://127.0.0.1:%PORTA%
set PY=backend\.venv\Scripts\python.exe

rem Cores da marca no console (Laranja Trecho #FF5A1F). Precisa do Windows 10 ou mais novo.
for /f %%e in ('echo prompt $E^| cmd') do set "ESC=%%e"
set "LARANJA=%ESC%[1;38;2;255;90;31m"
set "FORTE=%ESC%[1;97m"
set "MUDO=%ESC%[90m"
set "ERRO=%ESC%[1;91m"
set "FIM=%ESC%[0m"

echo.
echo    %LARANJA%///%FIM% %FORTE%trecho%FIM%
echo    %MUDO%faturamento da frota a partir de CT-e e MDF-e%FIM%
echo.

rem Já está aberto? Só abre o navegador.
curl.exe -s -f -o nul "%URL%/api/saude" && (
    echo  O sistema já está rodando. Abrindo o navegador...
    start "" "%URL%"
    "%SystemRoot%\System32\timeout.exe" /t 3 >nul
    exit /b 0
)

rem ---------- Python (servidor) ----------
if not exist "%PY%" (
    echo  %LARANJA%[1/3]%FIM% Primeira execução: preparando o Python...
    where py >nul 2>nul && (py -3 -m venv backend\.venv) || (python -m venv backend\.venv)
    if not exist "%PY%" (
        echo.
        echo  %ERRO%ERRO:%FIM% Python não encontrado. Instale o Python 3.11 ou mais novo em https://www.python.org/downloads/
        echo  marcando a opção "Add python.exe to PATH", e rode este arquivo de novo.
        pause
        exit /b 1
    )
    "%PY%" -m pip install --disable-pip-version-check -q -r backend\requirements.txt || goto :erro_instalar
) else (
    "%PY%" -c "import fastapi, uvicorn, sqlalchemy, lxml, openpyxl, multipart" 2>nul || (
        echo  %LARANJA%[1/3]%FIM% Instalando dependências do servidor...
        "%PY%" -m pip install --disable-pip-version-check -q -r backend\requirements.txt || goto :erro_instalar
    )
)

rem ---------- Telas (compiladas só quando houver mudança em frontend, src ou public) ----------
"%PY%" -c "import pathlib,sys; d=pathlib.Path('frontend/dist/index.html'); fs=[p for p in pathlib.Path('frontend').glob('*') if p.is_file()]+list(pathlib.Path('frontend/src').rglob('*'))+list(pathlib.Path('frontend/public').rglob('*')); sys.exit(0 if d.exists() and d.stat().st_mtime>=max(p.stat().st_mtime for p in fs) else 1)"
if errorlevel 1 (
    where npm >nul 2>nul || (
        echo.
        echo  %ERRO%ERRO:%FIM% Node.js não encontrado. Instale a versão LTS em https://nodejs.org e rode este arquivo de novo.
        pause
        exit /b 1
    )
    if not exist "frontend\node_modules" (
        echo  %LARANJA%[2/3]%FIM% Instalando dependências das telas, só na primeira vez...
        call npm --prefix frontend install --no-audit --no-fund --loglevel=error || goto :erro_instalar
    )
    echo  %LARANJA%[2/3]%FIM% Preparando as telas...
    call npm --prefix frontend run build --silent || goto :erro_instalar
)

rem ---------- Primeiro acesso: sem nenhum usuário, ninguém entra. Cria o primeiro aqui. ----------
set "PYTHONPATH=%~dp0backend"
"%PY%" -m app.usuarios existe || (
    echo.
    echo  %LARANJA%Primeiro acesso.%FIM% Crie o usuário que vai entrar no Trecho.
    echo  %MUDO%Para cadastrar mais pessoas depois, na pasta backend: .venv\Scripts\python -m app.usuarios criar%FIM%
    echo.
    "%PY%" -m app.usuarios criar || goto :erro_usuario
    echo.
)

rem ---------- Inicia ----------
echo  %LARANJA%[3/3]%FIM% Iniciando em %FORTE%%URL%%FIM%
echo.
echo  %MUDO%Deixe esta janela aberta enquanto usa o sistema. Para encerrar, feche a janela ou aperte Ctrl+C.%FIM%
echo.
start "" /b powershell -NoProfile -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing '%URL%/api/saude' -TimeoutSec 1 | Out-Null; Start-Process '%URL%'; break}catch{Start-Sleep -Milliseconds 500}}"
"%PY%" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port %PORTA% --log-level warning
echo.
echo  O sistema foi encerrado.
pause
exit /b 0

:erro_usuario
echo.
echo  %ERRO%ERRO%FIM%: o usuário não foi criado. Rode este arquivo de novo para tentar outra vez.
pause
exit /b 1

:erro_instalar
echo.
echo  %ERRO%ERRO%FIM% ao instalar ou preparar o sistema. Confira a mensagem acima (sem internet?) e tente de novo.
pause
exit /b 1
