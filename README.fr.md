# FiiO AIR AMP pour Home Assistant

[English guide](README.md) · [Installation](#installation) · [Mises à jour](#mises-à-jour) · [Veille infrarouge](docs/infrared.fr.md) · [Journal des versions](CHANGELOG.md)

Pilote le volume, la sourdine et les entrées du FiiO AIR AMP sur ton réseau
local, sans cloud ni compte. Ajoute la veille et le réveil avec un émetteur
infrarouge. Une tuile facultative affiche le morceau en cours dans Apple Maison.

Ce projet est indépendant. Il n’est pas affilié à FiiO.

## Ce que tu peux faire

| | Home Assistant | App Maison | Télécommande du Centre de contrôle |
| --- | --- | --- | --- |
| Régler le volume avec un curseur | Oui | Non, Maison n’en propose pas | Non |
| Monter et baisser le volume | Oui | Non | Touches de volume de l’iPhone |
| Couper le son | Oui | Bouton de la tuile si l’infrarouge est désactivé | Oui |
| Choisir l’une des sept entrées | Oui | Oui | Gauche et droite |
| Voir le titre et l’artiste | Oui | Oui, sous le nom de la tuile | Non |
| Voir la pochette | Oui | Non | Non |
| Lecture, pause, suivant | Avec moOde ou un lecteur associé | Non | Oui, avec moOde ou un lecteur associé |
| Veille et réveil | Avec l’option infrarouge | Bouton d’alimentation avec cette option | Non vérifié |

Les colonnes Apple décrivent la [tuile de cette intégration](#apple-maison).

## Installation

Il faut Home Assistant 2026.10 ou plus récent et une adresse IPv4 locale fixe
pour l’ampli. **Ampli déjà configuré ?** Consulte les [mises à jour](#mises-à-jour)
pour conserver ton entrée et ton jumelage Apple Maison.

<!-- ha-marketplace:exclude-start -->

### 1. Installer depuis Home Assistant

[![Ouvrir FiiO AIR AMP dans le Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=geoffrays&repository=ha-fiio-air-amp&category=integration)

Depuis Home Assistant 2026.11, le [Marketplace](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)
est intégré. Avec un compte administrateur, ouvre le lien sur la bonne instance,
connecte GitHub si demandé et confirme l’ajout du dépôt. Sélectionne **FiiO AIR AMP
→ Installer** et vérifie la version stable proposée.

Tu peux aussi passer par **Paramètres → Marketplace → Ajouter grâce à un lien**
et saisir `geoffrays/ha-fiio-air-amp`. Si le type est demandé, choisis **Intégration**.

**Home Assistant 2026.10** utilise encore [HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=geoffrays&repository=ha-fiio-air-amp&category=integration).
Ajoute le dépôt, télécharge la version stable et redémarre Home Assistant.

**Installation manuelle.** Copie le dossier `custom_components/fiio_air_amp`
de la [version stable](https://github.com/geoffrays/ha-fiio-air-amp/releases/latest)
dans `/config/custom_components/`, puis redémarre Home Assistant.

### 2. Configurer un nouvel ampli

[![Ajouter FiiO AIR AMP dans Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=fiio_air_amp)

<!-- ha-marketplace:exclude-end -->

Après l’installation, redémarre Home Assistant si demandé. Si le formulaire
ne s’ouvre pas, va dans **Paramètres → Appareils et services → Ajouter une
intégration → FiiO AIR AMP**. Indique l’adresse IPv4 de l’ampli.
La configuration lit son état sans envoyer de commande.

Home Assistant doit joindre le port TCP 12100 de l’ampli. Ce service n’a pas de
mot de passe. Ne l’ouvre jamais sur Internet.

## Mises à jour

**Passage à la 0.5.2.** Home Assistant gère désormais les bibliothèques de
Maison avant le démarrage de l’intégration, même si la tuile facultative est
désactivée. Conserve l’entrée FiiO, les réglages infrarouges et le jumelage
Maison existants.

**Tu viens de la 0.5.0 ou d’une version antérieure ?** L’égaliseur
expérimental a été retiré en 0.5.1 car ses
commandes restent à vérifier sur l’AIR AMP. Si tu l’avais activé, retire
les références à son ancien sélecteur de tes tableaux de bord et de tes
automatisations.

**Tu avais copié les fichiers à la main ?** Sauvegarde tes modifications locales.
Installe la version stable depuis le Marketplace une fois, puis redémarre
Home Assistant. Conserve l’entrée FiiO existante et ferme le formulaire
d’ajout s’il apparaît. Si tu utilises le pont HomeKit, laisse la tuile Apple
Maison facultative désactivée pour conserver le jumelage sans doublon.

**Déjà installé via le Marketplace ou HACS ?** Les nouvelles versions apparaissent
dans **Paramètres → Mises à jour**. Pour un dépôt ajouté par lien, garde
GitHub connecté au Marketplace. Si tu utilisais HACS, Home Assistant reprend
automatiquement ses installations lors du passage à la 2026.11.

## Sécurité du volume

Un petit ampli peut jouer très fort. Ces options se trouvent dans
**FiiO AIR AMP → Configurer → Volume et connexion** :

| Option | Par défaut | Effet |
| --- | --- | --- |
| Niveau maximal | 90 | L’intégration ne monte pas le volume au-delà de ce niveau. La molette et la télécommande infrarouge restent libres. |
| Hausse maximale par geste | 20 crans | Un curseur poussé trop loin s’arrête après 20 crans. Déplace-le à nouveau deux secondes plus tard pour continuer. 0 supprime la limite. |
| Crans par appui | 1 | Pour les boutons et les touches de volume de l’iPhone. |
| Rétablir le volume après un changement d’entrée | Non | La nouvelle entrée reste au niveau 1 ou moins. Si tu actives cette option, les deux limites de volume s’appliquent. |
| Rester connecté | Non | Retour d’état plus rapide, mais FiiO Control ne peut plus se connecter. |

La baisse du volume reste libre. Le lecteur affiche 50 % au niveau 45 sur 90.

**La mise à jour depuis la bêta 1** désactive une fois le rétablissement
automatique. Deux sources peuvent avoir des niveaux sonores très différents.
Si tu réactives cette option, un changement depuis 70 descend à 1 puis
remonte à 21 au maximum avec la limite de hausse par défaut. Une limite de
hausse à 0 autorise le retour au niveau précédent dans la limite du plafond
configuré. Si tu changes de source en sourdine, le niveau reste à zéro même
quand tu rétablis le son.

**Avec le pont HomeKit existant**, tu conserves le jumelage. Une demande
de 1 % via le pont donne le niveau 1 sur 90. Une demande directe de `1.0`
dans Home Assistant signifie toujours 100 %, sous réserve des limites.
Pour choisir un niveau précis, utilise Home Assistant. Le pont testé
transmet les pourcentages bruts supérieurs à 1 au service, qui les refuse
avant que l’intégration les reçoive. Les boutons de l’iPhone utilisent
des commandes relatives distinctes.

## Ce qui joue

**Streaming, Bluetooth et Lecture locale.** L’intégration affiche le titre,
l’artiste et l’album quand l’ampli les transmet. Cette fonction vient du
protocole du FiiO K17 et reste à confirmer sur l’AIR AMP.

**USB, Optique, Coaxial et Entrée ligne.** L’ampli ne reçoit que le son. Il ne
peut donc pas connaître le titre. Indique à l’intégration ce qui est branché :

- **moOde.** Ouvre **Configurer → Lecteur moOde** et saisis son adresse.
  L’intégration lit la bibliothèque, AirPlay et Spotify Connect. Dans moOde,
  active **Metadata file** dans les réglages système : sans cela, AirPlay et
  Spotify n’ont pas de titre. Lecture, pause et suivant agissent sur la
  bibliothèque. AirPlay et Spotify se commandent depuis le téléphone qui joue.
- **Autre appareil.** Ouvre **Configurer → Autres lecteurs** et choisis le lecteur
  Home Assistant branché sur cette entrée, par exemple un téléviseur. Son titre et
  sa pochette apparaissent sur le lecteur FiiO, qui lui transmet les commandes.

## Veille et réveil par infrarouge

Depuis la 0.5.0, ouvre **FiiO AIR AMP → Configurer → Veille infrarouge**.
L’option est désactivée par défaut. Consulte le [guide pas à pas](docs/infrared.fr.md)
pour choisir une méthode et vérifier le retour d’état.

- **FLIRC sur moOde**. Prépare [la clé et la liaison SSH](docs/infrared.fr.md)
  et saisis uniquement l’adresse IPv4 de moOde. Garde l’ampli relié en USB à
  moOde et la clé en vue de la façade. Vérifie que le périphérique USB de
  l’ampli reste présent sur chaque entrée utilisée et disparaît en veille.
- **Autre émetteur**. Choisis un bouton ou un script qui envoie un seul appui
  sur Marche/Veille et un capteur binaire indépendant, actif si l’ampli est
  allumé. Évite un simple test réseau ou un état déduit du dernier ordre.

Le lecteur existant reçoit les actions Marche et Arrêt. **Si tu as déjà
le pont HomeKit, garde-le et laisse la tuile facultative désactivée.**
Le bouton de ta fiche Maison utilise alors l’infrarouge. La sourdine reste
disponible dans la télécommande. Vérifie les scènes qui utilisent ce bouton.

L’interrupteur physique doit rester enclenché. Attends que l’état se stabilise
et laisse au moins 12 secondes entre deux ordres opposés. La touche bascule
l’état, donc l’intégration ne répète jamais automatiquement un appui.
En cas d’échec, vérifie l’afficheur, le trajet infrarouge et l’USB avant de
réessayer. Pour désactiver l’option, vide les trois champs et valide.

## Apple Maison

La tuile facultative affiche le morceau en cours ou l’entrée active. Home
Assistant installe les bibliothèques nécessaires avant le démarrage de
l’intégration. La tuile fonctionne sans pont HomeKit et utilise un jumelage
distinct. Si le pont expose déjà ton ampli dans Maison, laisse la tuile
désactivée pour éviter un doublon.

1. Ouvre **Configurer → Tuile Apple Maison** et active-la.
2. Ouvre **Configurer → Jumeler avec Maison** pour voir le QR code.
3. Dans Maison, choisis **Ajouter un accessoire** et scanne-le.
4. Si l’ampli est déjà partagé par un pont HomeKit, retire-le de ce pont. Sinon, il
   apparaîtra deux fois.

Home Assistant peut aussi proposer d’ajouter ce nouvel accessoire chez lui. Ignore
cette suggestion. Elle disparaît après le jumelage.

| Commande | Effet |
| --- | --- |
| Liste des entrées | Change l’entrée. L’entrée active porte le titre du morceau. |
| Bouton d’alimentation | Veille et réveil avec l’option infrarouge. Sinon, coupe puis rétablit le son sur cette tuile facultative. |
| Touches de volume de l’iPhone, dans la télécommande du Centre de contrôle | Un appui chacune |
| Gauche et droite dans la télécommande | Entrée précédente et suivante |
| Haut et bas dans la télécommande | Morceau suivant et précédent |
| Lecture et pause dans la télécommande | moOde ou le lecteur associé |

La mise à jour des titres demande un concentrateur, comme un HomePod ou une Apple TV.
Maison n’affiche pas de curseur de volume pour un récepteur. Cette intégration
n’ajoute ni fausse lumière ni faux ventilateur pour contourner cette limite.

Un [pont HomeKit en mode accessoire](https://www.home-assistant.io/integrations/homekit/#accessory-mode)
fonctionne aussi, sans le titre. Ses flèches demandent
[cette automatisation](examples/apple-remote.yaml), inutile avec la tuile.

## Entités

| Entité | Active | Rôle |
| --- | --- | --- |
| Lecteur multimédia | Oui | Volume, sourdine, entrée, morceau en cours |
| Volume plus, Volume moins | Oui | Un appui chacun |

Le lecteur possède aussi les attributs `volume_raw`, `volume_max`, `input_id` et
`input_label`.

## En cas de problème

- **Indisponible.** Vérifie le réseau et ferme FiiO Control. L’ampli accepte un seul client à la fois. Avec l’option infrarouge, une veille confirmée apparaît comme éteinte. Sans cette option, elle rend le lecteur indisponible.
- **Commande non confirmée.** L’intégration ne répète jamais une commande. Elle
  relit l’ampli et signale un écart. Vérifie son afficheur.
- **Nouvelle adresse.** Utilise **Reconfigurer** dans le menu de l’intégration.
  Ne supprime pas l’entrée, pour conserver tes entités et le jumelage.
- **Signaler un défaut.** Joins le fichier de diagnostic. L’intégration en retire
  les adresses et le nom des lecteurs associés.

## Ce qui a été vérifié

| | Statut |
| --- | --- |
| Volume, sourdine et sept entrées | Commandes vérifiées sur un AIR AMP avec le firmware 124 et la signature `0304` |
| Connexion réutilisée, limites, volume rétabli après un changement d’entrée | Simulateur |
| Tuile Apple Maison | Jumelée avec un client HomeKit par le réseau, sur Home Assistant 2026.12.3. Pas encore vérifiée dans l’app Maison |
| moOde | Réponses écrites d’après le code source de moOde 10.3.7 |
| Veille infrarouge | Deux cycles complets sur USB avec FLIRC Gen2 4.6.5 et Core 2026.12.3, un depuis Maison sur Mac et un depuis Home Assistant. Fiche du pont existant conservée. |
| Tests automatisés | 149 tests réussis avec un ampli simulé sur chacune des versions 2026.10.4 et 2026.12.3 de Core. |
| Pont HomeKit | Sur un AIR AMP réel, une consigne de 1 % via le code du récepteur a donné 1/90. |
| Jumelage Maison existant | Conservé lors du passage de la 0.3.0 à la 0.4.0b2. La même fiche a permis le passage USB → Optique → USB. L’ampli a indiqué 3 → 1 → 1 sur 90. |
| Installation via le Marketplace | Avec Home Assistant 2026.12.3, le passage de la 0.4.0 manuelle au Marketplace a conservé le lecteur et le jumelage HomeKit. Après redémarrage, Maison affichait une seule fiche pour l’ampli. |
| Morceau en cours | Documenté pour le K17, à confirmer sur l’AIR AMP |

Notes de recherche : [protocole et firmware](docs/firmware-air-amp.fr.md),
[veille et réveil par Wi-Fi](docs/veille-wifi.fr.md).

## Développement

```bash
pip install -r requirements_test.txt
pytest --cov
```

Les tests utilisent un simulateur local. Ils ne contactent jamais un ampli.

Pour la 0.5.2, le premier essai utilise Python 3.14, HAP-python 5.0.0 et
`pytest-homeassistant-custom-component==0.13.375`, qui impose Core 2026.10.4.
Le second utilise un environnement distinct avec Core 2026.12.3, HAP-python
5.2.0 et SQLAlchemy 2.1.9. Dans cet environnement, le lanceur de tests charge `homeassistant` avant
pytest pour l’alias HTTPX et fournit une fonction de compatibilité vide pour
`_clear_logger_overwrites`, absente de cette version de Core. Les deux essais utilisent le code d’origine du pont
HomeKit et du lecteur multimédia de chaque version de Core.

## Remerciements

Le protocole du K17 a été documenté par
[pimeys](https://github.com/pimeys/homeassistant-fiio-k17),
[benedictjohannes](https://github.com/benedictjohannes/fiio-direct-remote) et
[homelabsealinsideout](https://github.com/homelabsealinsideout/omarchy-fiio-k17).

Distribué sous [licence MIT](LICENSE).
