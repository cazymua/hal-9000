"""
HAL 9000 - Plugin Agnes API
4 outils : Météo, Recherche Web, Lecture PDF (RAG), Domotique Home Assistant
Le modèle Agnes décide lui-même quel outil appeler (tool calling).

Installation :
    pip install openai httpx ddgs python-dotenv
    pip install pypdf langchain langchain-community langchain-huggingface faiss-cpu sentence-transformers langchain-text-splitters

Variables d'environnement (.env) :
    AGNES_API_KEY=...
    AGNES_BASE_URL=https://apihub.agnes-ai.com/v1
    AGNES_MODEL=agnes-2.5-flash
    OPENWEATHER_API_KEY=...
    HASS_HOST=http://homeassistant.local:8123
    HASS_TOKEN=...
"""

import os
import json
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any
import re  # à ajouter en haut du fichier, avec les autres imports
from planlens.document import open_document
from PIL import Image
import pytesseract


   

pdf_path = "documents_pdf/26077-RDF-M3-A-5003.pdf"

with open_document(pdf_path) as doc:
    print("=== Types de pages ===")
    for row in doc.page_map():
        print(f"Page {row.page}: kind={row.kind}, label={row.label}")

    print("\n=== Recherche 'Office' ===")
    hits = doc.search("Office")
    for hit in hits:
        print(hit)

    print("\n=== Recherche 'm²' ===")
    hits2 = doc.search("m²")
    for hit in hits2:
        print(hit)

    print("\n=== Recherche 'Storage' ===")
    hits3 = doc.search("Storage")
    for hit in hits3:
        print(hit)

async def plugin_meteo(city: str, units: str = "metric", lang: str = "fr") -> str:
    api_key = os.getenv("OPENWEATHER_API_KEY")
    if not api_key:
        return "La clé OPENWEATHER_API_KEY n'est pas configurée dans le fichier .env."

    # Désambiguïsation Irlande / Cork
    city_query = city
    low = city.lower()
    if ("cork" in low or "ireland" in low or "irlande" in low) and "," not in city:
        city_clean = re.sub(r",?\s*(co\.?\s*)?cork.*$", "", city, flags=re.I).strip()
        city_clean = re.sub(r",?\s*ireland.*$", "", city_clean, flags=re.I).strip()
        city_clean = re.sub(r",?\s*irlande.*$", "", city_clean, flags=re.I).strip()
        city_query = f"{city_clean},IE" if city_clean else "Cork,IE"

    url = "http://api.openweathermap.org/data/2.5/weather"
    params = {"q": city_query, "appid": api_key, "units": units, "lang": lang}
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(url, params=params, timeout=10.0)
            if r.status_code == 401:
                return "Clé OpenWeatherMap invalide ou pas encore activée."
            if r.status_code == 404:
                return f"Ville « {city} » introuvable."
            r.raise_for_status()
            d = r.json()
        return (
            f"À {d['name']} ({d['sys']['country']}), il fait {d['main']['temp']}°C "
            f"(ressenti {d['main']['feels_like']}°C), {d['weather'][0]['description']}. "
            f"Humidité {d['main']['humidity']}%, vent {d['wind']['speed']} m/s."
        )
    except Exception as e:
        return f"Erreur météo : {type(e).__name__} — {e}"

import httpx
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# ============================================================
# CLIENT AGNES
# ============================================================
client = OpenAI(
    api_key=os.getenv("AGNES_API_KEY"),
    base_url=os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1"),
)
MODEL = os.getenv("AGNES_MODEL", "agnes-2.5-flash")


# ============================================================
# PLUGIN 1 : MÉTÉO (OpenWeatherMap)
# ============================================================
async def plugin_meteo(city: str, units: str = "metric", lang: str = "fr") -> str:
    api_key = os.getenv("OPENWEATHER_API_KEY")
    if not api_key:
        return "La clé OPENWEATHER_API_KEY n'est pas configurée dans le fichier .env."

    url = "http://api.openweathermap.org/data/2.5/weather"
    params = {"q": city, "appid": api_key, "units": units, "lang": lang}
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(url, params=params, timeout=10.0)
            if r.status_code == 401:
                return "Clé OpenWeatherMap invalide ou pas encore activée (attendez ~1h après création)."
            if r.status_code == 404:
                return f"Ville « {city} » introuvable."
            r.raise_for_status()
            d = r.json()
        return (
            f"À {city}, il fait {d['main']['temp']}°C (ressenti {d['main']['feels_like']}°C), "
            f"{d['weather'][0]['description']}. Humidité {d['main']['humidity']}%, "
            f"vent {d['wind']['speed']} m/s."
        )
    except Exception as e:
        return f"Erreur météo : {type(e).__name__} — {e}"


# ============================================================
# PLUGIN 2 : RECHERCHE WEB (DuckDuckGo via ddgs)
# ============================================================
def plugin_recherche_web(query: str, max_results: int = 5) -> str:
    try:
        from ddgs import DDGS
    except ImportError:
        return "Le paquet ddgs n'est pas installé (pip install ddgs)."

    try:
        results = DDGS().text(query, max_results=max_results)
        if not results:
            return f"Aucun résultat pour « {query} »."
        lines = [f"Résultats pour « {query} » :"]
        for i, r in enumerate(results, 1):
            title = r.get("title", "")
            body = r.get("body", "")[:200]
            lines.append(f"{i}. {title} : {body}")
        return " ".join(lines)
    except Exception as e:
        return f"Recherche web échouée : {type(e).__name__} — {e}"


# ============================================================
# PLUGIN 3 : LECTURE PDF (RAG)
# ============================================================
_pdf_index = None
_pdf_files = set()


def _init_pdf_rag(pdf_dir: str = "documents_pdf") -> bool:
    global _pdf_index, _pdf_files
    from langchain_community.document_loaders import PyPDFLoader
    from langchain_community.vectorstores import FAISS
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    p = Path(pdf_dir)
    if not p.exists():
        return False
    pdfs = list(p.glob("*.pdf"))
    if not pdfs:
        return False

    current = {str(f) for f in pdfs}
    if _pdf_index is not None and current == _pdf_files:
        return True

    docs = []
    for f in pdfs:
        try:
            docs.extend(PyPDFLoader(str(f)).load())
        except Exception:
            continue
    if not docs:
        return False

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200,        # chunks plus grands (800 -> 1200)
        chunk_overlap=300,      # chevauchement plus large (150 -> 300)
        separators=["\n\n", "\n", ". ", " ", ""],  # privilégie les paragraphes
    )
    chunks = splitter.split_documents(docs)
    emb = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
    _pdf_index = FAISS.from_documents(chunks, emb)
    _pdf_files = current
    return True


def plugin_pdf_rag(question: str, pdf_dir: str = "documents_pdf") -> str:
    try:
        import langchain_community  # noqa: F401
        from langchain_text_splitters import RecursiveCharacterTextSplitter  # noqa: F401
        from langchain_huggingface import HuggingFaceEmbeddings  # noqa: F401
    except ImportError as e:
        return f"ERREUR TECHNIQUE : module manquant — {e}."

    try:
        ok = _init_pdf_rag(pdf_dir)
    except Exception as e:
        return f"ERREUR TECHNIQUE indexation : {type(e).__name__} — {e}"

    if not ok:
        return f"ERREUR : aucun PDF lisible dans '{pdf_dir}'."

    try:
        docs = _pdf_index.max_marginal_relevance_search(
            question, k=6, fetch_k=20, lambda_mult=0.7
        )
        if not docs:
            return "ERREUR : aucun passage pertinent trouvé dans les PDF."

        # Filtre par mots-clés si la question porte sur la durée/expiration
        keywords = ["term", "duration", "expir", "durée", "terme", "commencement", "completion"]
        question_low = question.lower()
        if any(kw in question_low for kw in ["durée", "expir", "terme", "duration", "term"]):
            filtered = [d for d in docs if any(kw in d.page_content.lower() for kw in keywords)]
            if filtered:
                docs = filtered

        ctx = "\n\n---\n\n".join(
            f"[{d.metadata.get('source', '?')} p.{d.metadata.get('page', 0) + 1}]\n{d.page_content}"
            for d in docs
        )
        return f"EXTRAITS TROUVÉS ({len(docs)} passages) :\n{ctx[:2500]}"
    except Exception as e:
        return f"ERREUR TECHNIQUE recherche : {type(e).__name__} — {e}"


# ============================================================
# PLUGIN 4 : DOMOTIQUE (Home Assistant)
# ============================================================
async def _hass(path: str, method: str = "GET", json_data: Optional[dict] = None) -> dict:
    host = os.getenv("HASS_HOST")
    token = os.getenv("HASS_TOKEN")
    if not host or not token:
        raise RuntimeError("HASS_HOST ou HASS_TOKEN manquant.")
    url = f"{host.rstrip('/')}/api/{path.lstrip('/')}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient() as c:
        if method == "GET":
            r = await c.get(url, headers=headers, timeout=10.0)
        else:
            r = await c.post(url, headers=headers, json=json_data, timeout=10.0)
        r.raise_for_status()
        return r.json()


async def plugin_domotique(action: str, entity_id: Optional[str] = None,
                           parametres: Optional[Dict[str, Any]] = None) -> str:
    try:
        if action == "etat":
            d = await _hass(f"states/{entity_id}")
            return f"État de {entity_id} : {d.get('state', 'inconnu')}."
        if action == "allumer_lumiere":
            await _hass("services/light/turn_on", "POST", {"entity_id": entity_id})
            return f"J'ai allumé {entity_id}."
        if action == "eteindre_lumiere":
            await _hass("services/light/turn_off", "POST", {"entity_id": entity_id})
            return f"J'ai éteint {entity_id}."
        if action == "regler_thermostat":
            t = (parametres or {}).get("temperature", 21)
            await _hass("services/climate/set_temperature", "POST",
                        {"entity_id": entity_id, "temperature": t})
            return f"{entity_id} réglé à {t}°C."
        return f"Action inconnue : {action}"
    except RuntimeError as e:
        return f"Config HA manquante : {e}"
    except httpx.HTTPStatusError as e:
        return f"HA erreur : {e.response.status_code}"
    except Exception as e:
        return f"Erreur domotique : {type(e).__name__} — {e}"
# ============================================================
# PLUGIN 5 : plugin_plan_rag
# ============================================================
def plugin_plan_rag(question: str, pdf_dir: str = "documents_pdf") -> str:
    try:
        from planlens.document import open_document
    except ImportError:
        return "ERREUR TECHNIQUE : planlens non installé."

    from pathlib import Path
    p = Path(pdf_dir)
    if not p.exists():
        return f"ERREUR : le dossier '{pdf_dir}' n'existe pas."

    # Extraire les mots-clés de la question
    q_low = question.lower()
    keywords = []
    if any(w in q_low for w in ["superficie", "surface", "m²", "m2", "aire"]):
        keywords.append("m²")
    if "office" in q_low or "bureau" in q_low:
        keywords.append("Office")
    if "storage" in q_low or "stockage" in q_low:
        keywords.append("Storage")
    if "hall" in q_low:
        keywords.append("Hall")
    if not keywords:
        keywords.append(question)

    results = []
    for pdf_file in p.glob("*.pdf"):
        try:
            with open_document(str(pdf_file)) as doc:
                for kw in keywords:
                    hits = doc.search(kw, fuzzy=True)
                    if isinstance(hits, dict):
                        n_hits = hits.get("n_hits", 0)
                        if n_hits > 0:
                            results.append(f"=== {pdf_file.name} ===")
                            for hit in hits.get("hits", [])[:5]:
                                page = hit.get("page", "?")
                                snippet = hit.get("snippet", "")
                                if "m²" in snippet or "m2" in snippet or kw == "m²":
                                    results.append(f"[EXTRAIT] Page {page}: {snippet}")
        except Exception as e:
            results.append(f"Erreur lecture {pdf_file.name}: {e}")

    if not results:
        return f"Aucun résultat pour « {question} » dans les plans."

    return "EXTRAITS DES PLANS (à citer tels quels) :\n" + "\n".join(results)[:2500]


# ============================================================
# DÉFINITIONS DES TOOLS (format OpenAI / Agnes)
# ============================================================
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "plugin_meteo",
            "description": "Obtenir la météo actuelle d'une ville. Utilise TOUJOURS cet outil quand l'utilisateur demande la météo.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string", "description": "Nom de la ville"}},
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plugin_recherche_web",
            "description": "Rechercher des informations en temps réel sur Internet. Utilise TOUJOURS cet outil quand l'utilisateur demande des actualités ou des informations récentes.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Requête"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plugin_pdf_rag",
            "description": "Répondre à une question sur les PDF locaux. Utilise TOUJOURS cet outil quand l'utilisateur pose une question sur ses documents.",
            "parameters": {
                "type": "object",
                "properties": {"question": {"type": "string"}},
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plugin_domotique",
            "description": "Contrôler Home Assistant (lumières, thermostat). Utilise TOUJOURS cet outil quand l'utilisateur demande d'allumer, éteindre ou régler un appareil.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["allumer_lumiere", "eteindre_lumiere", "regler_thermostat", "etat"],
                    },
                    "entity_id": {"type": "string"},
                    "parametres": {"type": "object"},
                },
                "required": ["action"],
            },
        },
    },
    {
    "type": "function",
    "function": {
        "name": "plugin_plan_rag",
        "description": "Lire les annotations de surface et les dimensions dans les PDF de plans d'architecture/ingénierie (y compris le texte vectoriel SHX caché). Utilisez cet outil quand l'utilisateur pose une question sur des plans, 	 des dessins, des surfaces ou des dimensions.",
        "parameters": {
            "type": "object",
            "properties": {"question": {"type": "string"}},
            "required": ["question"],
        },
    },
},
]


# ============================================================
# EXÉCUTION DES TOOLS
# ============================================================
async def execute_tool(name: str, args: dict) -> str:
    try:
        if name == "plugin_meteo":
            return await plugin_meteo(**args)
        if name == "plugin_recherche_web":
            return plugin_recherche_web(**args)
        if name == "plugin_pdf_rag":
            return plugin_pdf_rag(**args)
        if name == "plugin_plan_rag":
            return plugin_plan_rag(**args)
        if name == "plugin_domotique":
            return await plugin_domotique(**args)
        return f"Outil inconnu : {name}"
    except TypeError as e:
        return f"Arguments invalides pour {name} : {e}"


# ============================================================
# BOUCLE PRINCIPALE HAL + AGNES + TOOLS
# ============================================================
async def ask_hal(user_message: str, history: Optional[list] = None) -> str:
    messages = list(history or [])
    messages.append({"role": "user", "content": user_message})

    while True:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
        )
        msg = response.choices[0].message

        if not msg.tool_calls:
            return msg.content or ""

        messages.append(msg)
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            result = await execute_tool(tc.function.name, args)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })


# ============================================================
# CLI DE TEST
# ============================================================
if __name__ == "__main__":
    async def main():
        print("HAL 9000 (Agnes) — tapez 'quit' pour sortir.")
        hist = []
        while True:
            try:
                q = input("Vous : ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if q.lower() in ("quit", "exit"):
                break
            if not q:
                continue
            try:
                ans = await ask_hal(q, hist)
            except Exception as e:
                print(f"HAL : [erreur] {type(e).__name__} — {e}")
                continue
            hist.append({"role": "user", "content": q})
            hist.append({"role": "assistant", "content": ans})
            print(f"HAL : {ans}")

    asyncio.run(main())