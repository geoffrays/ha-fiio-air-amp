# Veille et réveil Wi-Fi du FiiO AIR AMP

[Commandes locales et utilisation dans Maison](firmware-air-amp.fr.md) · 26 décembre 2026

**Résultat sur le SoC 124** — La mise en veille manuelle interrompt FiiO Link.
Les deux essais de réveil par paquet magique n’ont donné aucun retour réseau.
Le lecteur Home Assistant reste donc indisponible lorsqu’il perd la connexion.
Aucune commande de veille ou de réveil par Wi-Fi n’a été identifiée sur cet appareil. La [solution infrarouge facultative](infrared.fr.md) utilise un émetteur externe.

L’analyse des exécutables porte exclusivement sur le **K17 v265**. Nous
n’avons pas obtenu d’image système AIR AMP. Aucun binaire du constructeur
n’est distribué avec ces notes.

## Ce que l’on sait sur l’AIR AMP

La [mesure sur l’ampli](firmware-air-amp.fr.md) indique SoC 124 et signature
`0304`. La mise en veille à la molette a fermé la session TCP 12100. La
lecture de l’état n’a repris qu’après le réveil manuel. Cela ne permet pas de
déterminer si la carte réseau peut réveiller l’appareil de façon autonome.

| Source examinée | Résultat |
|---|---|
| [Index OTA de l’appareil](https://airamppack.fiio.net/ota_patch_user.json) | 124 → 124 et 999 → 999. La seconde ligne ne propose aucune transition depuis 124. |
| Chemin v124 indiqué dans cet index | Réponses HTTP 404 pour `md5_file_info.txt` et les deux journaux `VER_DRTAILS/log_EN.txt` et `VER_DRTAILS/log_CN.txt`. Deux chemins supplémentaires déduits de la structure du K17, [ota_config.in](https://airamppack.fiio.net/v124/ota_config.in) et [ota_update.in](https://airamppack.fiio.net/v124/main_os/ota_v124/ota_update.in), renvoient aussi 404. Le schéma de distribution de l’AIR AMP reste inconnu. |
| [Catalogue chinois](https://www.fiio.com.cn/download.html) et [forum international](https://forum.fiio.com/firmwareDown.do) | Neuf pages chinoises, 106 fiches, et cinq pages internationales parcourues. AIR LINK est un modèle distinct. Aucun paquet AIR AMP trouvé. |
| [Fiche chinoise](https://www.fiio.com.cn/product_details/airamp.html) et [procédure USB](https://www.fiio.com.cn/service-details/856.html) | Le bouton de firmware n’a pas de fichier associé dans la page consultée. La procédure mentionne V123 à titre d’exemple et explique le format ZIP. |
| Archives publiques | Aucune image exploitable retrouvée par la recherche Internet Archive et Wayback. La couverture des archives est partielle. |

## Comparaison hors ligne avec le K17

L’[AIR AMP](https://www.fiio.com/airamp_parameters) et le
[K17](https://www.fiio.com/k17_parameters) utilisent le SoC X2000.
Les fonctions d’alimentation dépendent aussi de l’électronique et du code
spécifiques au modèle. Ne jamais charger le firmware du K17 sur l’AIR AMP.

Source utilisée, [publication FiiO du K17](https://forum.fiio.com/note/showNoteContent.do?id=202502271503045491606),
archive `K17_update_20260826_v265.zip` de 113 460 529 octets.
SHA-256 `689cedbbfa75411783e24217faccfeabe1bc283ee614d1decd1b38f0c19723c3`.

Lecture statique du premier système de fichiers SquashFS LZO, limité à la
partition système principale, puis des exécutables MIPS `mq_player` et
`mq_ui`. Les positions suivantes valent uniquement pour cette version.

- Les deux tables examinées dans `mq_player` (positions fichier
  `0x378880–0x378ad8` et `0x378af0–0x378f70`, début de la dernière entrée
  inclus) contiennent 221 identifiants distincts. Certains n’ont aucun
  traitement associé dans l’image. Ce décompte ne mesure donc pas le nombre
  de commandes fonctionnelles. On retrouve notamment les identifiants d’état,
  d’identification et de source déjà observés sur l’AIR AMP.
- Les routines de veille et de réveil du K17, repérées aux adresses virtuelles
  `0x4e42bc` et `0x4e4948`, préparent un compte rendu `aa03` avec
  respectivement les valeurs 2 et 3. Le chemin observé passe par la file de
  messages interne. L’interface `mq_ui` associe `aa03` à
  `POWER_KEY_EVENT_REPORT` (positions fichier `0x230208` et `0x230210`).
- Aucun des deux tableaux ne contient `aa03` comme ordre entrant. Les
  pointeurs initialisés examinés ne renvoient directement à aucune de ces deux
  routines. Un appel indirect ou une fonction enregistrée au démarrage reste
  possible. Le mécanisme interne du K17 ne permet pas de conclure pour l’AIR AMP.


## Tests sur l’AIR AMP

Lecture audio arrêtée sur USB, volume à 0/90, sourdine inactive. L’identité
et l’état ont été contrôlés avant l’essai. L’ampli était à portée de vue.

### Un événement du K17 peut-il déclencher la veille ?

| Essai | Pendant 4 secondes | Après 5 secondes | Après 10 secondes |
|---|---|---|---|
| Un seul envoi de `aa03` avec la valeur 2 | Aucune trame reçue | Connexion refusée | USB, 0/90, sourdine inactive |
| Témoin sans envoi de `aa03` | Aucune trame reçue | Connexion refusée | USB, 0/90, sourdine inactive |

L’afficheur est resté allumé. Le refus transitoire se reproduit sans cet
envoi. Rien n’indique que cet événement commande la veille. La valeur 3
n’a pas été envoyée.

### Le réseau peut-il réveiller l’ampli ?

La veille manuelle a fermé la session TCP. Au cours du premier cycle de
contrôle, le service de commande a répondu à nouveau après réveil à la molette.

Deux cycles distincts ont ensuite servi à tester le réveil Wi-Fi. Après
confirmation visuelle de la veille, un paquet magique UDP de 102 octets
ciblant l’adresse matérielle Wi-Fi a été émis sur le port 9 à chaque essai.

| Trajet | Vérifications après envoi |
|---|---|
| Envoi unicast depuis un autre sous-réseau | Sept pings sans réponse et sept lectures expirées sur TCP 12100. |
| Diffusion locale directement sur le réseau de l’ampli | Deux pings locaux sans réponse et trois lectures expirées sur TCP 12100. |

Le second essai écarte le routage entre réseaux pour cet envoi. Le retour
de la fonction d’envoi confirme que le système d’exploitation a accepté
le paquet. Ni ce retour ni le cache de voisinage ne prouvent la réception
par l’ampli. Ces essais ne permettent pas de déterminer si la radio reste
associée en veille ou si un autre mécanisme de réveil existe.

## Recherche des déclencheurs dans le K17 v265

Seconde lecture du ZIP officiel, même empreinte SHA-256. Dans le programme
`mq_player` du K17, l’examen des appels directs et des fonctions transmises
comme arguments donne les résultats suivants.

| Chemin observé | Ce qu’il établit |
|---|---|
| `sys_ir_handler` → `k17_ir_control_short_press` | L’appel à `0x4df3bc` transmet la fonction de veille comme argument. Il s’agit du traitement des touches de la télécommande. |
| `sys_power_check_thread` | Le programme vérifie un changement stable de l’entrée physique PB05 et le réglage de déclenchement avant d’appeler la veille ou le réveil à `0x4e6f98` ou `0x4e7000`. |
| `0663` → `player_handle_set_trigger_in` | La fonction modifie le réglage lu par le chemin précédent. La [notice K17](https://fiio.com/newsinfo/998787.html) décrit un déclenchement externe 12 V. Rien ne valide ce code comme ordre direct de veille. |
| `0801` → `player_handle_set_power_over` | Le nom est trompeur. Les branches observées concernent la sourdine matérielle ou la sélection de langue au premier démarrage. Aucun appel de veille identifié. |

Un autre bloc conditionnel à `0x4e4ec8` consulte le même réglage de
déclenchement. Son appel depuis FiiO Link reste non démontré. Les conclusions
sont limitées à l’image étudiée. Aucun des codes de réglage ci-dessus n’a
été envoyé à l’AIR AMP. La [notice de l’AIR AMP](https://www.fiio.com/newsinfo/1145465.html)
documente le réveil à la molette ou à la télécommande.

## Fermeture du service et réveil radio dans le K17 v265

Nouvelle lecture statique du ZIP K17 avec vérification de l’empreinte ci-dessus.
Les fragments numérotés de `main_os/ota_v265/rootfs.squashfs` ont été assemblés
dans l’ordre et lus en mémoire. Les adresses de ce tableau sont les adresses
virtuelles du fichier ELF MIPS `/usr/bin/mq_player` du K17.

| Chemin | Indice observé | Interprétation |
|---|---|---|
| `sys_standby` → `uninit_fiio_link` | Appel à `0x4e43c8` vers `0x4cbcc4`. La branche de journalisation rejoint aussi cet appel. | La veille prévoit explicitement l’arrêt du service de commande. |
| `uninit_fiio_link` | Trois paires `shutdown` / `close` possibles à partir de `0x4cbd70`, `0x4cbda8` et `0x4cbde0`. | Les appels visent les sockets. Ils ne prouvent pas la mise hors tension de la radio. |
| `sys_wakeup` → initialisation FiiO Link | Appel à `0x4e4b28` vers `0x4cbc18`. Si nécessaire, `pthread_create` à `0x4cbc6c` reçoit la fonction `0x4cb6a8` nommée `fiio_link_thread`. | La reprise du service intervient au cours du réveil. Ce chemin ne donne aucun ordre réseau pour déclencher le réveil. |
| `close_network_card` et `close_wifi` | Routines distinctes à `0x4b3124` et `0x4bbc28`. Un appel à la première est visible depuis `k17_sys_close`. | Aucun chemin direct identifié de `sys_standby` vers ces routines. L’état électrique du module reste indéterminé. |
| Économie d’énergie | `/usr/project/config/ui/power_save.json` propose OFF, 2, 10 ou 20 minutes. `mcu_handle_zero_data_status` à `0x4dbc9c` traite les messages d’économie d’énergie. | Aucun lien direct établi avec la veille complète. Ces durées ne sont pas des réglages confirmés de l’AIR AMP. |

### Étendue de la recherche d’un ordre entrant

Sur les 221 entrées des deux tables, 185 ont un relais non nul. Pour 115
d’entre elles (32 et 83), la lecture du pointeur initial derrière le relais
donne une adresse de fonction identifiable dans `.pdr`. Les 70 autres ont
un pointeur initial nul. En suivant les appels et sauts directs MIPS
`jal` et `j` vers les débuts de fonctions identifiés, hors journalisation,
aucun de ces 115 chemins ne rejoint `sys_standby` ou `sys_wakeup`.
Les appels indirects, les files et les affectations à l’exécution limitent
cette conclusion. Le chemin `0659` rejoint une fermeture du lecteur depuis
`player_handle_set_theme_config`. Rien ne justifie de l’essayer pour la veille.

Exemple de divergence entre modèles, le relais `0716` du K17 à `0x418070`
pointe initialement vers une case nulle à `0x789fc4`. Sur l’AIR AMP la
sourdine a pourtant été vérifiée avec cet identifiant. Une absence dans
les tables statiques du K17 ne permet donc pas d’exclure une fonction de l’AIR AMP.

### Trois niveaux à distinguer pour le réveil Wi-Fi

1. Le microprogramme K17 `/lib/firmware/wifi_bcm/fw_bcm43456c5_ag.bin`
   contient `wowl_pattern`, `wowl_activate` et `wowl_wakeind`.
2. Le module `/module_driver/bcmdhd.ko` contient `brcm_wowlan_support`.
   Le script `/module_driver/bcmdhd.sh` déclare `gpio_wlan_wake_host=PD00`.
   Ces indices concernent les possibilités du pilote et son paramétrage.
3. Ni l’activation d’un filtre de réveil lors de la veille du K17, ni son
   équivalent sur l’AIR AMP ne sont établis. Le fichier du K17
   `/lib/firmware/wifi_bcm/config.txt` contient `wl_preinit=mpc=0` et `PM=0`.
   Ces seules valeurs ne permettent pas de conclure sur le réveil Wi-Fi.

La [notice de l’AIR AMP](https://www.fiio.com/newsinfo/1145465.html)
confirme qu’une partie du circuit reste active. Pour progresser, il faudrait confirmer
avec FiiO si le module reste associé au point d’accès, quels événements de
réveil il accepte et si une commande de veille est disponible sur le SoC 124.
