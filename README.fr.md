# FiiO AIR AMP pour Home Assistant

[English guide](README.md)

Cette intégration communautaire crée un récepteur audio dans Home Assistant.
Elle pilote le volume sur le réseau local, sans compte cloud.

## Fonctions

- Lire et régler le volume, ou monter et descendre d’un cran.
- Retrouver les changements effectués sur l’ampli ou dans FiiO Control lors de la prochaine lecture réussie, prévue toutes les 15 secondes.
- Afficher l’entrée active. L’entrée USB est identifiée. Les autres entrées conservent leur numéro jusqu’à vérification.
- Consulter les attributs `volume_raw`, `volume_max`, `input_id` et `input_label`.

**Attention au volume.** Home Assistant affiche un pourcentage du maximum
indiqué par l’ampli. Un volume de 30 sur 90 s’affiche à 33 %. Régler le
curseur à 100 % demande le maximum. Pour un premier essai, commence à faible
volume et descends d’un cran.

L’état « allumé » signifie que le service de commande répond. Une perte de
communication rend le lecteur indisponible. Le lecteur ne déduit ni la lecture
audio ni la veille. Cette version ne commande pas l’alimentation, la sourdine,
le choix de la source, la lecture ou l’égaliseur.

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

Pour revenir en arrière, supprime l’entrée de l’intégration, retire le composant
avec HACS ou son dossier, puis redémarre Core.

## Apple Maison

Configure le [pont HomeKit](https://www.home-assistant.io/integrations/homekit/#accessory-mode)
en mode accessoire individuel, avec le seul lecteur FiiO. Évite de l’inclure
dans un second pont. Une fois le jumelage terminé, ouvre **Télécommande Apple TV**
dans le Centre de contrôle de l’iPhone. Sélectionne le FiiO en haut et utilise
les boutons de volume physiques de l’iPhone. Commence par un appui sur Volume −.
La tuile de Maison peut afficher uniquement un bouton d’alimentation.
Les commandes d’alimentation et de sourdine visibles dans les interfaces Apple
sont sans effet avec cette version. L’intégration ne fournit pas AirPlay.

## Vérifications

Le protocole a été testé sur un AIR AMP répondant avec la signature `0304`, une
entrée USB numérotée 1 et une limite de 90. L’ampli a confirmé une baisse d’un
cran et le retour au niveau précédent. Le lecteur et le formulaire ont été
vérifiés dans un processus isolé avec Home Assistant 2026.12.3.
La transmission des ordres de volume par HomeKit jusqu’à Home Assistant a été
observée. Le fonctionnement prolongé et la coexistence avec FiiO Control
restent à valider. Un appareil inconnu ou une plage de volume incompatible bloque la commande.

Les opérations se font l’une après l’autre. En cas de coupure, le client peut
rétablir la connexion deux fois. Une commande de volume déjà envoyée ne sera
jamais répétée. En cas de perte de sa confirmation, le client vérifie le
volume, la limite et l’entrée par une nouvelle lecture. Si la confirmation échoue,
vérifie le volume physique avant de réessayer.

## Ce que documente FiiO

FiiO décrit le [contrôle sur le réseau local](https://www.fiio.com/newsinfo/1145470.html)
et le [choix du mode dans son application](https://www.fiio.com/newsinfo/1145463.html).
L’AIR AMP a sept modes, le K17 en a huit. Seul le numéro de l’entrée USB a
été vérifié sur l’AIR AMP. Le champ `muteMode` figure dans sa réponse,
mais sa signification et la commande de sourdine restent à confirmer.
Le [guide du constructeur](https://www.fiio.com/newsinfo/1145465.html)
distingue la veille par télécommande infrarouge de la coupure de courant
par l’interrupteur physique.

Les tests du [guide anglais](README.md) utilisent un simulateur local.
Le protocole s’appuie sur les [travaux de pimeys sur le K17](https://github.com/pimeys/homeassistant-fiio-k17/blob/main/docs/protocol.md).
Ce projet indépendant n’est pas affilié à FiiO.
