# Automation Flow Studio

Éditeur d'automatisations Home Assistant : un **graphe de nœuds**, un **éditeur
visuel** à formulaires et un **éditeur YAML**, synchronisés dans les deux sens
(schéma → YAML → schéma). Les automatisations peuvent être **lues depuis Home
Assistant** et **écrites dans Home Assistant** ou dans un fichier YAML.

Version : **1.0.6**

---

## 1. Prérequis

| Cible | Ce qu'il faut |
|---|---|
| Conteneur autonome | Docker (`docker.io`) — Compose v2 facultatif |
| Add-on Home Assistant | Home Assistant OS / Supervised |
| Développement local | Python 3.12, `Flask 3.0.3`, `requests 2.32.3`, `PyYAML 6.0.2` |

Depuis un Ubuntu nu :

```bash
sudo apt-get update && sudo apt-get install -y docker.io git
# facultatif, pour `docker compose` :
sudo apt-get install -y docker-compose-v2
```

---

## 2. Installation — conteneur Docker autonome (recommandé)

```bash
git clone https://github.com/noboonone/automation-flow-studio.git
cd automation-flow-studio
./install.sh
```

`install.sh` :

1. copie `env.example` en `.env` (droits `600`) s'il n'existe pas ;
2. crée `./data` (réglages + flux) et `./config` (YAML produit) ;
3. démarre le conteneur avec `docker compose` v2, sinon l'ancien
   `docker-compose` v1, sinon en repli `docker build` + `docker run` —
   il fonctionne donc même là où seul `docker.io` est installé ;
4. attend le démarrage et appelle `/api/health` ;
5. affiche l'URL LAN de l'interface.

L'interface écoute sur **http://\<ip-du-serveur\>:8099/**.

### Variante : `docker compose` manuel

```bash
git clone https://github.com/noboonone/automation-flow-studio.git
cd automation-flow-studio
cp env.example .env && chmod 600 .env
docker compose up -d --build
```

`docker-compose.yml` passe **toutes** les variables `AFS_*` depuis le `.env`
(`${VAR:-défaut}`) : le `.env` est la seule source de vérité.

### Variante : `docker build` + `docker run` (sans compose)

```bash
docker build -t automation-flow-studio:1.0.6 .
docker run -d --name automation-flow-studio --restart unless-stopped \
  -p 8099:8099 \
  -v "$PWD/data:/data" \
  -v "$PWD/config:/config" \
  -e AFS_DEPLOY_MODE=file \
  -e AFS_SYNTAX=modern \
  -e AFS_DATA_DIR=/data \
  -e AFS_OUTPUT_DIR=/config \
  automation-flow-studio:1.0.6
```

Un `.env` complet peut être passé d'un bloc, ce qui garde le jeton Home
Assistant hors de la ligne de commande :

```bash
docker run -d --name automation-flow-studio --restart unless-stopped \
  -p 8099:8099 -v "$PWD/data:/data" -v "$PWD/config:/config" \
  --env-file .env automation-flow-studio:1.0.6
```

> Le code web est **cuit dans l'image** (`COPY app /app/app`) : après toute
> modification des fichiers, il faut **reconstruire** l'image. Seuls `/data`
> et `/config` sont des volumes.

---

## 3. Installation — add-on Home Assistant

### A. Add-on local (le plus simple)

1. Copiez le dossier `automation-flow-studio/` dans `addons/` de votre
   installation HA (Samba, SSH ou l'add-on *File editor*).
2. Paramètres → Modules complémentaires → Boutique → ⋮ → **Vérifier les mises à jour**.
3. *Automation Flow Studio* apparaît en haut de la boutique → **Installer**.
4. Démarrez-le : une icône **Flow Studio** s'ajoute à la barre latérale.

En add-on, l'accès à Home Assistant passe par le jeton du Supervisor : rien à
configurer — l'écran d'installation et les Réglages ne demandent **ni URL ni
jeton** depuis 1.0.7, la paire `http://supervisor/core/api` + jeton Supervisor
étant utilisée automatiquement. L'interface est servie par l'ingress (aucun
port à ouvrir) et `AFS_DEPLOY_MODE` vaut `api` par défaut (écriture directe
dans HA).

### B. Dépôt d'add-ons GitHub

1. Poussez le contenu du dépôt (avec `repository.yaml` à la racine) — c'est
   déjà le cas ici.
2. Boutique → ⋮ → **Dépôts** → collez `https://github.com/noboonone/automation-flow-studio`
   → Ajouter → installez *Automation Flow Studio*.

L'URL publiée dans la boutique est celle de `config.yaml` (`url:`), qui doit
pointer sur le dépôt réel.

---

## 4. Première connexion

Au premier démarrage, si aucun compte n'existe, l'application affiche un
**écran d'installation** (`/setup`) :

1. création de l'identifiant et du mot de passe ;
2. **en conteneur autonome seulement** : URL de l'API Home Assistant
   (`http://<ip>:8123/api` — le `/api` final est obligatoire, l'écran le
   signale) et **jeton d'accès longue durée**, ou les deux champs vides pour
   éditer sans connexion ; **en add-on ces deux champs n'existent pas**, le
   Supervisor fournit URL et jeton ;
3. **test de connexion** au moment de l'enregistrement.

L'écran se verrouille ensuite : dès qu'un compte existe, `/setup` répond
**403** et l'accès passe par la **page de connexion** (cookie de session
`afs_session`, HttpOnly, 30 jours).

Tout est enregistré dans `<AFS_DATA_DIR>/settings.json` (**droits 600**, donc
dans le volume `/data`, qui survit à une reconstruction de l'image). Le mot de
passe y est **haché** (PBKDF2-SHA256, 200 000 itérations) et le jeton n'est
**jamais** renvoyé par l'API (seulement « posé / non posé »).

Le bouton **⚙ Réglages** de la barre du haut permet de changer l'URL HA, le
jeton, l'identifiant ou le mot de passe sans toucher au serveur.

> Pour rendre l'installation et les réglages modifiables en ligne alors qu'un
> `.env` est fourni : videz `AFS_AUTH_*` et `AFS_HA_*` du `.env`, puis recréez
> le conteneur. Un champ gagné par l'environnement le gagne pour de bon.

---

## 5. Options

Toutes les variables se posent dans `.env` (conteneur) ou dans les options de
l'add-on ; en add-on, une option absente du `schema` de `config.yaml` est
silencieusement ignorée.

| Variable | Défaut | Rôle |
|---|---|---|
| `AFS_DEPLOY_MODE` | `file` (conteneur) / `api` (add-on) | `api` = écrit dans HA via l'API, `file` = écrit un YAML |
| `AFS_SYNTAX` | `modern` | `modern` (`triggers`/`conditions`/`actions`) ou `legacy` (`platform`/`service`) |
| `AFS_HEAD_CONDITIONS` | `false` | regroupe les conditions en tête d'automatisation |
| `AFS_OUTPUT_FILE` | `automations_flow_studio.yaml` | nom du fichier écrit |
| `AFS_OUTPUT_DIR` | `/config` | dossier de sortie **dans le conteneur** |
| `AFS_OUTPUT_DIR_HOST` | `./config` | dossier de l'hôte monté sur `/config` (compose / `install.sh`) |
| `AFS_AUTO_RELOAD` | `true` | recharge les automatisations après écriture |
| `AFS_DATA_DIR` | `/data` | réglages + flux (volume) |
| `AFS_PORT` | `8099` | port d'écoute |
| `AFS_LOG_LEVEL` | `info` | verbosité |
| `AFS_AUTH_USER` / `AFS_AUTH_PASSWORD` | vide | compte, **prioritaire** sur `settings.json` (les deux doivent être posées) |
| `AFS_HA_URL` / `AFS_HA_TOKEN` | vide | HA distant, **prioritaire** sur `settings.json` (le jeton reste côté serveur) |
| `AFS_SETTINGS_FILE` | `<AFS_DATA_DIR>/settings.json` | emplacement du fichier de réglages (tests) |

`.env` ne doit **jamais** être committé : il porte le jeton Home Assistant et le
mot de passe. Il est déjà listé dans `.gitignore`.

---

## 6. Mise à jour

```bash
cd automation-flow-studio
git pull
./install.sh          # reconstruit l'image et redémarre le conteneur
```

`data/` (réglages, flux) et `config/` (YAML produit) sont des volumes montés :
ils ne sont pas touchés par la reconstruction. Les automatisations créées dans
Home Assistant ne dépendent pas de l'application.

## 7. Sauvegarde / restauration

Tout l'état tient dans deux dossiers du dépôt local :

| Dossier | Contenu |
|---|---|
| `data/` | `settings.json` (compte haché + URL/jeton HA) et `data/flows/*.json` |
| `config/` | YAML produit en mode `file` |

```bash
tar czf afs-sauvegarde-$(date +%F).tar.gz data config .env
# restauration : replacer les deux dossiers et le .env, puis ./install.sh
```

## 8. Dépannage

| Symptôme | Cause / remède |
|---|---|
| Page blanche, `/`, `/style.css`, `/app.js` en **404**, `/api/health` OK | Le code web n'est pas trouvé : `WEB_DIR` doit valoir `<app>/web` (bug corrigé, ne pas le réintroduire) |
| `/api/*` répond **401 `login_required`** | Aucune session : passez par `/` → `/login` |
| **405 Method Not Allowed** ou **502** en mode `api` | `AFS_HA_URL` ne se termine pas par `/api` |
| Le conteneur ne voit pas vos modifications | Le web est cuit dans l'image : `docker build` puis `docker rm -f` + `docker run` |
| Bouton/élément disparu malgré un `git pull` | Cache navigateur : `Ctrl+Shift+R` |
| `404` sur une automatisation listée | Entité **orpheline** (registre sans configuration) : l'app la signale « non chargeable » |

## 9. Structure du projet

```
app/main.py          routes Flask, VERSION, garde d'authentification
app/parser.py        YAML Home Assistant  ->  schéma (flux)
app/compiler.py      schéma  ->  YAML Home Assistant
app/ha.py            client Home Assistant (URL + jeton relus à chaque requête)
app/settings.py      fusion env / settings.json (PBKDF2, session)
app/storage.py       persistance des flux (data/flows/*.json)
app/web/             index.html, app.js, graph.js, defs.js, style.css,
                     login.html, setup.html
Dockerfile           image (python:3.12-alpine)
run.sh               entrée du conteneur (options d'add-on ou variables d'env)
docker-compose.yml   déploiement compose (toutes les AFS_* depuis .env)
install.sh           installation / mise à jour, un seul point d'entrée
env.example          modèle de configuration (à copier en .env)
config.yaml          manifeste de l'add-on Home Assistant
repository.yaml      manifeste du dépôt d'add-ons
```

## 10. Sécurité

- L'interface est servie en **HTTP clair** : à réserver au réseau local, ou à
  placer derrière un reverse proxy TLS.
- Le port **8099** est publié sur toutes les interfaces ; l'authentification
  le protège, mais vérifiez `auth_required` via `/api/config` après chaque
  mise à jour.
- `/api/health` reste ouvert sans session (watchdog et test de démarrage).
- Le jeton Home Assistant ne quitte jamais le serveur et n'est jamais renvoyé
  par l'API.

## Licence

Usage privé.

## Avertissement

Fourni « en l'état », à titre expérimental, **sans aucune garantie**, expresse ou implicite — y compris de fonctionnement, de qualité marchande, d'absence d'erreur ou d'adéquation à un usage particulier. Aucune assistance, correction ni mise à jour n'est garantie.

**L'auteur décline toute responsabilité** pour tout dommage direct ou indirect, corporel ou matériel, perte de données, panne, sinistre, surconsommation d'énergie ou dégradation d'un équipement (climatiseur, pompe à chaleur, chauffage, prise ou relais connecté, etc.) résultant de l'installation, de l'utilisation, de la modification ou de l'impossibilité d'utiliser ce logiciel.

Ce logiciel peut **piloter des équipements physiques** et modifier des réglages dans Home Assistant ou dans des services tiers. Vous êtes seul responsable de sa configuration et de sa supervision, de vos sauvegardes, du respect des conditions d'utilisation des services tiers et des règles de sécurité applicables à vos équipements. Testez toujours dans un environnement non critique avant tout usage réel.

En installant, en copiant ou en utilisant ce logiciel, vous acceptez ces conditions et l'utilisez **à vos propres risques et sous votre seule responsabilité**.
