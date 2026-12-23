# CW Word Trainer - lecture au son
==================================

PRÉREQUIS : Python 3.8 ou plus avec Tkinter. Aucune autre bibliothèque.
  Windows : installer Python depuis python.org (Tkinter inclus).
  macOS   : installer Python depuis python.org (Tkinter inclus, à préférer à celui d'Apple).
  Linux   : sudo apt install python3-tk espeak-ng pulseaudio-utils   (ou alsa-utils)

LANCER AVEC UNE ICÔNE
  Windows : double-cliquez sur « Creer_raccourci_Windows.vbs » : un raccourci
            « CW Word Trainer » avec son icône apparaît sur le Bureau.
            (Sans raccourci : double-clic sur « Lancer_CW_Word_Trainer.pyw ».)
            
  macOS   : double-cliquez sur « CW Word Trainer.app » (clic droit > Ouvrir pour 
            la première fois).
            L'application .app est autonome : vous pouvez la déplacer
            (dans Applications, par exemple) et la glisser dans le Dock.
            
            Ses listes et paramètres sont dans :
              ~/Library/Application Support/CW Word Trainer
            (bouton « Dossier des listes » dans l'application).
            
            En cas de problème, le détail est dans ~/Library/Logs/CWWordTrainer.log
            Variante : « Lancer_CW_Word_Trainer.command » ouvre le Terminal et
            utilise les fichiers de ce dossier.
            
  Linux   : sh installer_lanceur_linux.sh   (crée le lanceur dans le menu
            des applications et sur le Bureau).

Windows et Linux : ne déplacez pas le dossier après avoir créé le raccourci ;
sinon, relancez simplement le script de création.

LANCER EN LIGNE DE COMMANDE : python3 cw_word_Trainer.py

INTERFACE
  Trois onglets : « Exercice » (affiché au démarrage), « Apprentissage » (choix
  des caractères) et « Paramètres ». Le type d'exercice se choisit dans l'onglet
  Exercice (ou dans Paramètres). Changer de type d'exercice arrête l'exercice en
  cours (son score est enregistré) : cliquez ensuite sur Démarrer.

FICHIERS (dossier listes/)
  mots_francais.txt          500 mots français
  mots_anglais.txt           500 mots anglais
  abreviations.txt           code Q, abréviations, expressions radio
  liste_personnalisee.txt    votre liste (modifiable dans l'application)
Un mot par ligne. Vous pouvez ajouter une explication entre parenthèses après
le mot, par exemple :   QRZ? (Qui m'appelle)     YL (Jeune femme)
Les paramètres sont enregistrés dans parametres.json.
Dans une liste, une expression de plusieurs mots s'écrit avec un espace
(par exemple « CQ TEST ») ; l'espace est joué comme un espace entre mots.

SCORES
  À chaque arrêt d'un exercice, une ligne est ajoutée au fichier scores.csv
  (séparateur « ; », ouvrable avec Excel) : date, durée, type d'exercice, nombre
  de caractères de l'exercice, caractères corrects, caractères incorrects, taux
  de réussite. Chaque essai est comparé au mot caractère par caractère ; une
  solution demandée compte tous les caractères du mot comme incorrects.
  Le bouton « Historique des scores… » affiche ce fichier.

PARAMÈTRES
  Vitesse des caractères : vitesse d'émission de chaque lettre (mots/minute).
  Farnsworth : les lettres restent à la vitesse ci-dessus, mais les espaces
               entre lettres et entre mots sont allongés pour obtenir la
               « vitesse effective » choisie (toujours inférieure ou égale).
  Volumes : morse et voix séparés. Voix : choix, vitesse d'élocution, activation.
  Lire l'explication : la voix lit l'explication après le mot, à la solution.
  Mot suivant automatique : la réponse est vérifiée dès qu'elle est complète (sans
               Entrée), puis le mot suivant est joué tout seul
               après la temporisation choisie, de 0 à 5 s par pas de 0,1 s
               (Entrée permet d'aller plus vite).

APPRENTISSAGE
  Cochez les caractères à travailler (lettres, chiffres, / . , ? =), puis
  choisissez le type d'exercice « Apprentissage » et cliquez sur Démarrer.
  Case « Valider avec Entrée » : cochée, vous tapez le caractère puis Entrée ;
  décochée, la réponse est vérifiée dès que le caractère est tapé.
  Tous les caractères cochés ont la même probabilité. Après plus de deux
  erreurs sur un caractère, il sort deux fois plus souvent ; après deux bonnes
  réponses sur ce caractère, sa probabilité redevient normale.
  À l'arrêt de l'exercice, un tableau affiche pour chaque caractère le nombre
  d'erreurs et les pourcentages d'erreurs et de bonnes réponses, du plus raté
  au moins raté.

MANIPULATION EN MORSE (clavier ou souris)
  Dans les paramètres, section « Manipulation en morse » :
  - Pioche.
  
  - Clé double contact (mode iambic A ou B). 
    Mode A : l'alternance s'arrête au relâchement ; 
    Mode B : un élément supplémentaire est ajouté si le contact opposé a été touché
    pendant l'élément en cours.
    
  - Vitesse de manipulation : en mots par minutes.
  
  - « Choisir la touche ou le bouton… » : avec cette option, vous pouvez utiliser 
    le clavier ou la souris pour manipuler (je ne recommande pas cette méthode, car 
    vous risquez de cliquer un peu partout dans l'application pendant que vous 
    manipulez...). L'idéal est une interface USB, avec une clé sur le port USB de 
    votre ordinateur. Personnellement, j'ai utilisé un vieux clavier cassé pour 
    récupérer la partie du PCB, qui contenait la puce de gestion du clavier, il 
    existe des projets Arduino permettant de gérer la même chose. Je ne vous 
    recommande pas les bidules vendus sur Amazon pour une quinzaine d'euros, car 
    ils simulent tous les boutons de la souris ce qui peut rendre compliqué 
    l'utilisation du manipulateur puisque la souris clique un peu partout...
    Pour paramétrer, choissisez Pioche ou  Clz double contacts, puis cliquez sur le
    bouton correspondant, enfin appuyez sur la touche du clavier ou le bouton de 
    la souris voulu.
    Certaines touches (la touche entrée par exemple) ne pourront pas être 
    paramétrées de façon à éviter des problèmes à l'utilisation.
    
  - Tonalité de retour : envoie une tonalité longue, puis un trait, suivi de deux 
    points. Sert à tester que le son est actif.
    
  - Pendant l'entraînement, une ligne « Contacts » indique l'état de chaque
    contact et le dernier événement reçu pour vérifier votre clé.

  En entraînement, la ligne « Relevé système » montre ce que le système
  détecte (utile en cas de problème avec un clavier particulier).
  
  Type d'exercice « Entraînement » : rien n'est joué, le texte décodé de ce que
  vous manipulez s'affiche à l'écran, avec les points et traits en cours.
  
  Dans les autres exercices, si vous cochez « Répondre en manipulant en morse » les
  caractères décodés s'ajoutent à la réponse (vous pouvez aussi taper au clavier).
  
  Un silence de 1,5 s valide la réponse si l'option est cochée mais vous pouvez 
  quand même valider avec entrée.
  
  Dans « Apprentissage », la réponse est vérifiée dès le caractère décodé si 
  « Valider avec Entrée » est décoché, donc si vous avez un doute, ne cochez pas 
  la case, la réponse ne sera vérifiée qu'après utilisation de la touche entrée.

RACCOURCIS : 
- Entrée = valider / mot suivant
- Ctrl+R = répéter,
- Ctrl+S = solution, 
- Ctrl+N = passer au mot suivant.

La documentation complète est dans l'application et dans le fichier DOCUMENTATION.txt