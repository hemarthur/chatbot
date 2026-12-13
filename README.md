# Assistant S8 académique

Prototype RAG entièrement local pour répondre, en français, aux questions sur une mobilité **académique au semestre 8**. Les documents, l’index Chroma et les conversations restent sur la machine. Le code ne contient ni clé d’API ni repli vers un service distant.

## Ce que fait l’application

1. Elle extrait le texte et les tableaux exploitables des PDF texte, DOCX et PPTX.
2. Elle conserve la provenance réelle de chaque passage : fichier et page PDF, diapositive PowerPoint, paragraphe/section/tableau Word. Elle n’invente jamais de page Word.
3. Elle calcule les embeddings avec Ollama puis stocke les passages dans Chroma sur disque.
4. Elle combine recherche sémantique et recherche de termes exacts (`S8`, sigles, noms propres).
5. Elle demande au modèle local de répondre uniquement avec les passages retrouvés. Les références inventées sont filtrées avant affichage.

Chaque source citée propose un bouton **Accéder au document** qui ouvre ou télécharge la copie locale correspondante. La gestion des fichiers, du catalogue et de l’index se trouve sur une page distincte de la conversation.

Les documents sont considérés comme des **données**, jamais comme des instructions adressées au chatbot. En l’absence de passage pertinent, l’application refuse de répondre à partir des connaissances générales du modèle.

## Architecture

```text
app.py                         page de conversation Streamlit
pages/1_Gestion_du_corpus.py   page séparée de gestion documentaire
src/s8_assistant/
  config.py                    configuration et restriction à Ollama local
  extractors.py                PDF, DOCX, PPTX et avertissements
  chunking.py                  découpage et identifiants stables
  catalog.py                   catalogue et empreintes de fichiers
  indexing.py                  synchronisation Chroma
  retrieval.py                 recherche hybride et filtres
  generation.py                prompt RAG et validation des citations
  conversations.py             historique JSON local
data/documents/                corpus à fournir (ignoré par Git)
data/chroma/                   index persistant (créé localement)
data/conversations/            historiques locaux
tests/                         documents fictifs générés à la volée
```

## Prérequis et choix des modèles

- Windows, macOS ou Linux ;
- Python 3.11 (Python 3.12 devrait convenir, 3.13 n’est pas ciblé) ;
- [Ollama](https://ollama.com/) installé localement ;
- environ 5 Go libres pour les deux modèles par défaut, avec une marge pour l’index.

Modèles par défaut :

- `qwen2.5:3b` pour la conversation : modèle compact, correctement multilingue et utilisable sur CPU ;
- `bge-m3:latest` pour les embeddings : modèle multilingue adapté au français et à l’anglais.

Ce sont des valeurs prudentes sans supposer de carte graphique puissante. Pour une machine limitée, `qwen2.5:1.5b` réduit la mémoire au prix d’une moins bonne qualité. Pour choisir précisément, relever la RAM, le processeur et le GPU avec PowerShell :

```powershell
Get-CimInstance Win32_ComputerSystem | Select-Object @{N='RAM_GB';E={[math]::Round($_.TotalPhysicalMemory/1GB,1)}}
Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores
Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM
```

## Installation sous PowerShell

Depuis la racine du projet, la procédure automatique recommandée sous Windows est :

```powershell
.\setup_windows.ps1
```

Elle sélectionne explicitement Python x64, crée `.venv-x64`, installe les dépendances et copie la configuration. Équivalent manuel sur la machine examinée :

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv-x64
.\.venv-x64\Scripts\Activate.ps1
python -c "import platform; print(platform.machine())"  # doit afficher AMD64
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
Copy-Item config.example.toml config.toml
```

Installer Ollama depuis son paquet officiel, puis **fermer et rouvrir PowerShell** pour actualiser le `PATH` :

```powershell
winget install --id Ollama.Ollama --exact --scope user
```

Préparer ensuite les modèles une seule fois avec Internet :

```powershell
$ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
& $ollama pull qwen2.5:3b
& $ollama pull bge-m3
& $ollama serve
```

Le chemin explicite évite un problème de `PATH` dans les terminaux déjà ouverts. `ollama serve` est souvent déjà lancé par l’application de bureau ; dans ce cas, ne pas démarrer un second serveur. Vérifier l’installation :

```powershell
python -m s8_assistant.doctor
```

Après l’installation des dépendances et le téléchargement des modèles, le fonctionnement courant peut être hors connexion.

### Cas particulier de Windows ARM64

Le poste examiné utilise Python 3.11 ARM64 par défaut, mais possède aussi Python 3.11 x64 dans `%LOCALAPPDATA%\Programs\Python\Python311`. Chroma et certaines dépendances de Streamlit ne fournissent pas toutes leurs roues Windows ARM64 et essaient alors de compiler pandas, ce qui produit l’erreur `vswhere.exe`/Visual Studio. Utiliser `setup_windows.ps1` ou le chemin x64 explicite ci-dessus ; il n’est pas nécessaire d’installer Visual Studio Build Tools. Cette contrainte concerne la distribution des bibliothèques, pas le code RAG.

## Ajouter les documents et lancer

1. Déposer uniquement les sources de référence utiles dans `data/documents/`. Le dossier `ChatBot/` présent lors de la création du projet n’est ni déplacé ni indexé automatiquement.
2. Lancer l’interface :

```powershell
.\.venv-x64\Scripts\python.exe -m streamlit run app.py
```

3. Ouvrir la section **Gestion locale du corpus**.
4. Renseigner si possible l’année/campagne, le cursus, le type, le statut et la version dans le catalogue.
5. Cliquer sur **Actualiser l’index**. Cette opération est nécessaire après un ajout, une modification, un retrait ou une modification du catalogue.

Une actualisation calcule l’empreinte des fichiers et des métadonnées : les fichiers inchangés ne sont pas réindexés, les anciennes versions sont remplacées et les fichiers retirés disparaissent de Chroma. Un changement du modèle d’embeddings est détecté ; utiliser alors **Reconstruire l’index**. Le même modèle sert toujours à l’indexation et aux questions.

## Formats et qualité documentaire

- **PDF texte** : pris en charge, avec page réelle. Une page sans texte est signalée comme scan potentiel.
- **DOCX** : paragraphes, titres et tableaux ; aucune pagination n’est déduite.
- **PPTX** : texte, tableaux et notes accessibles, avec numéro réel de diapositive.
- **DOC/PPT anciens** : convertir localement avec LibreOffice (`Fichier > Enregistrer sous`) en DOCX/PPTX. Ils ne sont pas faussement déclarés indexés.
- **Scans** : réaliser auparavant un OCR local (par exemple OCRmyPDF/Tesseract), puis vérifier le texte produit.
- **ZIP/XLSX** : hors périmètre de cette première version.

Un fichier vide, chiffré, corrompu ou sans texte exploitable apparaît avec l’état `inexploitable` ou `erreur` et ne fournit aucun passage.

## Configuration

Copier `config.example.toml` vers `config.toml`, puis modifier les chemins, modèles ou seuils. Les variables `OLLAMA_BASE_URL`, `OLLAMA_CHAT_MODEL`, `OLLAMA_EMBEDDING_MODEL` et `S8_CONFIG` peuvent surcharger le fichier.

Pour garantir le mode local, seules les adresses loopback `localhost`, `127.0.0.1` et `::1` sont acceptées pour Ollama, et le client ignore les proxys du système. Chroma reçoit directement les vecteurs locaux : aucune fonction d’embedding cloud n’est configurée.
La télémétrie anonymisée de Chroma est explicitement désactivée et remplacée par une implémentation locale muette : aucun événement ou identifiant de télémétrie n’est produit.

## Tests

```powershell
pytest
```

Les tests créent dans le répertoire temporaire des fichiers nommés `FICTIF_*`; ils ne sont jamais mélangés au corpus réel. Ils couvrent :

- extraction des trois formats et références documentaires ;
- détection d’un PDF/page sans texte ;
- refus d’un DOCX inexploitable ;
- ajout, modification et retrait sans doublon via un double minimal de l’API Chroma ;
- intégration `chromadb.EphemeralClient` lorsqu’une distribution Chroma est disponible (sinon test explicitement ignoré) ;
- réponse sans source et filtrage des citations inventées ;
- refus d’un serveur Ollama non local.

Le faux embedder des tests valide le pipeline, pas la qualité d’un modèle. Un essai réel exige Ollama et les modèles, puis une source de test ou un document réel autorisé.

## Erreurs courantes

- **Ollama indisponible** : lancer `ollama serve`, puis `python -m s8_assistant.doctor`.
- **Modèle manquant** : exécuter la commande `ollama pull` affichée dans ce guide ou adapter `config.toml` à un modèle déjà installé.
- **Corpus vide** : déposer les fichiers dans le chemin exact affiché par l’interface, puis actualiser.
- **Changement d’embeddings** : reconstruire l’index ; des espaces vectoriels issus de modèles différents ne peuvent pas être mélangés.
- **PDF scanné** : l’OCR n’est pas inclus dans ce prototype ; le faire localement avant indexation.
- **Réponse sans citation** : l’interface l’indique et montre séparément les passages consultés. Ne pas considérer cette réponse comme justifiée.

## Limites de cette première version

- Pas d’OCR, de lecture XLSX, d’extraction directe DOC/PPT ni de traitement automatique des archives.
- L’extraction des tableaux PDF dépend du texte restitué par le PDF ; les structures complexes peuvent être aplaties.
- Le classement hybride utilise des heuristiques simples et peut nécessiter un réglage des seuils selon le corpus.
- La détection des contradictions et la demande de précision reposent sur le modèle local ; les sources restent affichées pour contrôle humain.
- L’application explique des documents et ne remplace pas une décision officielle de l’école.
- Le prototype est mono-utilisateur et accessible uniquement sur la machine locale.
