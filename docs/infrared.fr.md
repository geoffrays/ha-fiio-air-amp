# Veille et réveil du FiiO AIR AMP

[English guide](infrared.md) · [Intégration FiiO](../README.fr.md)

Cette option est désactivée par défaut. Elle ajoute Marche et Arrêt au lecteur
existant. La télécommande utilise une seule touche qui inverse l’état. Avant
chaque appui, l’intégration vérifie donc l’état de l’ampli par le réseau et
avec un second indicateur. Elle n’envoie rien si la cible est déjà atteinte.
Elle ne répète jamais un appui automatiquement.

**Déjà jumelé à Maison ?** Garde le pont HomeKit et la fiche actuels. Laisse
la tuile Apple Maison facultative désactivée. Si tu utilises déjà cette tuile
à la place du pont, garde-la seule. Avec l’infrarouge, le bouton d’alimentation
de la tuile commande la veille et le réveil. Utilise la commande de sourdine
pour couper le son. Vérifie les scènes qui utilisent le bouton d’alimentation.

Dans **Paramètres → Appareils et services → FiiO AIR AMP → Configurer →
Veille infrarouge**, choisis une seule des deux méthodes ci-dessous.
L’enregistrement interroge le retour d’état sans envoyer d’ordre infrarouge.

## Méthode 1 · Bouton ou script Home Assistant et capteur

Utilise cette méthode si ton émetteur est déjà pilotable dans Home Assistant.
Elle ne demande ni moOde ni accès SSH.

1. Prépare un `button` ou un `script` qui envoie **un seul appui** sur la
   touche Marche/Veille de la télécommande. Évite les répétitions et tout
   rappel du lecteur FiiO dans ce script.
2. Choisis un `binary_sensor` indépendant, actif lorsque l’ampli est allumé
   et inactif en veille. Un capteur de consommation avec un seuil vérifié
   sur les deux états peut convenir. Un ping ou le dernier ordre envoyé
   ne suffit pas. Vérifie le capteur à la molette avant de l’associer.
3. Laisse le champ IPv4 vide et sélectionne les deux entités. Valide.

Cette méthode a été vérifiée sur simulateur. La méthode suivante a aussi été
essayée sur un AIR AMP réel, sur l’entrée USB.

## Méthode 2 · FLIRC USB sur moOde

### Vérifier le matériel

- Laisse l’interrupteur de l’ampli enclenché et le lecteur moOde alimenté.
  Relie **l’ampli et la FLIRC en USB au même lecteur moOde**. Dégage le trajet
  entre la clé et la façade de l’ampli. Une rallonge USB peut aider.
- Le programme fourni vise une FLIRC USB Gen2 (`20a0:0006`, interface 0,
  firmware 4.6.5) et un AIR AMP (`2972:0105`). Il intègre déjà la touche
  de la télécommande. La configuration ne reprogramme pas la clé.
- Avec `lsusb` sur moOde, vérifie que l’ampli disparaît en veille et
  réapparaît au réveil. Vérifie sa présence sur **chaque entrée utilisée**.
  Si l’USB disparaît aussi en changeant d’entrée, choisis la méthode 1.
- Home Assistant **Core** doit pouvoir exécuter le client OpenSSH. La présence
  de `ssh` dans une application Terminal séparée ne le garantit pas.
  La connexion utilise le compte `pi`, le port 22 et une IPv4 privée fixe.
  Réserve les adresses de moOde et de Home Assistant sur ton réseau local.

### Installer les deux fichiers sur moOde

Le Marketplace installe le composant Home Assistant. Pour moOde, récupère
[fiio-ir-command](../examples/fiio-ir-command) et
[flirc_moode.py](../examples/flirc_moode.py) dans le dossier `examples` de
la même version. Sur moOde, vérifie leur contenu et exécute ces commandes
depuis le dossier où tu les as copiés.

```sh
sudo install -d -o root -g root -m 755 /usr/local/lib/fiio-ir
sudo install -o root -g root -m 755 fiio-ir-command /usr/local/lib/fiio-ir/
sudo install -o root -g root -m 644 flirc_moode.py /usr/local/lib/fiio-ir/
sudo -n /usr/bin/python3 -IB /usr/local/lib/fiio-ir/flirc_moode.py status
```

La dernière commande lit l’état USB sans émettre d’infrarouge. Elle affiche
`on` ou `off`. Le programme s’exécute à la demande. Les fichiers et leurs
répertoires parents doivent rester modifiables uniquement par root. Si sudo
exige un mot de passe, limite l’autorisation sans mot de passe à la commande
exacte ci-dessus avec les trois arguments finaux permis séparément, `status`,
`on` ou `off`. N’autorise jamais Python ou un shell sans restriction.

### Préparer une clé SSH dédiée

1. Dans le dossier de configuration de Home Assistant, crée
   `.ssh/fiio_air_amp/<IPv4-moOde>/` avec les droits 700. Remplace le
   dernier élément par l’adresse réelle. Le dossier doit être accessible
   à Core. S’il contient déjà une clé, vérifie son usage avant toute opération.
2. Dans ce dossier vide, génère la paire de clés avec la commande ci-dessous.
   L’usage est automatique, sans phrase secrète. Protège la clé privée
   `id_ed25519` avec les droits 600 et conserve-la sur Home Assistant.
   Seule la clé publique `id_ed25519.pub` doit être copiée sur moOde.

```sh
ssh-keygen -t ed25519 -N '' -f ./id_ed25519 -C fiio-ir
```

3. Sur la console locale de moOde ou via une connexion déjà vérifiée,
   relève la clé publique d’hôte avec
   `cat /etc/ssh/ssh_host_ed25519_key.pub`. Dans le même dossier que la clé
   de Home Assistant, crée `known_hosts` avec une ligne de la forme
   `<IPv4-moOde> ssh-ed25519 <clé-publique-hôte>`. Utilise la valeur
   publique vérifiée de moOde. Garde la vérification d’hôte activée.
4. Sauvegarde le fichier `~/.ssh/authorized_keys` du compte `pi` sur moOde.
   Ajoute la ligne suivante en remplaçant les deux éléments entre chevrons
   par l’IPv4 source de Core vue par moOde et le deuxième champ du fichier
   `id_ed25519.pub`. Conserve les [restrictions OpenSSH](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT)
   et les autres clés existantes.

```text
from="<IPv4-HA>",restrict,command="/usr/local/lib/fiio-ir/fiio-ir-command" ssh-ed25519 <clé-publique-HA> fiio-ir
```

5. Dans **Veille infrarouge**, saisis uniquement l’IPv4 de moOde.
   Laisse les champs bouton et capteur vides, puis valide.

## Tester et diagnostiquer

Arrête la lecture et baisse le volume. Depuis la fiche existante, demande
la veille. Vérifie l’afficheur et l’état **Éteint** dans Home Assistant.
Attends au moins **12 secondes** avant de demander le réveil. Vérifie le
retour de l’entrée et du volume. Sur le matériel testé, l’USB a disparu en
deux secondes et est revenu en cinq secondes après l’ordre sur moOde.
La reconnexion réseau a pris quelques secondes supplémentaires.

| Symptôme | Vérification |
| --- | --- |
| État inaccessible | Vérifie la FLIRC, le capteur, le client SSH de Core, les clés, le compte et l’adresse source autorisée. |
| L’ampli répond, mais le capteur indique la veille | Vérifie le câble USB, la source et le sens du capteur binaire. L’intégration bloque l’appui en cas de contradiction. |
| Commande non confirmée | Vérifie l’afficheur avant tout autre appui. Dégage la façade et laisse le temps à FiiO Link de revenir. |
| L’ampli reste indisponible | Ferme FiiO Control et vérifie le réseau. Une perte de réseau seule ne confirme pas la veille. Une perte simultanée du réseau et de l’USB peut être confondue avec la veille. |

## Désactiver ou retirer l’option

Efface les trois champs de **Veille infrarouge** et valide. Le lecteur et le
jumelage restent en place. Pour retirer définitivement la méthode FLIRC,
supprime uniquement sa ligne dédiée dans `authorized_keys`, les deux fichiers
installés sur moOde, l’éventuelle autorisation sudo dédiée et le dossier de
clé propre à cette adresse sur Home Assistant.
