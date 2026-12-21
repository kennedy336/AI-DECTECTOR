# API de détection d'IA et de plagiat

API HTTP/JSON (FastAPI) qui réunit deux serveurs MCP derrière une seule interface :

| Besoin | Service (serveur MCP) | Outils utilisés |
|---|---|---|
| Texte généré par IA | [`ai-detect`](https://github.com/houtini-ai/ai-detect), local | `detect_ai_text`, `list_models` |
| Plagiat | [Plagiarism.Free](https://plagiarism.free/connectors/), distant | `check_plagiarism`, `get_check`, `get_account` |

Chaque analyse accepte **un texte** (JSON) ou **un fichier** (`.txt`, `.md`, `.html`, `.docx`, `.pdf`). L'API extrait elle-même le texte du fichier, puis l'envoie aux services.

> Les scores sont des **indices**, pas des preuves. Un score IA élevé ou des passages retrouvés sur le Web invitent à regarder de plus près, rien de plus.

### Ce que fait Plagiarism.Free

- Il recherche les passages du texte **sur le Web public** (pas dans des bases privées comme celles des universités), puis compare les pages trouvées.
- **Gratuit avec un compte** : 8 vérifications par jour, de 15 à 10 000 mots chacune, pour un compte gratuit (limites renvoyées par `GET /api/v1/plagiarism/account`, qui peuvent changer).
- **Jamais de crédits payants par défaut.** Plagiarism.Free montre d'abord le coût d'une vérification. L'API ne la lance que si elle est gratuite ; sinon elle répond **402** sans rien dépenser (voir `PLAGIARISM_FREE_ALLOW_CREDITS`).
- Une vérification prend de quelques secondes à quelques minutes, selon la file d'attente. L'API attend le résultat (jusqu'à 4 minutes par défaut).
- Sa propre détection d'IA (`check_ai_writing`) n'est pas utilisée : ai-detect s'en charge.

---

## Démarrage rapide

Prérequis : Python 3.11 ou plus récent, et `ai-detect` installé (sa commande `ai-detect-mcp` doit être lançable).

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

1. **ai-detect** : dans `.env`, indiquez le chemin de `ai-detect-mcp` s'il n'est pas dans le `PATH`. Gardez les guillemets **simples** :

   ```dotenv
   AI_DETECT_MCP_COMMAND='C:\chemin\vers\ai-detect\.venv\Scripts\ai-detect-mcp.exe'
   ```

2. **Plagiarism.Free** : connectez-vous **une fois**. Le navigateur s'ouvre : connectez-vous (ou créez un compte gratuit) puis cliquez sur **Allow**.

   ```powershell
   python -m detector_api.cli.plagiarism_free_login
   ```

   Les jetons sont enregistrés dans le dossier `.oauth` du projet, qui ne doit pas être partagé ni versionné. L'API les rafraîchit ensuite automatiquement. Pour vérifier l'état de la connexion : `--status`. Pour se déconnecter : `--logout`.

3. Lancez l'API :

   ```powershell
   uvicorn detector_api.main:app --host 127.0.0.1 --port 8000
   ```

Ouvrez **http://127.0.0.1:8000/docs** pour tester chaque route dans Swagger, y compris l'envoi de fichiers.

---

## Routes

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | État de l'API et de chaque service (ping réel), formats de fichiers acceptés |
| `POST` | `/api/v1/ai-detection/text` | Détection IA d'un texte |
| `POST` | `/api/v1/ai-detection/file` | Détection IA d'un fichier |
| `GET` | `/api/v1/ai-detection/models` | Modèles de détection disponibles |
| `POST` | `/api/v1/plagiarism/preview` | Coût d'une vérification (mots, gratuite ou non), sans la lancer |
| `POST` | `/api/v1/plagiarism/check` | Plagiat d'un texte (recherche sur le Web) |
| `POST` | `/api/v1/plagiarism/file` | Plagiat d'un fichier |
| `GET` | `/api/v1/plagiarism/checks/{check_id}` | Relire une vérification déjà lancée |
| `GET` | `/api/v1/plagiarism/account` | Forfait et vérifications gratuites restantes |
| `POST` | `/api/v1/analysis` | IA + plagiat d'un texte, en parallèle |
| `POST` | `/api/v1/analysis/file` | IA + plagiat d'un fichier, en parallèle |

Documentation interactive : `/docs` (Swagger) et `/redoc`. Schéma OpenAPI, utilisable pour générer un client : `/openapi.json`.

### Envoyer un texte (JSON)

```http
POST /api/v1/ai-detection/text
{ "text": "Texte à analyser...", "model": "gpttrace-150m", "device": "auto" }

POST /api/v1/plagiarism/check
{ "text": "Texte à rechercher sur le Web..." }

POST /api/v1/analysis
{ "text": "Texte...", "plagiarism": true, "ai_detection": { "model": "gpttrace-150m" } }
```

Pour la détection d'IA, seul `text` est obligatoire. `model` accepte un ID (voir `/api/v1/ai-detection/models`) ou jusqu'à cinq IDs séparés par des virgules. `device` vaut `auto`, `cpu` ou `cuda`. Les options `include_all_sentences` et `perplexity` sont décrites dans Swagger.

### Envoyer un fichier (`multipart/form-data`)

Le fichier va dans le champ `file`. Les options sont des champs de formulaire à côté.

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/analysis/file -F "file=@devoir.docx" -F "plagiarism=true" -F "device=cpu"
```

```javascript
const form = new FormData();
form.append("file", fileInput.files[0]);
form.append("plagiarism", "true");
const response = await fetch("/api/v1/analysis/file", { method: "POST", body: form });
```

- Formats acceptés : `.txt`, `.md`, `.html`, `.htm`, `.docx`, `.pdf`. Taille maximale : 10 Mo, réglable avec `MAX_UPLOAD_MB`.
- Un PDF scanné (des images, sans texte) est refusé : l'API ne fait pas de reconnaissance de caractères (OCR).
- Les routes `/file` de détection d'IA et de plagiat renvoient `{ "file": {...}, "result": {...} }`. `result` est identique à ce que renvoie la route texte. `file` contient `filename`, `characters` et `words` du texte extrait.

### Réponses

- **Détection d'IA** : réponse d'ai-detect. Champs principaux : `verdict` (ex. `"LIKELY AI"`), `model_ai_pct`, `document_ai_pct`, `assessment` (score calibré, niveau de confiance, remarques) et `flagged_sentences`. ai-detect prévient lui-même que les textes de moins d'environ 150 mots donnent des résultats peu fiables.
- **Plagiat** : rapport de Plagiarism.Free, transmis tel quel. Champs principaux :
  - `similarity_pct` : part du texte retrouvée sur le Web (aussi `similarity_pct_excluding_quotes` et `unique_pct`) ;
  - `matched_sources` : pages trouvées (`url`, `title`, `matched_words`, `pct_of_text`) ;
  - `matched_passages` : phrases retrouvées, avec `source_url`, `match` (exact ou proche), `confidence` et `matched_excerpt` ;
  - `report_url` : le rapport complet sur le site de Plagiarism.Free ; `disclaimer` : les limites du résultat.
- **Analyse complète** :

  ```json
  { "ai_detection": {}, "plagiarism": {}, "errors": {}, "skipped": [], "file": null }
  ```

  - Si une seule partie échoue, la réponse reste **200** : la partie en échec vaut `null` et son erreur est dans `errors`.
  - Avec `"plagiarism": false`, le plagiat n'est pas vérifié (`skipped` contient `"plagiarism"`).
  - `file` est rempli seulement par `/analysis/file`.

### Vérification de plagiat trop longue : 202

Si le rapport n'est pas prêt après `PLAGIARISM_FREE_MAX_WAIT` secondes (240 par défaut), l'API répond **202**. La vérification continue chez Plagiarism.Free.

```json
{ "code": "check_pending", "detail": "...", "service": "plagiarism-free", "check_id": "..." }
```

Les en-têtes `Location` et `Retry-After` indiquent où et quand relire le rapport : `GET /api/v1/plagiarism/checks/{check_id}`.

### `GET /health`

Répond toujours 200 tant que l'API tourne. `status` vaut `ok` ou `degraded`. Si un service ne répond pas (par exemple parce que la connexion à Plagiarism.Free n'a pas été faite), l'API démarre quand même : les routes de l'autre service fonctionnent, et `/health` indique la cause.

---

## Erreurs

Toutes les erreurs ont la même forme, pour que le client puisse réagir au `code` :

```json
{ "code": "tool_error", "detail": "Unknown model 'xyz'...", "service": "ai-detect" }
```

| Statut | `code` | Signification |
|---|---|---|
| 202 | `check_pending` | Vérification de plagiat encore en cours : relire avec `check_id` |
| 402 | `paid_check_refused` | Vérification non lancée : plus de vérification gratuite aujourd'hui (aperçu du coût dans `upstream`) |
| 413 | `file_too_large` | Fichier trop volumineux |
| 415 | `unsupported_file_type` | Format de fichier non pris en charge |
| 422 | `validation_error` | Requête invalide (texte vide, champ inconnu, fichier manquant...). `detail` liste les erreurs. |
| 422 | `invalid_file` | Fichier vide, illisible, protégé, ou sans texte (PDF scanné) |
| 422 | `tool_error` | Le service a refusé la demande (modèle inconnu, quota épuisé...) |
| 502 | `upstream_error` | L'appel au service a échoué |
| 503 | `service_unavailable` | Service non connecté (ex. connexion à Plagiarism.Free à faire) ou qui ne répond plus |
| 503 | `model_downloading` | Le modèle d'ai-detect se télécharge. En-tête `Retry-After: 30`. |
| 503 | `model_download_failed` | Le téléchargement du modèle a échoué |
| 504 | `upstream_timeout` | Le service n'a pas répondu à temps |

---

## Configuration

Toutes les variables sont dans `.env.example`. Les variables déjà définies dans l'environnement (ex. sur un hébergeur) ont priorité sur `.env`.

| Variable | Défaut | Rôle |
|---|---|---|
| `AI_DETECT_MCP_COMMAND` | `ai-detect-mcp` | Commande qui lance ai-detect |
| `AI_DETECT_MCP_ARGS` | `[]` | Arguments (tableau JSON) |
| `AI_DETECT_MCP_INHERIT_ENV` | `true` | Transmet tout l'environnement à ai-detect (dont `HF_TOKEN`) |
| `AI_DETECT_MCP_CALL_TIMEOUT` | `300` | Délai maximal d'un appel, en secondes |
| `PLAGIARISM_FREE_MCP_URL` | `https://plagiarism.free/mcp` | Adresse du serveur MCP |
| `PLAGIARISM_FREE_OAUTH_DIR` | `.oauth` | Dossier des jetons OAuth |
| `PLAGIARISM_FREE_OAUTH_ENCRYPTION_KEY` | vide | Chiffre les jetons enregistrés (au moins 32 caractères aléatoires, toujours la même valeur) |
| `PLAGIARISM_FREE_API_KEY` | vide | Clé d'API du compte, à la place d'OAuth (voir plus bas) |
| `PLAGIARISM_FREE_POLL_INTERVAL` | `3` | Intervalle entre deux relectures du rapport, en secondes |
| `PLAGIARISM_FREE_MAX_WAIT` | `240` | Attente maximale du rapport avant de répondre 202, en secondes |
| `PLAGIARISM_FREE_ALLOW_CREDITS` | `false` | `true` autorise les vérifications payées en crédits quand il n'y a plus de vérification gratuite |
| `MAX_UPLOAD_MB` | `10` | Taille maximale d'un fichier envoyé |
| `CORS_ALLOW_ORIGINS` | vide | Origines autorisées pour un front-end Web, séparées par des virgules |

**OAuth ou clé d'API ?** OAuth est le mode prévu par Plagiarism.Free pour son serveur MCP : il donne accès aux vérifications gratuites du compte. La clé d'API de la page de compte fonctionne aussi, mais Plagiarism.Free facture son API REST en crédits. Vérifiez sur votre compte ce qu'elle consomme avant de l'utiliser.

---

## Architecture

```text
Client HTTP (JSON ou fichier)
   │
   ▼
api/              Routes FastAPI, schémas Pydantic, lecture des fichiers, erreurs → HTTP
   │  dépend uniquement des contrats ↓
domain/           Contrats (AIDetector, PlagiarismChecker, TextExtractor...), erreurs métier
   ▲                                    ▲
application/      AnalysisService,      │  implémentent les contrats
                  DocumentReader        │
infrastructure/   adapters/             AIDetectAdapter, PlagiarismFreeAdapter
                  mcp_transport/        SessionMCPConnection
                                          ├─ StdioMCPConnection  (ai-detect, processus local)
                                          └─ HttpMCPConnection   (Plagiarism.Free, HTTP + OAuth)
                  file_extraction.py    txt, md, html, docx, pdf
```

`container.py` est le seul endroit qui assemble les classes concrètes. `config.py` lit la configuration.

Application des principes SOLID :

- **Responsabilité unique** : le transport, chaque adaptateur, l'extraction de fichiers, le service d'analyse, les routes et la traduction des erreurs sont dans des modules séparés.
- **Ouvert/fermé** : le passage de Byakugan à Plagiarism.Free n'a demandé qu'un nouvel adaptateur et un nouveau transport (HTTP), branchés dans `container.py`, sans toucher au transport `stdio` ni à la logique d'analyse. De même, un nouveau format de fichier, c'est un extracteur de plus.
- **Substitution de Liskov** : `StdioMCPConnection` et `HttpMCPConnection` sont interchangeables pour les adaptateurs. Les tests remplacent les vrais services par des doublures.
- **Ségrégation des interfaces** : des contrats petits et séparés (`PlagiarismChecker`, `PlagiarismQuote`, `PlagiarismReports`, `PlagiarismAccount`, `AIDetector`, `TextExtractor`...). Chaque route ne reçoit que celui dont elle a besoin.
- **Inversion des dépendances** : les routes et les services dépendent des contrats du domaine, jamais de MCP. `create_app()` accepte une autre fabrique de conteneur.

### Arborescence

```text
detector_api/
├── main.py                       # Point d'entrée Uvicorn
├── config.py                     # Variables d'environnement → Settings
├── container.py                  # Assemblage et cycle de vie des connexions
├── cli/plagiarism_free_login.py  # Connexion OAuth unique à Plagiarism.Free
├── domain/                       # ports.py, models.py, errors.py
├── application/                  # analysis.py (IA + plagiat), documents.py (fichiers)
├── infrastructure/
│   ├── mcp_transport/            # connection.py, http_auth.py, result_parser.py
│   ├── adapters/                 # ai_detect.py, plagiarism_free.py
│   └── file_extraction.py        # Extraction du texte par format
└── api/
    ├── application.py            # create_app(), CORS, routeurs
    ├── schemas.py                # Requêtes et réponses
    ├── error_handlers.py         # Erreur métier → statut HTTP
    ├── dependencies.py           # Contrats injectés, lecture des fichiers envoyés
    └── routes/                   # health, ai_detection, plagiarism, analysis
tests/                            # 80 tests (doublures, fichiers générés, vrai transport stdio)
```

---

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

Les tests n'ont besoin ni d'ai-detect ni de Plagiarism.Free. Les routes et l'adaptateur sont testés avec des doublures. Les fichiers `.docx` et `.pdf` sont générés pendant les tests. Le transport `stdio` est testé contre un petit serveur MCP local.

---

## Avant une mise en production

- **Aucune authentification n'est incluse.** Si l'API est exposée sur un réseau, placez-la derrière une authentification (clé d'API, passerelle, réseau privé). Toute personne qui peut l'appeler consomme les vérifications de **votre** compte Plagiarism.Free.
- Les textes analysés pour le plagiat sont **envoyés à Plagiarism.Free**, un service externe. Prévenez vos utilisateurs.
- Le dossier `.oauth` contient vos jetons de connexion : ne le partagez pas et ne le versionnez pas (il est dans `.gitignore`).
- ai-detect ouvre son tableau de bord local sur `127.0.0.1:8765`. Il n'est pas exposé par cette API.
- Si un service se déconnecte en cours de route, il n'est pas relancé automatiquement : `/health` passe à `degraded`, et il faut redémarrer l'API.
