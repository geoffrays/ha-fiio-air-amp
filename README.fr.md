# FiiO AIR AMP pour Home Assistant

[English guide](README.md)

- [Firmware SoC 124, commandes Wi-Fi et volume dans Maison](docs/firmware-air-amp.fr.md)
- [Essais de veille et de réveil Wi-Fi, comparaison avec le K17](docs/veille-wifi.fr.md)

Cette intégration communautaire crée un récepteur audio dans Home Assistant.
Elle pilote le volume, la sourdine et la source sur le réseau local, sans compte cloud.

## Fonctions

- Lire et régler le volume, ou monter et descendre d’un cran.
- Retrouver les changements effectués sur l’ampli ou dans FiiO Control lors de la prochaine lecture réussie, prévue toutes les 15 secondes.
- Activer ou désactiver la sourdine native avec `media_player.volume_mute`.
- Choisir les sept entrées avec `media_player.select_source`. Les codes inconnus restent en lecture seule.
- Lire `is_volume_muted`, `source` et `source_list`. La sourdine et la sélection dépendent de la présence du champ `muteMode` à 0 ou 1.
- Consulter les attributs `volume_raw`, `volume_max`, `input_id` et `input_label`.

**Attention au volume.** Home Assistant affiche un pourcentage du maximum
indiqué par l’ampli. Un volume de 30 sur 90 s’affiche à 33 %. Régler le
curseur à 100 % demande le maximum. Pour un premier essai, commence à faible
volume et descends d’un cran.

**Changement de source.** L’ampli testé désactive la sourdine à la bascule.
Avant de basculer, le client réduit le volume à 1 au maximum, ou à 0 si le
son était coupé. Il vérifie le niveau, change de source puis réactive la
sourdine si nécessaire. **Remonte ensuite progressivement le volume.** Une
sélection de la source déjà active laisse le niveau intact. Si une étape
échoue, vérifie le niveau et la sourdine avant de réessayer.

L’état « allumé » signifie que le service de commande répond. Une perte de
communication rend le lecteur indisponible. Le lecteur ne déduit ni la lecture
audio ni la veille. Cette version ne commande pas l’alimentation, la lecture ou l’égaliseur.

## Installation

Utilise Home Assistant Core 2026.12 ou ultérieur et une adresse IPv4 privée stable
pour l’ampli. Home Assistant doit pouvoir le joindre sur le port TCP 12100.
Garde ce port sur le réseau de confiance, sans redirection depuis Internet.

1. Copie le dossier `custom_components/fiio_air_amp` dans
   `/config/custom_components/fiio_air_amp`. Si le dépôt est hébergé sur GitHub,
   tu peux aussi l’ajouter à HACS comme dépôt personnalisé de type **Intégration**.
2. Redémarre Home Assistant Core.
3. Dans **Paramètres → Appareils et services → Ajouter une intégration**, recherche **FiiO AIR AMP**.
4. Indique l’adresse IPv4 de l’ampli. L’ajout vérifie son état en lecture seule.
5. Classe l’appareil dans sa pièce puis ajoute son lecteur multimédia au tableau de bord.

Pour la mise à jour, sauvegarde le dossier du composant, remplace-le par
celui de la nouvelle version, puis redémarre Core. Conserve l’entrée existante
et le jumelage HomeKit. Pour revenir en arrière, restaure le dossier sauvegardé
et redémarre Core.

## Entrées de l’ampli

| Afficheur | Code | Home Assistant en français | Autres langues |
| --- | ---: | --- | --- |
| USB | 1 | USB | USB |
| OPT | 2 | Optique | Optical |
| COAX | 3 | Coaxial | Coaxial |
| LINE | 4 | Entrée ligne | Line In |
| BT | 6 | Bluetooth | Bluetooth |
| STREAM | 7 | Streaming | Streaming |
| LOCAL | 8 | Lecture locale | Local playback |

La langue générale de Home Assistant détermine les noms au chargement.
Utilise les valeurs de `source_list` pour les automatisations. L’ancien nom
`IN 2` est toujours accepté en commande pour l’optique. Le code 5 est exclu.
Le mode Bluetooth peut rendre l’ampli détectable. La sélection de Lecture
locale ne lance pas un fichier à elle seule.

## Apple Maison

Configure le [pont HomeKit](https://www.home-assistant.io/integrations/homekit/#accessory-mode)
en mode accessoire individuel, avec le seul lecteur FiiO. Évite de l’inclure
dans un second pont. Une fois le jumelage terminé, ouvre **Télécommande Apple TV**
dans le Centre de contrôle de l’iPhone. Sélectionne le FiiO en haut et utilise
les boutons de volume physiques de l’iPhone. Commence par un appui sur Volume −.
Utilise le bouton haut-parleur de la télécommande pour la sourdine.
La liste des entrées est transmise par HomeKit à la fiche du récepteur.
Les contrôles visibles dépendent de la version du client Apple.
Sur l’iPhone testé, les boutons de volume s’utilisent dans la télécommande.
Pour un curseur de volume, utilise la fiche du lecteur dans Home Assistant.
Le bouton d’alimentation reste sans effet. L’intégration ne fournit pas AirPlay.

### Si Maison affiche seulement le bouton d’alimentation

Les réglages du récepteur peuvent lister les entrées sans proposer de sélecteur
sur la fiche principale. Quitte complètement Maison puis relance-la.
Le sélecteur est apparu sur Mac et iPhone sans nouveau jumelage.
Le nom sur la tuile indique la source en cours.
Pour naviguer avec la télécommande, copie [cette automatisation facultative](examples/apple-remote.yaml)
dans l’éditeur YAML d’une nouvelle automatisation. Adapte `media_player.fiio_air_amp`
partout si nécessaire. Vérifie que les touches ne sont pas déjà utilisées.
La flèche gauche sélectionne l’entrée précédente et la droite la suivante, en boucle.
Attends la fin du changement puis quatre secondes avant un autre appui.
La règle ignore les autres appareils et les appuis pendant son exécution.
Elle dépend de l’événement HomeKit `homekit_tv_remote_key_pressed`.
Si les flèches ne remontent pas, le sélecteur de Home Assistant reste disponible.
Aucun autre accessoire ni nouveau jumelage n’est nécessaire.

## Vérifications

Le protocole a été testé sur un AIR AMP répondant avec la signature `0304`, une
entrée USB numérotée 1 et une limite de 90. L’ampli a confirmé une baisse d’un
cran et le retour au niveau précédent. Le lecteur et le formulaire ont été
vérifiés dans un processus isolé avec Home Assistant 2026.12.3.
Home Assistant a reçu les ordres de volume de HomeKit.
Si le lecteur devient indisponible, ferme FiiO Control et laisse passer un
cycle de lecture. Des connexions concurrentes peuvent empêcher la réponse
d’identification. Un appareil inconnu ou une plage de volume incompatible bloque la commande.

Les opérations se font l’une après l’autre. En cas de coupure, le client peut
rétablir la connexion deux fois. Une commande de volume déjà envoyée ne sera
jamais répétée. En cas de perte de sa confirmation, le client vérifie le
volume, la limite et l’entrée par une nouvelle lecture. Si la confirmation échoue,
vérifie le volume physique avant de réessayer.

## Ce que documente FiiO

FiiO décrit le [contrôle sur le réseau local](https://www.fiio.com/newsinfo/1145470.html)
et le [choix du mode dans son application](https://www.fiio.com/newsinfo/1145463.html).
L’AIR AMP a sept modes, le K17 en a huit. Les sept modes ont été relevés
sur l’AIR AMP puis sélectionnés par le réseau à volume nul. La sourdine a été
vérifiée depuis la télécommande Apple via HomeKit. Les réponses
`aa04` et `a607` sont complétées par une relecture de l’état réel.
Le [guide du constructeur](https://www.fiio.com/newsinfo/1145465.html)
distingue la veille par télécommande infrarouge de la coupure de courant
par l’interrupteur physique.

Les tests du [guide anglais](README.md) utilisent un simulateur local.
Le protocole s’appuie sur les [travaux de pimeys sur le K17](https://github.com/pimeys/homeassistant-fiio-k17/blob/main/docs/protocol.md).
La [piste de sourdine du projet Omarchy](https://github.com/homelabsealinsideout/omarchy-fiio-k17/blob/main/docs/PROTOCOL.md) a été vérifiée sur l’AIR AMP.
Ce projet indépendant n’est pas affilié à FiiO.
