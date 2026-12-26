# FiiO AIR AMP · Firmware SoC 124 et commandes Wi-Fi

Relevés du 26 décembre 2026 · Versions 0.3.0 et 0.4.0b2 · Signature `0304`

Le volume, la sourdine et les sept entrées ont été vérifiés sur un AIR AMP.
**Aucun ordre de mise en veille ou de réveil Wi-Fi n’est validé.** La version
124 est celle que l’ampli déclare pour son processeur principal. Nous n’avons
pas obtenu son image système. Ce document décrit son comportement observable
et précise, en dernière partie, ce qu’une autre image FiiO permet de comparer.

## Utilisation dans Maison

| Action | Où la trouver | Limite constatée |
|---|---|---|
| Choisir l’entrée | Fiche du FiiO dans Maison, sélecteur sous le bouton d’alimentation | Si seules les entrées des réglages sont visibles, quitter puis rouvrir Maison. Le sélecteur est apparu sur Mac et iPhone. |
| Monter ou baisser le volume | Centre de contrôle de l’iPhone → Télécommande Apple TV → FiiO AIR AMP, puis boutons physiques + ou − | Home Assistant a reçu des commandes de volume HomeKit. Aucun curseur de volume n’a été observé sur la fiche Maison. |
| Régler une valeur précise | Curseur du lecteur dans Home Assistant | Affichage en pourcentage du maximum. Lire `volume_raw` pour retrouver le nombre affiché par l’ampli. |
| Couper et rétablir le son | Icône haut-parleur de la télécommande sur l’iPhone | La coupure et le retour du son ont été confirmés à l’écoute. |
| Utiliser le bouton d’alimentation | Visible dans Maison | Aucun effet de veille vérifié. Le lecteur ne déclare ni `TURN_ON` ni `TURN_OFF`. |

### Pourquoi la fiche ne montre-t-elle pas de curseur ?

Le [pont HomeKit](https://www.home-assistant.io/integrations/homekit/#supported-integrations)
expose un seul récepteur. Le [lecteur FiiO](../custom_components/fiio_air_amp/media_player.py)
déclare `VOLUME_SET` et `VOLUME_STEP`. Dans [Home Assistant 2026.12.3](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/homekit/type_media_players.py#L279-L317),
le pont ajoute la caractéristique `Volume` au service audio lié, mais annonce
`VolumeControlType = 1` (relatif). Le [mode absolu d’Apple](https://developer.apple.com/documentation/homekit/hmcharacteristicvaluevolumecontroltype/absolute)
correspond à [la valeur 3](https://developers.homebridge.io/HAP-NodeJS/classes/_definitions.Characteristics.VolumeControlType.html).

Un essai sur la fiche existante demanderait aussi de traiter les deux sens
de la conversion. [HomeKit](https://github.com/ikalchev/HAP-python/blob/v5.2.0/pyhap/resources/characteristics.json)
utilise un pourcentage entier de 0 à 100. [Home Assistant](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/media_player/services.yaml#L53-L65)
attend une fraction de 0 à 1. Dans cette version, [le pont transmet directement la valeur reçue](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/homekit/type_media_players.py#L340-L349)
et [la mise à jour de la fiche](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/homekit/type_media_players.py#L406-L431)
ne synchronise pas le niveau courant. Modifier uniquement le type annoncé
risquerait de transmettre un niveau incorrect. Même avec une conversion
correcte, l’affichage d’un curseur dépend de Maison et reste à vérifier.
L’intégration ne modifie pas le pont.

### Comment la version 0.4.0 distingue 1 % et 100 %

Le défaut de conversion existe aussi en mode relatif si un client écrit
directement la caractéristique `Volume`. Lors des essais avec un ampli simulé,
une consigne de 1 % à partir du niveau 70 a produit une écriture à 90 avec la
bêta 1. La limite de hausse de 20 crans laissait passer cette erreur.

Le pont publie [un événement `homekit_state_change`](https://www.home-assistant.io/integrations/homekit/#events)
et [appelle le service avec le même contexte](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/homekit/accessories.py#L810-L823).
Le lecteur écoute cet événement pour que Home Assistant le crée même sans
autre abonné. Il convertit `1` en `0.01` uniquement lorsque l’événement
d’origine correspond à `volume_set` pour ce lecteur. Un appel direct de
Home Assistant conserve [l’échelle de 0 à 1](https://developers.home-assistant.io/docs/core/entity/media-player/).
La tuile facultative convertit déjà elle-même les pourcentages. Les touches
de volume de l’iPhone envoient des pas relatifs.

Les [tests du pont](../tests/test_homekit.py) vérifient les écritures
sur Home Assistant 2026.10.4 et 2026.12.3, avec un ampli simulé. Le service
de ces versions rejette les pourcentages bruts supérieurs à 1. Si le pont
change sa conversion ou la transmission du contexte, il faudra revérifier
les deux extrémités de l’échelle. Ce correctif n’ajoute aucun curseur dans Maison.

### Essais sur l’AIR AMP

La 0.4.0 stable reprend le code de la 0.4.0b2 testé sur un AIR AMP avec le
firmware 124. Deux essais distincts ont permis de vérifier les corrections.

- Sur un Mac, le code du récepteur HomeKit de Core 2026.12.3 a reçu une
  écriture de 1 % sur la caractéristique `Volume`. L’ampli est passé de
  3 à 1 sur 90 en une seule écriture. Les pas + et − ont donné 2 puis 1.
  Un aller-retour USB → Optique → USB en sourdine a laissé le volume à
  zéro après le retrait de la sourdine.
- Depuis la fiche déjà jumelée de Maison sur Mac, le passage USB → Optique
  a ramené le volume de 3 à 1. Le retour sur USB a conservé le niveau 1.
  L’ampli a confirmé ces valeurs. Les empreintes des fichiers de jumelage
  et d’identifiants HomeKit sont restées identiques après la mise à jour.

Ces essais ont utilisé le pont existant pour la sélection des sources.
La tuile facultative est restée désactivée.

## Protocole local observé

Le [client Python](../custom_components/fiio_air_amp/protocol.py) ouvre une
connexion TCP sur le port 12100 et vérifie l’identité avant toute écriture.
Les trames sont en ASCII. L’en-tête contient quatre caractères hexadécimaux
pour l’identifiant puis quatre pour la longueur totale en octets, en-tête compris.
Ainsi `000c` annonce 12 octets, dont quatre de charge utile. La longueur de
la réponse JSON est variable. Plusieurs trames peuvent arriver ensemble,
être réparties entre plusieurs lectures ou inclure des notifications.

| Fonction | Requête ASCII | Réponse attendue |
|---|---|---|
| Identifier l’appareil | `0599000c0000` | `a599` avec `0304` |
| Lire l’état | `05010008` | `a501` avec JSON, dont `currentVolume`, `maxVolume`, `muteMode`, `soc_version` sur l’unité testée |
| Lire l’entrée | `0607000c0000` | `a607` avec le code de l’entrée |
| Régler le volume | `0502000cVVVV` | `a502` avec le niveau, puis relecture de l’état |
| Activer la sourdine | `0716000c0001` | `aa04` avec `0001`, puis `muteMode=1` |
| Rétablir le son | `0716000c0000` | `aa04` avec `0000`, puis `muteMode=0` |
| Sélectionner une entrée | `0657000cSSSS` | `a607`, puis relecture du code, du niveau et de la sourdine |

### Volume

`VVVV` représente le nombre de crans en hexadécimal sur quatre caractères.
Sur l’appareil observé, 44/90 correspond à `002c` et à environ 49 % dans
Home Assistant. Le client calcule une consigne absolue à partir du maximum
relu. Pour un pas, il ajoute ou retranche 1 au niveau courant. Il refuse
une plage incohérente ou un maximum supérieur à 90. Si la connexion tombe
après l’envoi, il relit le niveau sans répéter la commande.

### Entrées et sourdine

| Afficheur | Nom français | `SSSS` |
|---|---|---|
| USB | USB | `0001` |
| OPT | Optique | `0002` |
| COAX | Coaxial | `0003` |
| LINE | Entrée ligne | `0004` |
| BT | Bluetooth | `0006` |
| STREAM | Streaming | `0007` |
| LOCAL | Lecture locale | `0008` |

Les codes ont été relevés en tournant la molette, puis vérifiés par
sélection réseau à volume nul. Le code 5 reste exclu. Chaque changement
a été contrôlé par relecture, sans test de restitution audio sur chaque entrée.

**Une bascule de source peut rétablir le son.** Le client descend à 1 au
maximum, ou à 0 si l’ampli était en sourdine. Il relit le niveau avant la
bascule et réactive la sourdine si nécessaire. Depuis la bêta 2, le niveau
reste bas par défaut. La migration désactive le rétablissement automatique
que la bêta 1 enregistrait par défaut. Si l’utilisateur le réactive, le
client applique à la fois le plafond et la limite de hausse du curseur
depuis le niveau confirmé après la bascule. En sourdine, le niveau reste
à zéro même après le retour du son. Aucune hausse différée n’est mémorisée.
Demander à nouveau la source active conserve le niveau. Si `muteMode` ne vaut
ni 0 ni 1, le client désactive les commandes de sourdine et de source.

## Veille et réveil Wi-Fi

[Analyse détaillée des essais et comparaison avec le K17 v265](veille-wifi.fr.md)

La [notice de FiiO](https://www.fiio.com/newsinfo/1145465.html) précise que
le circuit de commande reste alimenté en veille. Elle ne précise pas si
l’interface Wi-Fi reste associée au point d’accès. La [fiche technique](https://www.fiio.com/airamp_parameters)
indique un processeur X2000 et un module AP6256.

| Observation sur l’AIR AMP | Portée du résultat |
|---|---|
| Veille manuelle depuis USB | Fin de la session TCP, puis aucune réponse au ping ou à FiiO Control. Lors du premier essai, la lecture est revenue après réveil à la molette. |
| Essai unique de `aa03` avec valeur 2 | L’afficheur est resté allumé. Le bref refus de reconnexion a aussi eu lieu sans cet envoi. Cet identifiant est exclu des commandes de l’intégration. |
| Paquet magique Wi-Fi en unicast puis, lors d’un autre essai, en diffusion locale sur le même VLAN | Aucun retour réseau observé. La diffusion locale évite le routage entre VLAN. La réception par la puce Wi-Fi reste inconnue. |
| Mode STREAM, appareil allumé | Les descriptions UPnP consultées n’annoncent aucune action explicite de veille ou de réveil. L’état de lecture `STOPPED` ne décrit pas l’alimentation. |

Le lecteur indique « indisponible » en cas d’échec de communication. Une
perte Wi-Fi ou une session concurrente de FiiO Control peut produire le même
symptôme. Éviter d’en déduire une extinction dans une automatisation.

## Disponibilité du firmware et limite de la comparaison

L’[index OTA de l’AIR AMP](https://airamppack.fiio.net/ota_patch_user.json)
consulté le 26 décembre indique 124 → 124 et 999 → 999. Il ne propose aucune
migration de 124 vers 999. La [procédure USB](https://www.fiio.com.cn/service-details/856.html)
décrit le format ZIP sans fournir l’image recherchée.

La seule image examinée ici est le [K17 v265 publié par FiiO](https://forum.fiio.com/note/showNoteContent.do?id=202502271503045491606).
Dans son programme `mq_player`, la veille appelle `uninit_fiio_link`, qui
ferme les sockets. Le réveil relance le fil d’exécution `fiio_link_thread`.
Le microprogramme radio contient des fonctions de réveil Wi-Fi. Leur
activation pendant la veille n’a pas été établie. Ces observations expliquent
une possibilité technique pour l’AIR AMP. **Ne jamais lui appliquer l’image du K17.**

Pour poursuivre, rechercher un ZIP officiel AIR AMP pour la version lue ou
une confirmation de FiiO sur le maintien de la liaison Wi-Fi et le mode de
réveil. Une commande de veille devrait être vérifiée par l’afficheur et une
commande de réveil par le retour autonome de l’afficheur et du service TCP.

Les [tests](../tests) utilisent un simulateur local et le vrai code des
accessoires HomeKit de Home Assistant. Ils ne simulent ni l’app Maison ni la
veille matérielle.
