# Plannings HA — dépôt d'add-ons Home Assistant

Un seul dépôt d'add-ons Home Assistant, trois modules.

| Dossier | Add-on | Description |
|---|---|---|
| `plannings-ha/` | Plannings HA | Planification horaire multi-entités, panneau latéral |
| `automation-flow-studio/` | Automation Flow Studio | Éditeur d'automations (graphe, visuel, YAML) |
| `daikin-thermostat-card/` | Daikin Thermostat Card | Carte Lovelace Better Daikin Thermostat (cadran + modes) |

## Installation

1. HA → Paramètres → Modules complémentaires → Boutique → menu (3 points) → Dépôts.
2. Ajouter l'URL : `https://github.com/noboonone/plannings-ha`
3. Installer l'add-on voulu, puis « Vérifier les mises à jour » pour le mettre à jour.

Le module Daikin est un installeur : il copie la carte dans `/config/www` et enregistre
la ressource Lovelace, puis s'arrête (`startup: once`, `boot: manual`). Le bouton « Démarrer »
le rejoue après une restauration.

## Avertissement

Fourni « en l'état », à titre expérimental, **sans aucune garantie**, expresse ou implicite — y compris de fonctionnement, de qualité marchande, d'absence d'erreur ou d'adéquation à un usage particulier. Aucune assistance, correction ni mise à jour n'est garantie.

**L'auteur décline toute responsabilité** pour tout dommage direct ou indirect, corporel ou matériel, perte de données, panne, sinistre, surconsommation d'énergie ou dégradation d'un équipement (climatiseur, pompe à chaleur, chauffage, prise ou relais connecté, etc.) résultant de l'installation, de l'utilisation, de la modification ou de l'impossibilité d'utiliser ce logiciel.

Ces modules peuvent **piloter des équipements physiques** et modifier des réglages dans Home Assistant ou dans des services tiers. Vous êtes seul responsable de leur configuration et de leur supervision, de vos sauvegardes, du respect des conditions d'utilisation des services tiers et des règles de sécurité applicables à vos équipements. Testez toujours dans un environnement non critique avant tout usage réel.

En installant, en copiant ou en utilisant ces logiciels, vous acceptez ces conditions et les utilisez **à vos propres risques et sous votre seule responsabilité**.
