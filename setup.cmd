@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>&1 || (echo Install Git for Windows first. & exit /b 1)
where ollama >nul 2>&1 || (echo Install Ollama from https://ollama.com/download/windows then reopen CMD. & exit /b 1)
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || py -3.11 -m venv .venv || python -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -m pip install --upgrade pip || exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
ollama pull qwen3:4b-instruct || exit /b 1
ollama pull nomic-embed-text || exit /b 1
if not exist data mkdir data
if not exist data\mkdocs\docs\user-guide git clone --depth 1 https://github.com/mkdocs/mkdocs.git data\mkdocs || exit /b 1
.venv\Scripts\python.exe -m pytest -q || exit /b 1
.venv\Scripts\python.exe -m mkdocs_agent.index || exit /b 1
 echo Setup complete. Run evaluate.cmd or run_app.cmd.
