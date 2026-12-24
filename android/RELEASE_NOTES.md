# Blink2Temp 0.1.9

La courbe ne montre plus que des températures réellement mesurées, et le réveil des caméras fonctionne enfin.

## Ordinateur et Android

- **Valeurs aberrantes écartées** de la courbe, des statistiques et des
  cartes, ainsi que du CSV sur ordinateur. Il y en avait deux sortes : les
  valeurs impossibles, comme les -98 °F relevés autour d'un changement de
  piles, et celles que Blink répète tant qu'une caméra est hors ligne. Les
  29 °C d'un après-midi au soleil se prolongeaient ainsi jusqu'au milieu de la
  nuit. L'historique garde les valeurs brutes, et la courbe s'interrompt après
  six heures sans mesure.
- **Caméra hors ligne** : sa carte garde la dernière vraie mesure, avec l'heure
  de cette mesure.
- **Relevé conservé** si le réseau tombe juste après le réveil d'une caméra.

## Ordinateur

- **Réveil des caméras réparé** : une espace en trop à la fin du nom de la
  caméra dans Blink suffisait à le faire échouer à chaque fois. Si l'option est
  cochée, des photos seront donc réellement prises, au plus une fois par heure
  en relève planifiée : pensez à la pile.
- **Ligne de commande** : `--reset-db` efface vraiment la base ; `--loop 15`,
  `-f` et `--no-align` l'emportent sur `config.json` ; une tâche planifiée de
  90 minutes n'est plus ramenée à une heure.
- **Première connexion** : sans session enregistrée, les identifiants Blink
  sont demandés dans la console. Une relève automatique n'attend jamais de
  réponse.
- **Mise à jour** : quand GitHub ne répond pas, la page le dit au lieu
  d'annoncer « à jour », et cesse de l'interroger sans relâche.
- **Page web** : la synthèse porte sur la période affichée, la courbe ne
  déborde plus sur les axes, et un nom de caméra avec une apostrophe ne bloque
  plus sa case à cocher.
- **Seconde fenêtre** : si le port est déjà pris, le programme le signale et
  s'arrête, au lieu de tourner en double.
- **Journal** limité à 1 Mo.

## Android

- Une caméra momentanément absente n'est plus décochée.
- `versionCode` 10 pour autoriser l'installation par-dessus la 0.1.8.

## Vérification

- Tests Python et bundles reconstruits par GitHub Actions.
- APK et AAB signés avec la même clé que gpx2elev.
- Chaque fichier publié possède son empreinte SHA-256 dans `SHA256SUMS.txt`.
