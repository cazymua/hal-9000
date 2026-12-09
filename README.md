# HAL-9000-better-than-Jarvix
easy, universal, free, 



# 🤖 HAL 9000 - Assistant Vocal Léger & Évolutif

> *"Je suis désolé, Dave. J'ai bien peur de ne pas pouvoir faire cela."* - **HAL 9000**, repensé pour tourner sur un PC étudiant à 300 €.

HAL 9000 est un assistant vocal open-source, ultra-léger et intelligent. Conçu spécifiquement pour les configurations modestes (sans GPU dédié), il combine la puissance de l'IA locale (Whisper pour l'écoute) et la puissance du cloud (Agnes AI pour la réflexion), tout en gardant une trace de vos conversations grâce à une mémoire sectorielle.

## 📋 Table des matières
1. [Prérequis (Python & Laragon)](#1-prérequis-python--laragon)
2. [Installation du Projet](#2-installation-du-projet)
3. [Obtenir des Clés API & Travailler en Équipe](#3-obtenir-des-clés-api--travailler-en-équipe)
4. [Workflow d'Installation Complet](#4-workflow-dinstallation-complet)
5. [Workflow d'Utilisation de HAL 9000](#5-workflow-dutilisation-de-hal-9000)
6. [Workflow Local vs Distant (Ce que fait le code)](#6-workflow-local-vs-distant-ce-que-fait-le-code)
7. [Plugins Possibles (Exemples)](#7-plugins-possibles-exemples)
8. [Améliorations Futures](#8-améliorations-futures)
9. [Avantages pour le Tiers Monde](#9-avantages-pour-le-tiers-monde)
10. [10 Types de Configurations Précises](#10-types-de-configurations-précises)

---

## 1. Prérequis (Python & Laragon)

HAL 9000 nécessite **Python 3.10 ou supérieur**. Il n'a pas besoin de GPU, tout tourne sur le CPU.

*   **Installer Python** : Téléchargez Python sur [python.org](https://www.python.org/downloads/). **Important** : Lors de l'installation, cochez la case **"Add Python to PATH"**.
*   **Laragon (Optionnel mais recommandé)** : Laragon est un environnement de développement léger pour Windows. Téléchargez-le sur [laragon.org](https://laragon.org/). Il facilite la gestion des dossiers web et des terminaux.
*   **Chrome** : L'interface web de HAL 9000 est optimisée pour Google Chrome (pour la gestion du micro).

## 2. Installation du Projet

1. Créez un dossier pour votre projet. Si vous utilisez Laragon, placez-le dans `C:\laragon\www\hal9000\`.
2. Téléchargez les fichiers du dépôt GitHub : `install_hal9000.bat`, `server.py`, `debug.py`.
3. Créez un fichier `api_keys.txt` à la racine (voir section suivante).
4. **Double-cliquez sur `install_hal9000.bat`**.

*Le script `.bat` s'occupe de tout : création de l'environnement virtuel (venv), installation des bibliothèques, téléchargement des modèles locaux et lancement du serveur.*

## 3. Obtenir des Clés API & Travailler en Équipe

HAL 9000 utilise **Agnes AI** pour son intelligence. L'API gratuite offre **10 requêtes par minute (RPM) par clé API**.

*   **Obtenir une clé** : Rendez-vous sur [apihub.agnes-ai.com](https://apihub.agnes-ai.com), créez un compte et générez une clé dans votre tableau de bord.
*   **Travail en équipe (Fondateurs/Étudiants)** : Puisque 1 clé = 10 RPM, **le secret pour avoir un assistant ultra-rapide est de mutualiser les clés**.
    *   Demandez à 5 amis de créer chacun un compte gratuit.
    *   Chacun génère sa clé.
    *   Collez les 5 clés dans le fichier `api_keys.txt` (une par ligne).
    *   **Résultat** : HAL 9000 aura 5 clés en parallèle, soit **50 RPM**. Il ne sera jamais bloqué (erreur 429) et répondra instantanément.

## 4. Workflow d'Installation Complet

Voici ce que fait le script `install_hal9000.bat` de A à Z :
1.  **Vérification** de la présence de Python.
2.  **Création** d'un environnement virtuel isolé (`venv`).
3.  **Installation** des bibliothèques (FastAPI, OpenAI, Edge-TTS, PyAV, Faster-Whisper).
4.  **Téléchargement** du modèle local **Whisper** `small` (reconnaissance vocale offline, ~450 Mo).
5.  **Téléchargement** de la voix locale **Piper** (synthèse vocale offline).
6.  **Génération** des fichiers de configuration (`config.json`, `api_keys.txt`, `hal_memory.db`).
7.  **Lancement** du serveur FastAPI en arrière-plan.
8.  **Ouverture** automatique de Chrome sur `http://localhost:8000`.

## 5. Workflow d'Utilisation de HAL 9000

1.  **Lancement** : Double-cliquez sur le `.bat`. Chrome s'ouvre.
2.  **Mode** : Choisissez **⚡ Mode Rapide** (1 requête IA, ultra rapide) ou **🧠 Mode Profond** (Multi-agents : Coordinateur -> Testeur -> Validateur, pour les questions complexes).
3.  **Parler** : Cliquez sur **PARLER**. L'œil rouge s'allume.
4.  **Écoute** : Parlez naturellement. Cliquez sur **ARRÊTER** quand vous avez fini.
5.  **Traitement** : L'interface vous montre les étapes (1/3 Transcription locale -> 2/3 Analyse IA -> 3/3 Synthèse).
6.  **Réponse** : HAL répond par écrit et par la voix (celle que vous avez choisie dans l'Admin).
7.  **Mémoire** : En arrière-plan, un agent secret analyse votre échange et met à jour votre profil utilisateur dans la base de données SQLite pour mieux vous connaître à l'avenir.

## 6. Workflow Local vs Distant (Ce que fait le code)

*   **Ce qui est LOCAL (Gratuit, Privé, Instantané)** :
    *   L'enregistrement du micro (via le navigateur Chrome).
    *   La reconnaissance vocale (Whisper transforme votre voix en texte).
    *   La synthèse vocale (Piper génère la voix de secours si Internet coupe).
    *   La mémoire (SQLite stocke votre profil et l'historique).
    *   L'interface graphique (HTML/CSS/JS servi par FastAPI).

*   **Ce qui est DISTANT (API Cloud, Intelligent)** :
    *   L'analyse du texte (Agnes AI réfléchit et génère la réponse).
    *   La voix principale (Edge-TTS utilise les serveurs de Microsoft).
    *   L'auto-apprentissage (L'agent de fond envoie des requêtes pour résumer votre profil).

## 7. Plugins Possibles (Exemples)

HAL 9000 est conçu pour être étendu via des plugins. Voici 4 idées de plugins très utiles :
1.  **Plugin Météo** : L'IA utilise une API gratuite (ex: OpenWeather) pour vous donner la météo de votre ville quand vous le demandez.
2.  **Plugin Recherche Web** : L'IA utilise DuckDuckGo Search pour trouver des informations en temps réel sur Internet.
3.  **Plugin Lecture de Fichiers (RAG)** : Vous déposez un PDF dans un dossier, et HAL 9000 peut le lire et répondre à des questions sur son contenu.
4.  **Plugin Domotique** : Connectez HAL 9000 à Home Assistant pour allumer vos lumières ou régler votre thermostat par la voix.

## 8. Améliorations Futures

*   **Wake Word ("Hey HAL")** : Ne plus avoir à cliquer sur "Parler", mais déclencher l'écoute avec un mot-clé (via un modèle léger comme Porcupine).
*   **Streaming Audio** : Entendre la voix de HAL commencer à parler *pendant* qu'il génère encore le texte (pour réduire la latence).
*   **Base de données vectorielle (ChromaDB)** : Remplacer SQLite par une base de données sémantique pour une mémoire à long terme infinie (RAG).
*   **Système de Plugins complet** : Un dossier `/plugins` où l'on dépose un fichier `.py` et qui s'affiche automatiquement dans l'interface Admin.

## 9. Avantages pour le Tiers Monde

HAL 9000 a été pensé comme un outil d'émancipation technologique :
*   **Zéro coût** : Utilise des API gratuites et des modèles open-source locaux.
*   **Fonctionne sur PC à 300 €** : Pas besoin de carte graphique coûteuse (NVIDIA). Tout tourne sur un processeur Intel/AMD basique.
*   **Résilient à la mauvaise connexion** : Grâce à Whisper et Piper en local, l'assistant peut écouter et parler même si Internet coupe. Il n'a besoin du cloud que pour réfléchir.
*   **Éducation** : Le code est simple, en Python, et permet aux étudiants d'apprendre l'IA, le prompt engineering et le développement web (FastAPI).

## 10. 10 Types de Configurations Précises

Voici comment vous pouvez configurer HAL 9000 dans l'Admin (⚙️) selon vos besoins :

| Nom de la Config | Mode | Voix | Prompt / Consigne Admin |
| :--- | :--- | :--- | :--- |
| **1. Le Philosophe** | Rapide | Henri (Grave) | *Tu es HAL 9000. Analyse tout avec cynisme à la Céline, en citant Guy Debord et l'école de Francfort.* |
| **2. L'Assistant Codeur** | Profond | Denise | *Tu es un développeur Python senior. Analyse mon code, trouve les bugs et optimise-le avec des exemples.* |
| **3. Le Chroniqueur Géopolitique** | Profond | Remy | *Tu es un analyste froid. Décrypte les biais médiatiques et l'héritage colonial dans les actualités.* |
| **4. Le Coach de Vie** | Rapide | Eloise | *Tu es un mentor bienveillant. Utilise la mémoire pour m'encourager et me rappeler mes objectifs.* |
| **5. Le Poète Maudit** | Rapide | Henri | *Tu es Rimbaud. Réponds en vers libres, avec emphase, sur la beauté et la laideur du monde.* |
| **6. Le Traducteur Instantané** | Rapide | Sylvie | *Traduis systématiquement ce que je te dis en anglais soutenu, sans aucun commentaire.* |
| **7. L'Historien** | Profond | Denise | *Tu es un professeur d'histoire. Explique les événements avec des dates, des causes et des conséquences.* |
| **8. Le Créatif / Scénariste** | Rapide | Eloise | *Tu es un scénariste de cinéma. Propose des idées de films et des rebondissements dramatiques.* |
| **9. L'Assistant Économie** | Rapide | Antoine | *Tu es un conseiller financier. Aide-moi à budgétiser mes projets avec des exemples concrets.* |
| **10. Le Mode Économie (Offline)** | Rapide | Piper Local | *Réponds de manière extrêmement concise (max 2 phrases) pour économiser les tokens de l'API.* |

---
*Développé avec passion pour les esprits curieux et les PC modestes.*
