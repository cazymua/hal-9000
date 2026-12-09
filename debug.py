import sys
import os
import subprocess
from pathlib import Path

def main():
    report = []
    report.append("=== DIAGNOSTIC HAL 9000 AVANCE ===")
    report.append(f"Version Python : {sys.version}")
    
    report.append("\n--- Bibliotheques ---")
    try:
        pip_freeze = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True)
        report.append(pip_freeze.strip())
    except Exception as e:
        report.append(f"Erreur packages : {e}")

    report.append("\n--- Base de donnees ---")
    if Path("hal_memory.db").exists():
        report.append("hal_memory.db trouvee.")
    else:
        report.append("hal_memory.db MANQUANTE.")

    report.append("\n--- Whisper ---")
    try:
        from faster_whisper import WhisperModel
        report.append("Import faster_whisper : OK")
    except Exception as e:
        report.append(f"Erreur faster_whisper : {e}")

    with open("debug_report.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(report))
    print("Rapport genere : debug_report.txt")

if __name__ == "__main__":
    main()