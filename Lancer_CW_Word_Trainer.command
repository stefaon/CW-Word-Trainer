#!/bin/bash
# Double-clic dans le Finder : ouvre le Terminal et lance l'application.
cd "$(dirname "$0")" || exit 1
python3 cw_word_trainer.py
