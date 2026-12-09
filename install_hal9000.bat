@echo off
setlocal enabledelayedexpansion
title HAL 9000 - Installation Complete
color 0C

echo ==================================================
echo   HAL 9000 - SYSTEME D'INSTALLATION AVANCE
echo ==================================================
echo.

REM --- 1. Verification de Python ---
py --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERREUR] Python introuvable. Installe Python 3.10+ depuis python.org
    pause & exit /b 1
)
echo [OK] Python detecte.

REM --- 2. Environnement virtuel ---
if not exist "venv\Scripts\python.exe" (
    echo [INFO] Creation du venv...
    py -m venv venv
)
call venv\Scripts\activate.bat

REM --- 3. Installation des bibliotheques ---
echo [INFO] Installation des bibliotheques... (Patience)
python -m pip install --upgrade pip --quiet
python -m pip install --quiet fastapi "uvicorn[standard]" openai faster-whisper edge-tts piper-tts pyttsx3 python-multipart numpy sounddevice
echo [INFO] Correction de la compatibilite audio (PyAV)...
python -m pip install --quiet "av<19"
echo [OK] Bibliotheques installees.

REM --- 4. Telechargement du modele Whisper ---
echo [INFO] Verification du modele Whisper (ASR Local)...
python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
echo [OK] Whisper pret.

REM --- 5. Telechargement de la voix Piper ---
if not exist "piper_voices\fr_FR-siwis-medium.onnx" (
    echo [INFO] Telechargement de la voix locale Piper...
    python -m piper.download_voices fr_FR-siwis-medium --data-dir piper_voices
)
echo [OK] Voix Piper prete.

REM --- 6. Fichiers de configuration ---
if not exist "api_keys.txt" (
    (
        echo # Ajoute tes cles API Agnes AI ici, une par ligne.
    ) > api_keys.txt
    echo [ATTENTION] api_keys.txt cree. Ajoute tes cles !
)

if not exist "config.json" (
    (
        echo {"fast_prompt": "Tu es HAL 9000. Reponds de maniere concise et logique.", "voice": "fr-FR-DeniseNeural"}
    ) > config.json
)

REM --- 7. Generation du rapport de Debug ---
echo [INFO] Generation du rapport de diagnostic...
python debug.py >nul 2>&1

REM --- 8. Lancement du serveur ---
echo.
echo ==================================================
echo   LANCEMENT DU SERVEUR HAL 9000
echo ==================================================
start "HAL9000_Server" cmd /k "call venv\Scripts\activate.bat && python server.py"

echo [INFO] Attente du demarrage (5 sec)...
timeout /t 5 /nobreak >nul

REM --- 9. Ouverture de Chrome ---
set "CHROME_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not exist "!CHROME_PATH!" set "CHROME_PATH=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"

if exist "!CHROME_PATH!" (
    start "" "!CHROME_PATH!" "http://localhost:8000"
) else (
    start "" "http://localhost:8000"
)

echo.
echo ==================================================
echo   HAL 9000 EST PRET
echo ==================================================
pause