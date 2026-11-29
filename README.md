# Noboon HA — dépôt d'add-ons Home Assistant

Un seul depot d'add-ons Home Assistant, trois modules.

| Dossier | Add-on | Description |
|---|---|---|
| `plannings-ha/` | Noboon | Planification horaire multi-entites, panneau lateral |
| `automation-flow-studio/` | Automation Flow Studio | Editeur d'automations (graphe, visuel, YAML) |
| `daikin-thermostat-card/` | Daikin Thermostat Card | Carte Lovelace Better Daikin Thermostat (cadran + modes) |

## Installation

1. HA -> Parametres -> Modules complementaires -> Boutique -> menu (3 points) -> Depots.
2. Ajouter l'URL : `https://github.com/noboonone/plannings-ha`
3. Installer l'add-on voulu, puis "Verifier les mises a jour" pour le mettre a jour.

Le module Daikin est un installeur : il copie la carte dans `/config/www` et enregistre
la ressource Lovelace, puis s'arrete (startup: once, boot: manual). Le bouton Demarrer
le rejoue apres une restauration.

## Avertissement

Fourni en l'etat, sans garantie. Voir DISCLAIMER.md.
