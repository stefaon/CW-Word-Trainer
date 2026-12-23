# CW Word Trainer - entraînement à la lecture au son

PRÉREQUIS : Python 3.8 ou plus avec Tkinter.

  Windows : installer Python depuis python.org (Tkinter inclus).
  macOS   : installer Python depuis python.org (Tkinter inclus, à préférer à celui d'Apple).
  Linux   : sudo apt install python3-tk espeak-ng pulseaudio-utils   (ou alsa-utils)

LANCER AVEC UNE ICÔNE :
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

LANCER EN LIGNE DE COMMANDE : 

python3 cw_word_Trainer.py

La documentation complète est dans l'application et dans le fichier DOCUMENTATION.txt