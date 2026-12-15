import os
import time
import uuid
import asyncio
import tempfile
import traceback
import json
import sqlite3
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import AsyncOpenAI

# Import des 4 plugins Agnes (météo, recherche web, PDF RAG, domotique)
try:
    from hal9000_agnes_plugin import TOOLS, execute_tool
    PLUGINS_OK = True
except Exception as e:
    print(f"[ATTENTION] Plugins non chargés : {e}")
    TOOLS = []
    async def execute_tool(name, args):
        return f"Plugin indisponible : {name}"
    PLUGINS_OK = False

# ============================================================
# CONFIGURATION
# ============================================================
API_BASE_URL = os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1")
PRIMARY_MODEL = os.getenv("AGNES_MODEL", "agnes-3.0-pro")
FALLBACK_MODEL = "agnes-2.5-flash"
RPM_PAR_CLE = 10
MAX_TOKENS = 8192

AUDIO_DIR = Path("audio_out")
AUDIO_DIR.mkdir(exist_ok=True)
CONFIG_FILE = Path("config.json")
DB_FILE = Path("hal_memory.db")

# ============================================================
# BASE DE DONNEES (MEMOIRE SECTORIELLE)
# ============================================================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS interactions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                  user_text TEXT, ai_response TEXT, category TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS profile
                 (id INTEGER PRIMARY KEY CHECK (id = 1),
                  summary TEXT)''')
    c.execute("INSERT OR IGNORE INTO profile (id, summary) VALUES (1, 'L utilisateur est un etudiant africain, interesse par la philosophie, la geopolitique et la technologie.')")
    conn.commit()
    conn.close()

init_db()

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

# ============================================================
# GESTION DES CLES API
# ============================================================
class KeyPool:
    def __init__(self, keys: List[str]):
        unique_keys = list(set(keys))
        self.keys = unique_keys
        self.last_used = {k: 0.0 for k in unique_keys}
        self.cooldown = {k: 0.0 for k in unique_keys}
        self.lock = asyncio.Lock()
        self.interval = 60.0 / RPM_PAR_CLE

    async def get(self) -> str:
        async with self.lock:
            while True:
                now = time.monotonic()
                ready = [k for k in self.keys if now - self.last_used[k] >= self.interval and now > self.cooldown[k]]
                if ready:
                    key = min(ready, key=lambda k: self.last_used[k])
                    self.last_used[key] = now
                    return key
                await asyncio.sleep(0.5)

    def mark_429(self, key: str):
        self.cooldown[key] = time.monotonic() + 60.0
        print(f"[ALERTE] Cle {key[:6]}... bloquee 60s")

def load_keys() -> List[str]:
    # Charge .env (pour OPENWEATHER_API_KEY, HASS_*, etc.)
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    # Charge api_keys.txt
    p = Path("api_keys.txt")
    if not p.exists():
        return []

    keys = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
        else:
            keys.append(line)
    return keys

def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {"fast_prompt": "Tu es HAL 9000.", "voice": "fr-FR-DeniseNeural"}
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

def save_config(cfg: dict):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
def save_config(cfg: dict):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")

# ============================================================
# RÈGLE D'OUTILS (injectée dans tous les prompts)
# ============================================================
TOOL_RULE = (
    "\n\n[OUTILS DISPONIBLES]\n"
    "RÈGLE ABSOLUE : tu ne réponds JAMAIS « je n'ai pas accès ». "
    "Tu disposes de 5 outils : plugin_meteo(city), plugin_recherche_web(query), "
    "plugin_pdf_rag(question), plugin_plan_rag(question), plugin_domotique(action, entity_id). "
    "Dès qu'une question concerne la météo, l'actualité, un document PDF, un plan/dessin, ou la domotique, "
    "tu DOIS appeler l'outil correspondant.\n"
    "Pour les questions sur les plans d'architecture/ingénierie (surfaces, dimensions, annotations), "
    "utilise plugin_plan_rag.\n"
)

# ============================================================
# MOTEUR LLM & MEMOIRE (avec tool calling)
# ============================================================
async def call_llm(system_prompt: str, user_text: str, pool: KeyPool, max_tokens=MAX_TOKENS) -> str:
    max_retries = 4
    last_error = ""
    for attempt in range(max_retries):
        key = await pool.get()
        model_to_use = PRIMARY_MODEL if attempt < 2 else FALLBACK_MODEL

        try:
            client = AsyncOpenAI(api_key=key, base_url=API_BASE_URL, timeout=60.0)
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
            ]

            # Boucle tool calling : Agnes peut appeler un ou plusieurs plugins
            while True:
                resp = await client.chat.completions.create(
                    model=model_to_use,
                    messages=messages,
                    temperature=0.7,
                    max_tokens=max_tokens,
                    tools=TOOLS if TOOLS else None,
                    tool_choice="auto" if TOOLS else None,
                )
                msg = resp.choices[0].message

                if not msg.tool_calls:
                    return (msg.content or "").strip()

                # Agnes a demandé un outil : on l'exécute et on renvoie le résultat
                messages.append(msg)
                for tc in msg.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    print(f"[PLUGIN] {tc.function.name}({args})")
                    result = await execute_tool(tc.function.name, args)
                    print(f"[PLUGIN] -> {result[:120]}")
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })

        except Exception as e:
            last_error = str(e)
            print(f"[API ERREUR {model_to_use}] {last_error}")
            if "429" in last_error or "rate limit" in last_error.lower():
                pool.mark_429(key)
            elif "404" in last_error or "400" in last_error:
                continue
            else:
                raise Exception(f"Erreur API : {last_error}")
    raise Exception(f"Echec API. Derniere erreur : {last_error}")

async def background_learning(user_text: str, ai_response: str, pool: KeyPool):
    """Tâche de fond : l'IA s'analyse et met à jour son profil utilisateur."""
    print("[MEMOIRE] Analyse de l'interaction en arriere-plan...")
    try:
        conn = get_db_connection()
        profile = conn.execute("SELECT summary FROM profile WHERE id=1").fetchone()["summary"]

        analysis_prompt = "Tu es un agent d'apprentissage. Analyse l'échange et mets à jour le profil de l'utilisateur. Sois concis. Ne renvoie que le nouveau résumé."
        text_to_analyze = f"Profil actuel: {profile}\n\nQuestion: {user_text}\nRéponse: {ai_response}\n\nNouveau profil mis à jour:"

        # On n'envoie PAS les tools ici pour éviter qu'Agnes appelle la météo
        # pendant l'analyse de profil.
        key = await pool.get()
        client = AsyncOpenAI(api_key=key, base_url=API_BASE_URL, timeout=60.0)
        r = await client.chat.completions.create(
            model=FALLBACK_MODEL,
            messages=[{"role": "system", "content": analysis_prompt},
                      {"role": "user", "content": text_to_analyze}],
            max_tokens=500,
        )
        new_profile = (r.choices[0].message.content or "").strip()

        conn.execute("UPDATE profile SET summary=? WHERE id=1", (new_profile,))

        key2 = await pool.get()
        client2 = AsyncOpenAI(api_key=key2, base_url=API_BASE_URL, timeout=60.0)
        cat_prompt = "Donne un seul mot pour catégoriser cette demande (ex: Philosophie, Geopolitique, Code, Perso)."
        r2 = await client2.chat.completions.create(
            model=FALLBACK_MODEL,
            messages=[{"role": "system", "content": cat_prompt},
                      {"role": "user", "content": user_text}],
            max_tokens=10,
        )
        category = (r2.choices[0].message.content or "Perso").strip()

        conn.execute("INSERT INTO interactions (user_text, ai_response, category) VALUES (?, ?, ?)",
                     (user_text, ai_response, category))
        conn.commit()
        conn.close()
        print(f"[MEMOIRE] Profil mis a jour. Categorie : {category}")
    except Exception as e:
        print(f"[MEMOIRE ERREUR] {e}")

# ============================================================
# MODES DE FONCTIONNEMENT
# ============================================================
async def mode_fast(user_text: str, pool: KeyPool) -> str:
    cfg = load_config()
    conn = get_db_connection()
    profile = conn.execute("SELECT summary FROM profile WHERE id=1").fetchone()["summary"]
    conn.close()
    enriched_prompt = f"{cfg.get('fast_prompt')}\n\n[MEMOIRE DE L'UTILISATEUR]\n{profile}{TOOL_RULE}"
    return await call_llm(enriched_prompt, user_text, pool)

async def mode_deep(user_text: str, pool: KeyPool) -> str:
    print("[MODE PROFOND] Lancement des agents...")
    plan = await call_llm("Tu es le coordinateur. Analyse et planifie la réponse.", user_text, pool)
    test = await call_llm("Tu es le testeur. Critique le plan.", f"Plan: {plan}", pool)
    final = await call_llm("Tu es HAL 9000. Formule la réponse finale.", f"Plan: {plan}\nCritique: {test}", pool)
    return final

# ============================================================
# ASR & TTS
# ============================================================
_whisper = None
def get_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel("small", device="cpu", compute_type="int8")
    return _whisper

def _transcribe_sync(webm_bytes: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
        f.write(webm_bytes)
        path = f.name
    try:
        segments, _ = get_whisper().transcribe(path, language="fr", vad_filter=True, beam_size=1)
        return " ".join(seg.text for seg in segments).strip()
    finally:
        try: os.unlink(path)
        except: pass

async def synthesize_voice(text: str) -> Optional[Path]:
    out = AUDIO_DIR / f"hal_{uuid.uuid4().hex}.mp3"
    voice = load_config().get("voice", "fr-FR-DeniseNeural")
    try:
        import edge_tts
        communicate = edge_tts.Communicate(text, voice=voice)
        await communicate.save(str(out))
        return out
    except Exception as e:
        print(f"[TTS ERREUR] {e}")
        return None

# ============================================================
# SERVEUR FASTAPI
# ============================================================
app = FastAPI(title="HAL 9000")
app.mount("/audio", StaticFiles(directory=str(AUDIO_DIR)), name="audio")
POOL = KeyPool(load_keys())

HTML = """
<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>HAL 9000</title>
<style>
  body { margin:0; background:#050505; color:#e0e0e0; font-family:monospace; display:flex; flex-direction:column; align-items:center; min-height:100vh; padding:20px; }
  h1 { color:#ff2020; letter-spacing:8px; text-shadow:0 0 20px #ff0000; margin-bottom: 5px;}
  .eye { width:100px; height:100px; border-radius:50%; background:radial-gradient(circle, #ff3030 0%, #a00000 60%, #300000 100%); box-shadow:0 0 60px #ff0000; margin:10px auto; transition:all .3s; }
  .eye.active { animation:pulse 1s infinite; }
  @keyframes pulse { 0%,100%{box-shadow:0 0 60px #ff0000;} 50%{box-shadow:0 0 120px #ff0000;} }
  .controls { display: flex; gap: 20px; align-items: center; margin: 10px; }
  select { background:#111; color:#fff; padding:10px; border:1px solid #444; border-radius:4px; font-family:monospace; }
  button.main-btn { background:#200; color:#ff4040; border:1px solid #ff2020; padding:15px 40px; font-size:18px; cursor:pointer; border-radius:4px; letter-spacing:3px; transition:all 0.2s;}
  button.main-btn:hover { background:#400; box-shadow:0 0 20px #ff0000; }
  button.main-btn:disabled { opacity:.3; cursor:wait; }
  button.main-btn.recording { background:#ff2020; color:#000; animation: pulse 1s infinite; }
  .admin-btn { position: absolute; top: 20px; right: 20px; background:none; border:none; color:#555; font-size:24px; cursor:pointer; }
  .admin-btn:hover { color:#ff2020; }
  #status { margin:10px; color:#aaa; font-size: 16px; font-weight: bold; }
  #output { max-width:800px; margin-top:10px; padding:15px; background:#0a0a0a; border-left:3px solid #ff2020; white-space:pre-wrap; line-height:1.6; text-align:left; color: #ffaaaa; width: 100%; }
  #transcript { color:#666; font-style:italic; margin-top:10px; }
  
  #modal { display:none; position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.95); z-index:10; justify-content:center; align-items:center; overflow-y:auto; }
  .modal-content { background:#111; padding:20px; border:1px solid #ff2020; border-radius:8px; width:90%; max-width:900px; margin: 20px; }
  .tabs { display:flex; border-bottom:1px solid #333; margin-bottom:15px; }
  .tab-btn { background:none; border:none; color:#888; padding:10px 20px; cursor:pointer; font-family:monospace; font-size:14px; border-bottom:2px solid transparent; }
  .tab-btn.active { color:#ff2020; border-bottom:2px solid #ff2020; }
  .tab-content { display:none; }
  .tab-content.active { display:block; }
  textarea { width:100%; height:100px; background:#000; color:#0f0; border:1px solid #444; padding:10px; font-family:monospace; margin-bottom:10px; resize:vertical; }
  .modal-content button { background:#ff2020; color:#000; border:none; padding:10px 20px; cursor:pointer; font-weight:bold; border-radius:4px; }
  .modal-content button.secondary { background:#444; color:#fff; }
  .lab-result { background: #000; padding: 10px; border: 1px solid #333; color: #fff; margin-bottom: 10px; min-height: 50px; white-space: pre-wrap;}
  input[type="text"] { width:100%; padding:10px; margin-bottom:10px; background:#000; color:#fff; border:1px solid #444; }
</style></head><body>

  <button class="admin-btn" onclick="openAdmin()">⚙️ Admin</button>
  <h1>HAL 9000</h1>
  <div class="eye" id="eye"></div>
  
  <div class="controls">
    <select id="mode">
      <option value="fast">⚡ Conscience Rapide</option>
      <option value="deep">🧠 Multi-Agent (Profond)</option>
    </select>
    <button id="btn" class="main-btn" onclick="toggleRecord()">PARLER</button>
  </div>

  <div id="status">Prêt.</div>
  <div id="transcript"></div>
  <div id="output"></div>
  <audio id="player" controls style="display:none; margin-top:10px; width:100%; max-width:800px;"></audio>

  <div id="modal">
    <div class="modal-content">
      <h2>HAL 9000 - Système de Contrôle</h2>
      
      <div class="tabs">
        <button class="tab-btn active" onclick="showTab('tab-perso')">Personnalité</button>
        <button class="tab-btn" onclick="showTab('tab-voice')">Voix</button>
        <button class="tab-btn" onclick="showTab('tab-memory')">Mémoire</button>
        <button class="tab-btn" onclick="showTab('tab-lab')">Prompt Lab</button>
        <button class="tab-btn" onclick="showTab('tab-plugins')">Plugins</button>
      </div>

      <div id="tab-perso" class="tab-content active">
        <label style="color:#aaa;">Prompt Système (Mode Rapide) :</label>
        <textarea id="adminPrompt" style="height:200px;"></textarea>
        <button onclick="savePrompt()">Enregistrer le prompt</button>
      </div>

      <div id="tab-voice" class="tab-content">
        <label style="color:#aaa;">Choisir la voix (Edge-TTS) :</label>
        <select id="voiceSelect" style="width:100%; margin-bottom:15px; padding:10px; background:#000; color:#fff; border:1px solid #444;">
          <option value="fr-FR-DeniseNeural">Denise (Femme, Douce)</option>
          <option value="fr-FR-HenriNeural">Henri (Homme, Grave)</option>
          <option value="fr-FR-EloiseNeural">Eloise (Femme, Jeune)</option>
          <option value="fr-FR-RemyMultilingualNeural">Remy (Homme, Multilingue)</option>
          <option value="fr-CA-SylvieNeural">Sylvie (Femme, Québec)</option>
          <option value="fr-CA-AntoineNeural">Antoine (Homme, Québec)</option>
        </select>
        <button onclick="saveVoice()">Enregistrer la voix</button>
      </div>

      <div id="tab-memory" class="tab-content">
        <label style="color:#aaa;">Profil appris par l'IA (Modifiable) :</label>
        <textarea id="memoryProfile" style="height:150px;"></textarea>
        <button onclick="saveMemory()">Sauvegarder la mémoire</button>
        <p style="color:#666; font-size:12px; margin-top:10px;">HAL met à jour cette mémoire en arrière-plan à chaque conversation.</p>
      </div>

      <div id="tab-lab" class="tab-content">
        <label style="color:#aaa;">1. Pose une question de test :</label>
        <input type="text" id="testQuestion" placeholder="Ex: quel temps fait-il à Paris ?">
        <button onclick="testPrompt()">Tester le prompt</button>
        
        <div id="testResultBox" style="display:none; margin-top:15px;">
          <label style="color:#aaa;">Réponse de l'IA :</label>
          <div class="lab-result" id="testResult"></div>
          
          <label style="color:#aaa;">2. Critique cette réponse (l'IA va réécrire son prompt) :</label>
          <textarea id="testFeedback" placeholder="Ex: C'est trop neutre, je veux du cynisme..."></textarea>
          <button onclick="improvePrompt()" style="background:#ffaa00;">Auto-Améliorer le Prompt</button>
          <div id="improveStatus" style="color:#ffaa00; font-size:12px; margin-top:5px;"></div>
        </div>
      </div>

      <div id="tab-plugins" class="tab-content">
        <h3 style="color:#ff2020;">Plugins actifs</h3>
        <div style="background:#000; padding:20px; border:1px solid #444; color:#0f0; font-family:monospace;">
          <p>✅ plugin_meteo(city) — météo OpenWeatherMap</p>
          <p>✅ plugin_recherche_web(query) — DuckDuckGo</p>
          <p>✅ plugin_pdf_rag(question) — PDF locaux (dossier documents_pdf/)</p>
          <p>✅ plugin_domotique(action, entity_id) — Home Assistant</p>
        </div>
        <p style="color:#666; font-size:12px;">Les plugins sont chargés depuis hal9000_agnes_plugin.py</p>
      </div>

      <div style="margin-top:20px; text-align:right;">
        <button onclick="closeAdmin()" class="secondary">Fermer</button>
      </div>
    </div>
  </div>

<script>
let recorder, chunks, isRecording = false, workflowInterval;

function showTab(id) {
  document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  event.target.classList.add('active');
}

async function openAdmin() {
  const res = await fetch('/api/config'); const data = await res.json();
  document.getElementById('adminPrompt').value = data.fast_prompt;
  document.getElementById('voiceSelect').value = data.voice || 'fr-FR-DeniseNeural';
  
  const memRes = await fetch('/api/memory'); const memData = await memRes.json();
  document.getElementById('memoryProfile').value = memData.summary;
  
  document.getElementById('modal').style.display = 'flex';
}
function closeAdmin() { document.getElementById('modal').style.display = 'none'; }

async function savePrompt() {
  await fetch('/api/config', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({fast_prompt: document.getElementById('adminPrompt').value}) });
  alert("Prompt enregistré !");
}
async function saveVoice() {
  await fetch('/api/config', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({voice: document.getElementById('voiceSelect').value}) });
  alert("Voix enregistrée !");
}
async function saveMemory() {
  await fetch('/api/memory', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({summary: document.getElementById('memoryProfile').value}) });
  alert("Mémoire mise à jour !");
}

async function testPrompt() {
  const q = document.getElementById('testQuestion').value;
  const p = document.getElementById('adminPrompt').value;
  if(!q) return alert("Écris une question.");
  document.getElementById('testResultBox').style.display = 'block';
  document.getElementById('testResult').textContent = "Analyse en cours...";
  
  const res = await fetch('/api/test_prompt', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({prompt: p, question: q}) });
  const data = await res.json();
  document.getElementById('testResult').textContent = data.response;
}

async function improvePrompt() {
  const currentPrompt = document.getElementById('adminPrompt').value;
  const feedback = document.getElementById('testFeedback').value;
  if(!feedback) return alert("Dis ce qui ne va pas !");
  
  const status = document.getElementById('improveStatus');
  status.textContent = "L'IA réécrit le prompt...";
  
  const res = await fetch('/api/improve_prompt', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({current_prompt: currentPrompt, feedback: feedback}) });
  const data = await res.json();
  
  if(data.new_prompt) {
    document.getElementById('adminPrompt').value = data.new_prompt;
    status.textContent = "Prompt mis à jour ! Teste à nouveau.";
    document.getElementById('testFeedback').value = "";
  } else {
    status.textContent = "Erreur.";
  }
}

async function toggleRecord() {
  const btn = document.getElementById('btn'), eye = document.getElementById('eye'), status = document.getElementById('status');
  
  if (!isRecording) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recorder = new MediaRecorder(stream, { mimeType: 'audio/webm' });
      chunks = []; recorder.ondataavailable = e => chunks.push(e.data);
      
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        eye.classList.remove('active'); btn.classList.remove('recording');
        btn.textContent = "PARLER"; isRecording = false;
        
        let step = 0; const steps = ["1/3 Transcription...", "2/3 Analyse IA...", "3/3 Synthèse..."];
        status.textContent = steps[0];
        workflowInterval = setInterval(() => { step = (step + 1) % steps.length; status.textContent = steps[step]; }, 3000);
        
        const mode = document.getElementById('mode').value;
        const fd = new FormData(); fd.append('audio', new Blob(chunks, { type: 'audio/webm' }), 'input.webm'); fd.append('mode', mode);
        
        try {
          const res = await fetch('/voice', { method: 'POST', body: fd });
          const data = await res.json();
          clearInterval(workflowInterval); status.textContent = 'Prêt.';
          document.getElementById('transcript').textContent = data.transcript ? '> ' + data.transcript : '';
          document.getElementById('output').textContent = data.response || '';
          if (data.audio_url) { const p = document.getElementById('player'); p.src = data.audio_url; p.style.display = 'block'; p.play().catch(()=>{}); }
        } catch (e) { clearInterval(workflowInterval); status.textContent = 'Erreur.'; }
      };
      
      recorder.start(); isRecording = true;
      btn.textContent = "⏹ ARRÊTER"; btn.classList.add('recording');
      eye.classList.add('active'); status.textContent = 'Enregistrement...';
    } catch (err) { status.textContent = 'Erreur micro'; }
  } else {
    if (recorder && recorder.state === "recording") recorder.stop();
  }
}
</script></body></html>
"""

@app.get("/", response_class=HTMLResponse)
async def root(): return HTML

@app.get("/api/config")
async def get_config(): return JSONResponse(load_config())

@app.post("/api/config")
async def set_config(req: dict):
    cfg = load_config()
    if "fast_prompt" in req: cfg["fast_prompt"] = req["fast_prompt"]
    if "voice" in req: cfg["voice"] = req["voice"]
    save_config(cfg)
    return JSONResponse({"status": "ok"})

@app.get("/api/memory")
async def get_memory():
    conn = get_db_connection()
    row = conn.execute("SELECT summary FROM profile WHERE id=1").fetchone()
    conn.close()
    return JSONResponse({"summary": row["summary"] if row else ""})

@app.post("/api/memory")
async def set_memory(req: dict):
    conn = get_db_connection()
    conn.execute("UPDATE profile SET summary=? WHERE id=1", (req["summary"],))
    conn.commit()
    conn.close()
    return JSONResponse({"status": "ok"})

@app.post("/api/test_prompt")
async def test_prompt(req: dict):
    if not POOL or not POOL.keys:
        return JSONResponse({"response": "Pas de clés API. Remplis api_keys.txt."})
    try:
        enriched = f"{req['prompt']}{TOOL_RULE}"
        res = await call_llm(enriched, req['question'], POOL, max_tokens=1000)
        return JSONResponse({"response": res})
    except Exception as e:
        return JSONResponse({"response": f"Erreur: {e}"})

@app.post("/api/improve_prompt")
async def improve_prompt(req: dict):
    if not POOL or not POOL.keys: return JSONResponse({"new_prompt": None})
    meta_prompt = "Tu es un expert en ingénierie de prompt. Réécris le prompt fourni en fonction des critiques. Ne renvoie QUE le nouveau prompt."
    user_text = f"Prompt actuel :\n{req['current_prompt']}\n\nCritiques :\n{req['feedback']}"
    try:
        new_p = await call_llm(meta_prompt, user_text, POOL, max_tokens=1000)
        return JSONResponse({"new_prompt": new_p})
    except Exception as e:
        return JSONResponse({"new_prompt": None, "error": str(e)})

@app.post("/voice")
async def voice(audio: UploadFile = File(...), mode: str = Form("fast")):
    try:
        data = await audio.read()
        if not data: return JSONResponse({"transcript": "", "response": "Aucun audio."})
        
        loop = asyncio.get_event_loop()
        transcript = await loop.run_in_executor(None, _transcribe_sync, data)
        if not transcript: return JSONResponse({"transcript": "", "response": "Je n'ai pas compris."})
        if not POOL or not POOL.keys: return JSONResponse({"transcript": transcript, "response": "api_keys.txt vide."})
        
        if mode == "deep": response_text = await mode_deep(transcript, POOL)
        else: response_text = await mode_fast(transcript, POOL)

        asyncio.create_task(background_learning(transcript, response_text, POOL))

        audio_path = await synthesize_voice(response_text)
        audio_url = f"/audio/{audio_path.name}" if audio_path else None
        
        return JSONResponse({"transcript": transcript, "response": response_text, "audio_url": audio_url})
    except Exception as e:
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"transcript": "", "response": f"Erreur interne : {str(e)}"})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
# ============================================================
# TOOL_RULE
# ============================================================
TOOL_RULE = (
    "\n\n[OUTILS DISPONIBLES]\n"
    "RÈGLE ABSOLUE : tu ne réponds JAMAIS « je n'ai pas accès ». "
    "Tu disposes de 5 outils : plugin_meteo(city), plugin_recherche_web(query), "
    "plugin_pdf_rag(question), plugin_plan_rag(question), plugin_domotique(action, entity_id).\n"
    "Pour les questions sur les plans d'architecture/ingénierie (surfaces, dimensions, annotations), "
    "utilise plugin_plan_rag.\n"
    "RÈGLE DE CITATION : quand un outil retourne des extraits, tu ne dois citer QUE les valeurs "
    "explicitement présentes dans ces extraits (ex: « Office 11.05 m² »). "
    "Tu ne dois JAMAIS inventer de chiffre, de surface ou de détail qui n'est pas dans les extraits. "
    "Si l'information demandée n'est pas dans les extraits, dis : « cette information n'est pas "
    "présente dans les documents » et cite les extraits disponibles.\n"
)
