# Noboon — add-on Home Assistant

Panneau latéral de planification horaire, multi-entités.
Même approche que Flow Studio : add-on à ingress, aucun port publié, panneau dans la barre latérale.
Slug Supervisor inchangé (`plannings_ha`) : renommer l'add-on ne change ni l'URL de dépôt ni le dossier.

## Aperçu

![Panneau Noboon — grille semaine 7 jours × 24 h, tuiles par entité et liste des plannings](docs/apercu-plannings.png)

## Ce que ça fait

- **Un planning peut contenir plusieurs entités** (clim, prises/interrupteurs, lumières,
  ventilateurs, chauffe-eau, humidificateurs, `input_boolean`) : ajout / retrait depuis la
  page, et chaque entité garde ses propres créneaux.
- **Un planning neuf démarre vide** : « Nouveau » ne lie aucune entité (ajout explicite après).
- **Activation par planning** : chaque ligne de la liste porte sa case actif/inactif ; activer un
  planning ne désactive plus les autres, et sélectionner un planning ne l'active pas.
- **Planning de la semaine** en tuiles heure par heure (7 jours × 24 h). Une tuile qui porte
  plusieurs entités affiche une bande par entité, chacune à sa couleur.
- **Créneaux au quart d'heure** : chaque créneau démarre à 00, 15, 30 ou 45 ; le moteur
  applique l'action à partir de ce moment-là (rien n'est envoyé avant).
- Clic sur une tuile → **page du créneau** : choix de l'entité, heure de début, on/off,
  chauffage, froid, ventilation, déshumidification, auto, + consigne de température,
  vitesse de ventilation, preset.
- **Une couleur par entité** (palette auto sans doublon + sélecteur de couleur persisté en base).
- **Liste des plannings sauvegardés** sous la grille : clic = rappel du planning pour
  ajouter ou supprimer des actions, avec pastilles de couleur des entités.
- Raccourcis : appliquer le réglage à toute la journée, ou à tous les jours pour cette heure.
- **Thème Home Assistant suivi** : les couleurs de l'interface sont lues dans le thème HA
  actif (clair ou sombre), y compris après un changement de thème à chaud.
- **Moteur** avec deux verrous de sécurité :
  - `engine_enabled` **désactivé par défaut** (bouton « Démarrer le moteur ») ;
  - `dry_run` **activé par défaut** : tout est journalisé `[SIMULATION]` sans appeler HA.
- **Switch par planning** : à chaque sauvegarde, le planning crée / renomme / supprime son
  `input_boolean.planning_ha_<nom>` (renommage = suppression + recréation, l'`entity_id`
  suit le nom). Supprimer le planning supprime le switch. Le moteur **ignore un planning
  dont le switch est off** — c'est le point de coupure pour les automatisations
  (ex. Tempo rouge : `input_boolean.turn_off` sur le planning concerné). Repasser le
  switch à on reprend immédiatement le créneau en cours. HA injoignable = on laisse passer.

## Sécurité

- Aucune écriture HA tant que le mode réel n'est pas activé explicitement (double confirmation).
- Un créneau vide ne fait rien : le planning ne « rattrape » jamais une heure non définie.
- Un seul appel par changement de créneau (mémoire en process) ; les re-applications
  au redémarrage réécrivent la même consigne, ce qui est idempotent côté clim.
- Stockage : `/data/planning.db` (SQLite). Supprimer l'add-on n'efface pas HA.

## Installation

### A. Dépôt d'add-ons (comme Flow Studio)
1. Pousser ce dossier dans un dépôt git `plannings-ha` (avec `repository.json` à la racine).
2. HA → Paramètres → Modules complémentaires → Boutique → ⋮ → Dépôts → ajouter l'URL.
3. Installer « Noboon », démarrer. Le panneau apparaît dans la barre latérale.

### B. Add-on local
1. Copier le dossier `plannings-ha/` dans `/addons/` de HAOS
   (module Samba ou SSH, mode avancé activé).
2. Boutique → ⋮ → « Vérifier les mises à jour » → l'add-on apparaît en local → Installer.

## Développement / simulation

Aucune dépendance : Python 3 stdlib seulement (image `python:3.12-alpine`).

```
python3 tests/sim.py          # 75 tests : API, quart d'heure, multi-entités, couleurs, helpers, moteur, ingress
```

`tests/mock_ha.py` simule une instance HA (2 clims, prises, lumière, ventilateur) et son
WebSocket `/api/websocket` (helpers `input_boolean`) ;
`tests/sim.py` lance le mock + l'app et vérifie que le mode simulation n'émet
**aucun** appel HA alors que le mode réel émet bien `set_hvac_mode`,
`set_temperature`, `set_fan_mode`.

## Variables d'environnement (injectées par Supervisor)

- `SUPERVISOR_TOKEN` + base `http://supervisor/core/api` (par défaut, grâce à
  `homeassistant_api: true`).
- Surcharges hors add-on : `PLANNING_HA_URL`, `PLANNING_HA_TOKEN`, `PLANNING_DATA_DIR`,
  `PLANNING_PORT`.

## Avertissement

Fourni « en l'état », à titre expérimental, **sans aucune garantie**, expresse ou implicite — y compris de fonctionnement, de qualité marchande, d'absence d'erreur ou d'adéquation à un usage particulier. Aucune assistance, correction ni mise à jour n'est garantie.

**L'auteur décline toute responsabilité** pour tout dommage direct ou indirect, corporel ou matériel, perte de données, panne, sinistre, surconsommation d'énergie ou dégradation d'un équipement (climatiseur, pompe à chaleur, chauffage, prise ou relais connecté, etc.) résultant de l'installation, de l'utilisation, de la modification ou de l'impossibilité d'utiliser ce logiciel.

Ce logiciel peut **piloter des équipements physiques** et modifier des réglages dans Home Assistant ou dans des services tiers. Vous êtes seul responsable de sa configuration et de sa supervision, de vos sauvegardes, du respect des conditions d'utilisation des services tiers et des règles de sécurité applicables à vos équipements. Testez toujours dans un environnement non critique avant tout usage réel.

En installant, en copiant ou en utilisant ce logiciel, vous acceptez ces conditions et l'utilisez **à vos propres risques et sous votre seule responsabilité**.
