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
