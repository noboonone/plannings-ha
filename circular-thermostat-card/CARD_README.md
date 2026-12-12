# Circular Thermostat Card

Carte Lovelace personnalisée pour Home Assistant : un cadran circulaire façon « Better Thermostat UI », avec en plus les **boutons de sélection de mode** (Chauffage, Climatisation, Ventilation, Déshumidification, Auto, Éteint).

Compatible avec **n'importe quelle entité `climate.*`**, notamment l'intégration officielle **Daikin Onecta** (pompe à chaleur / climatiseur).

## Aperçu

- Cadran circulaire avec dégradé de couleur selon le mode (chaud / froid / déshumidification / ventilation / auto)
- Grande température ambiante, consigne réglable par `+` / `-` et par glissement sur le cadran
- Rangée de boutons de mode, limitée aux modes réellement supportés par l'entité
- Actions en cours (chauffage, refroidissement, dégivrage, préchauffage…) affichées sous la température
- Clic sur le titre ou l'icône « ⋮ » : ouverture de la fenêtre *more-info* standard
- Bandeau d'alerte si l'entité est introuvable ou indisponible
- Aucune dépendance : un seul fichier JavaScript, rendu en Shadow DOM

## Installation

1. Copier `circular-thermostat.js` dans le dossier `config/www/` de Home Assistant.
2. Ajouter la ressource dans **Paramètres → Tableaux de bord → Ressources** :

   ```
   URL : /local/circular-thermostat.js
   Type : JavaScript module
   ```

   (ou en YAML dans votre configuration Lovelace :)

   ```yaml
   resources:
     - url: /local/circular-thermostat.js
       type: module
   ```

3. Ajouter la carte à un tableau de bord.

## Configuration

```yaml
type: custom:circular-thermostat
entity: climate.salon
name: Salon          # facultatif, défaut : friendly_name
show_fan: true       # facultatif, rangée vitesse de ventilation (défaut : false)
show_swing: true     # facultatif, rangée oscillation / swing (défaut : false)
show_preset: true    # facultatif, rangée presets (défaut : false)
show_glow: true      # facultatif, halo lumineux derrière le cadran (défaut : false)
send_delay: 2000     # facultatif, délai d'envoi en ms après la dernière tape (défaut : 2000)
```

| Option | Type | Défaut | Description |
|---|---|---|---|
| `entity` | string | — | Entité `climate.*` à piloter (obligatoire) |
| `name` | string | friendly_name | Libellé affiché dans l'en-tête |
| `show_fan` | bool | `false` | Affiche la sélection de vitesse de ventilation (`fan_modes`) |
| `show_swing` | bool | `false` | Affiche la sélection d'oscillation verticale et horizontale (`swing_modes`, `swing_horizontal_modes`) |
| `show_preset` | bool | `false` | Affiche la sélection de preset (`preset_modes`) |
| `show_glow` | bool | `false` | Halo lumineux (radial gradient) derrière le cadran |
| `send_delay` | number | `2000` | Millisecondes d'attente après la dernière tape +/- avant l'envoi de la consigne (debounce) |

Les contrôles s'adaptent à ce que l'entité expose : si `climate.*` ne déclare pas `FAN_MODE`, `SWING_MODE` ou `PRESET_MODE`, la rangée correspondante n'est pas proposée.

## Compatibilité

Testée avec l'intégration **Daikin Onecta** de Home Assistant. Aucun code spécifique à Daikin n'est utilisé : toute entité `climate.*` exposant `target_temperature`, `current_temperature`, `hvac_modes` et `target_temp_step` fonctionne.

## Avertissement

Ce logiciel est fourni en l'état, sans garantie d'aucune sorte. L'auteur décline toute responsabilité en cas de dommage, de perte de données ou de dysfonctionnement lié à son utilisation, y compris sur des équipements physiques pilotés via Home Assistant. Voir [DISCLAIMER.md](DISCLAIMER.md).
