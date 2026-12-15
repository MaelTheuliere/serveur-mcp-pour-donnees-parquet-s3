# serveur-mcp-pour-donnees-parquet-s3

> **Projet non officiel.** Ce code n'est ni produit, ni maintenu, ni validé par l'ANSADE. Il redistribue
> des données publiques ; la référence reste l'annuaire publié par l'ANSADE.

Serveur **MCP** (Model Context Protocol) qui expose à des LLM les données publiques de l'*Annuaire des
statistiques sociodémographiques 2025* publié par l'ANSADE (Mauritanie). Construit sur le modèle de
[InseeFrLab/McpDiffusion](https://github.com/InseeFrLab/McpDiffusion) (FastMCP 4, uv, Docker, Kubernetes
sur SSPCloud), à une différence près : **la source est un fichier parquet sur S3**, pas une API.

Le parquet est lu une fois au démarrage (S3, HTTPS ou disque), copié dans une base **DuckDB en mémoire**,
puis la base est verrouillée (pas d'accès fichier, pas d'extension, configuration figée). Aucun
Elasticsearch, aucune dépendance réseau après le démarrage.

## Données attendues

Une ligne par cellule de tableau publié (format long) :

| colonne | type | exemple |
|---|---|---|
| `chapitre` | str | Démographie |
| `tableau` | str | `1.2`, `2.13A` |
| `titre`, `page`, `source` | str, int, str | |
| `ligne_groupe`, `ligne` | str | Population urbaine / Masculine |
| `colonne_groupe`, `colonne` | str | Filles |
| `periode` | str | `2024`, `2023-2024` |
| `valeur` | float, null | 329238.0 |
| `valeur_publiee` | str | `329 238`, `-`, `ND`, `NS` |
| `unite`, `note` | str | `%`, `‰` |

Le serveur refuse de démarrer si une de ces colonnes manque.

## Outils MCP

| Outil | Rôle |
|---|---|
| `list_tables` | Catalogue des tableaux (filtre par chapitre, mots du titre). |
| `search_annuaire` | Recherche plein texte (sans accents) dans titres **et** libellés de lignes/colonnes ; renvoie les libellés trouvés, à réutiliser en filtre. |
| `describe_table` | Lignes, colonnes, groupes, périodes, unités et notes d'un tableau, dans l'ordre publié. |
| `get_observations` | Valeurs d'un tableau filtrées par ligne / colonne / période (insensible casse + accents). |
| `query_sql` | SQL DuckDB en lecture seule sur `annuaire` et `tableaux` (une requête SELECT, temps limité). Désactivable : `ENABLE_SQL_TOOL=false`. |

Parcours type pour un LLM : `search_annuaire` → `describe_table` → `get_observations`.

Route HTTP annexe : `GET /health` (sonde Kubernetes).

## Développement local

```bash
uv sync
```

```bash
cp .env.example .env   # puis renseigner DATA_URI (un chemin local suffit)
```

```bash
uv run python -m mcpannuaire.server
```

Le serveur écoute sur `http://localhost:8000/mcp`.

```bash
uv run pytest -q
```

## Configuration

Toutes les variables se lisent dans l'environnement (ou `.env`).

| Variable | Défaut | Rôle |
|---|---|---|
| `DATA_URI` | *(obligatoire)* | `s3://bucket/chemin.parquet`, `https://...` ou chemin local |
| `S3_ENDPOINT` / `AWS_S3_ENDPOINT` | `minio.lab.sspcloud.fr` | Endpoint S3 (sans schéma accepté) |
| `S3_ANONYMOUS` | `false` | Lecture anonyme (objet public) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | — | Identifiants S3 si l'objet est privé |
| `S3_REGION` / `AWS_DEFAULT_REGION` | `us-east-1` | |
| `ALLOWED_HOSTS` | `["*"]` | Hosts acceptés (en-tête `Host`) — à fixer en production |
| `ALLOWED_ORIGINS` | `[]` | Origines navigateur autorisées |
| `TRUSTED_PROXY_HOSTS` | `["127.0.0.1"]` | Pairs dont `X-Forwarded-For` est cru |
| `ENABLE_SQL_TOOL` | `true` | Expose `query_sql` |
| `QUERY_TIMEOUT_SECONDS` | `10` | Durée max d'une requête |
| `DUCKDB_THREADS`, `DUCKDB_MEMORY_LIMIT` | `2`, `512MB` | |
| `RATE_LIMIT_MAX_REQUESTS`, `RATE_LIMIT_WINDOW_MINUTES` | `100`, `1` | Limite par client |
| `LOG_LEVEL` | `INFO` | |

Dans un service Onyxia (VSCode, Jupyter…), `AWS_S3_ENDPOINT` et les `AWS_*` sont déjà injectés : seul
`DATA_URI` est à définir.

## Déploiement sur SSPCloud

### 1. Déposer le parquet sur MinIO

Le plus simple et le plus robuste : le placer dans votre dossier **`diffusion/`**, lisible publiquement.
Le pod n'a alors besoin d'aucun identifiant (les jetons SSPCloud des services Onyxia expirent).

```bash
mc cp annuaire.parquet s3/<votre-user>/diffusion/annuaire/annuaire_sociodemographique_2025.parquet
```

Si le fichier doit rester privé, voir l'étape 3 bis.

### 2. Publier l'image

Poussez le dépôt sur GitHub : `.github/workflows/main.yml` lance ruff + pytest puis publie
`ghcr.io/maeltheuliere/serveur-mcp-pour-donnees-parquet-s3:main`, l'image déjà indiquée dans
`k8s/1_deployment.yaml`. Le dépôt étant privé, rendez le package public (page du package → *Package settings*
→ *Change visibility*) ou ajoutez un `imagePullSecret` au Deployment.

### 3. Appliquer les manifestes

Depuis un service SSPCloud ayant `kubectl` (ex. VSCode avec le rôle *admin* sur le namespace) :

1. Dans `k8s/0_config.yaml`, renseigner `DATA_URI` et le host dans `ALLOWED_HOSTS`.
2. Dans `k8s/3_ingress.yaml`, choisir un sous-domaine libre de `lab.sspcloud.fr` (le même que `ALLOWED_HOSTS`).

```bash
kubectl apply -f k8s/
```

```bash
kubectl rollout status deployment/mcp-annuaire
```

```bash
curl https://mcp-annuaire.mtheulixre.lab.sspcloud.fr/health
```

### 3 bis. Fichier privé

Créer le secret sans l'écrire dans le dépôt, mettre `S3_ANONYMOUS: "false"` dans la ConfigMap et
décommenter le bloc `secretRef` du Deployment. Utilisez de préférence un compte de service MinIO
(clé non expirante) plutôt que les jetons temporaires d'Onyxia.

```bash
kubectl create secret generic mcp-annuaire-s3 --from-literal=AWS_ACCESS_KEY_ID=... --from-literal=AWS_SECRET_ACCESS_KEY=...
```

### Mettre à jour les données

Les données sont chargées au démarrage. Après avoir remplacé le parquet sur S3 :

```bash
kubectl rollout restart deployment/mcp-annuaire
```

## Connecter un client MCP

URL : `https://mcp-annuaire.mtheulixre.lab.sspcloud.fr/mcp` (transport *streamable HTTP*).

Claude Code :

```bash
claude mcp add --transport http annuaire https://mcp-annuaire.mtheulixre.lab.sspcloud.fr/mcp
```

## Structure

```
src/mcpannuaire/
├── server.py              # FastMCP, middlewares (erreurs, rate limit, timing, logs), /health
├── settings.py            # configuration (pydantic-settings)
├── lifespan.py            # chargement du parquet au démarrage
├── dependencies.py        # injection du service dans les outils
├── models.py              # schémas de sortie
├── services/
│   ├── loader.py          # lecture S3 / HTTPS / disque, contrôle du schéma
│   └── annuaire_service.py# DuckDB en mémoire, verrouillé ; toutes les requêtes
└── tools/                 # un fichier par famille d'outils
k8s/                       # ConfigMap, Deployment, Service, Ingress
```

## Sécurité de `query_sql`

- une seule instruction, de type SELECT (vérifié par le parseur DuckDB) ;
- `enable_external_access=false` puis `lock_configuration=true` : ni lecture/écriture de fichiers, ni
  `ATTACH`, ni `INSTALL`, ni réactivation ;
- interruption au-delà de `QUERY_TIMEOUT_SECONDS`, nombre de lignes renvoyées plafonné, mémoire limitée.
