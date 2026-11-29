# Daikin Thermostat Card (add-on installeur)

Ce module n'execute aucun service : il installe la carte Lovelace
**Better Daikin Thermostat** puis s'arrete.

## Ce qu'il fait au demarrage

1. Copie `better-daikin-thermostat.js` dans `/config/www/`.
2. Enregistre la ressource Lovelace `/local/better-daikin-thermostat.js`
   (type module) si elle n'existe pas deja.
3. Se termine (code 0) : l'etat "Arrete" est normal.

## Utilisation dans un tableau de bord

```yaml
type: custom:better-daikin-thermostat
entity: climate.salon
name: Salon
show_fan: false
show_swing: false
show_preset: false
```

Recharger le navigateur (Ctrl+F5) apres l'installation.

## Options

| Option | Defaut | Role |
|---|---|---|
| `resource_url` | `/local/better-daikin-thermostat.js` | URL enregistree comme ressource Lovelace |

Si l'enregistrement echoue (Supervisor indisponible), le journal de l'add-on
donne la ligne a ajouter a la main dans Parametres -> Tableaux de bord -> Ressources.

## Avertissement

Fourni « en l'état », à titre expérimental, **sans aucune garantie**, expresse ou implicite — y compris de fonctionnement, de qualité marchande, d'absence d'erreur ou d'adéquation à un usage particulier. Aucune assistance, correction ni mise à jour n'est garantie.

**L'auteur décline toute responsabilité** pour tout dommage direct ou indirect, corporel ou matériel, perte de données, panne, sinistre, surconsommation d'énergie ou dégradation d'un équipement (climatiseur, pompe à chaleur, chauffage, prise ou relais connecté, etc.) résultant de l'installation, de l'utilisation, de la modification ou de l'impossibilité d'utiliser ce logiciel.

Ce logiciel peut **piloter des équipements physiques** et modifier des réglages dans Home Assistant ou dans des services tiers. Vous êtes seul responsable de sa configuration et de sa supervision, de vos sauvegardes, du respect des conditions d'utilisation des services tiers et des règles de sécurité applicables à vos équipements. Testez toujours dans un environnement non critique avant tout usage réel.

En installant, en copiant ou en utilisant ce logiciel, vous acceptez ces conditions et l'utilisez **à vos propres risques et sous votre seule responsabilité**.
