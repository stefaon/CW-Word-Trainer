#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CW Word Practice - entrainement à la lecture au son de la télégraphie (CW).

Fonctionne en local (Windows, macOS, Linux), sans Internet ni serveur,
et sans aucune bibliothèque externe : uniquement Python 3.8+ avec Tkinter.

Fichiers (dans le dossier de l'application, ou dans le dossier de données
indiqué par la variable d'environnement CWP_DATA_DIR) :
  listes/mots_francais.txt        500 mots français courants
  listes/mots_anglais.txt         500 mots anglais courants
  listes/abreviations.txt         code Q, abréviations et expressions radio
  listes/liste_personnalisee.txt  votre liste
  parametres.json                 paramètres (créé automatiquement)

Dans toutes les listes : un mot par ligne, avec si vous le souhaitez une
explication entre parenthèses après le mot, par exemple :
  QRZ? (Qui m'appelle)
  YL (Jeune femme)
"""

import csv
import difflib
import json
import math
import os
import platform
import random
import re
import shutil
import signal
import string
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import wave
from array import array

import tkinter as tk
from tkinter import ttk, messagebox

SYSTEM = platform.system()          # "Windows", "Darwin" ou "Linux"
if SYSTEM == "Windows":
    import winsound

APP_NAME = "CW Word Practice"
APP_VERSION = "V1.1.1"
BASE_DIR = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
# Dossier des données modifiables (listes, paramètres). Par défaut : le dossier
# de l'application ; l'application macOS (.app) utilise un dossier utilisateur.
DATA_DIR = os.environ.get("CWP_DATA_DIR") or BASE_DIR
LISTS_DIR = os.path.join(DATA_DIR, "listes")
DEFAULT_LISTS_DIR = os.path.join(BASE_DIR, "listes")
SETTINGS_FILE = os.path.join(DATA_DIR, "parametres.json")
SCORES_FILE = os.path.join(DATA_DIR, "scores.csv")
LISTS_VERSION = 4   # à augmenter quand les listes fournies changent
SCORE_HEADER = ["Date", "Durée", "Type d'exercice", "Caractères de l'exercice", "Caractères corrects", "Caractères incorrects", "Taux de réussite"]

LEARN_CHARS = string.ascii_uppercase + string.digits + "/.,?="

# (clé, libellé, fichier, énoncer en épelant ?)
LISTS = [
    ("fr", "Français - 500 mots courants", "mots_francais.txt", False),
    ("en", "Anglais - 500 mots courants", "mots_anglais.txt", False),
    ("abbr", "Abréviations, code Q, expressions radio", "abreviations.txt", True),
    ("perso", "Ma liste personnalisée", "liste_personnalisee.txt", False),
    ("calls", "Indicatifs radioamateurs (générés)", None, True),
    ("learn", "Apprentissage : caractères cochés ci-dessous", None, True),
    ("training", "Entraînement : manipulation libre (affichage à l'écran)", None, False),
]
LIST_BY_KEY = {k: (label, fname, spell) for k, label, fname, spell in LISTS}

DEFAULTS = {
    "speed": 27,              # vitesse des caractères (mots/minute)
    "farnsworth": False,      # Farnsworth activé ?
    "effective": 17,          # vitesse effective Farnsworth (mots/minute)
    "freq": 700,
    "volume": 90,             # volume du morse
    "voice": "",
    "voice_on": True,         # voix activée ?
    "voice_rate": 2,          # vitesse d'élocution, de -10 (lent) à +10 (rapide)
    "voice_volume": 90,      # volume de la voix
    "read_explanation": True, # lire l'explication après le mot
    "auto_next": True,       # mot suivant automatique, sans Entrée
    "auto_delay": 3.0,        # temporisation avant le mot suivant (secondes)
    "learn_chars": LEARN_CHARS,
    "learn_enter": False,      # apprentissage : valider avec Entrée (sinon, immédiat)
    "morse_in": True,        # répondre en manipulant en morse
    "key_mode": "straight",   # "straight" (pioche) ou "paddle" (double contact)
    "iambic": "A",            # mode iambic A ou B
    "key_speed": 17,          # vitesse de manipulation (mots/minute)
    "key_straight": "key:space",   # touche / bouton de la pioche
    "key_dit": "key:Left",         # contact « point »
    "key_dah": "key:Right",        # contact « trait »
    "sidetone": True,         # tonalité de retour pendant la manipulation
    "sidetone_mode": "simple",     # Windows : simple | cont_fast | cont_mid | cont_safe
    "morse_autovalidate": True,    # valider après un silence (réponse en morse)
    "var_tone": False,        # variation aléatoire de la tonalité entre les mots
    "var_tone_hz": 60,        # amplitude (± Hz)
    "var_speed": False,       # variation aléatoire de la vitesse entre les mots
    "var_speed_pct": 20,      # amplitude (± %)
    "list": "fr",
}

# --------------------------------------------------------------------------
# Morse
# --------------------------------------------------------------------------
MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
    "/": "-..-.", ".": ".-.-.-", ",": "--..--", "?": "..--..", "=": "-...-",
}


def normalize(text, keep_space=False):
    """Majuscules, sans accents, uniquement les caractères du morse autorisés."""
    text = (text.replace("œ", "oe").replace("Œ", "OE")
                .replace("æ", "ae").replace("Æ", "AE"))
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return "".join(c for c in text.upper()
                   if c in MORSE or (keep_space and c == " "))


def key_text(word):
    """Texte envoyé en morse ; « QRZ ? » devient « QRZ? »."""
    return normalize(re.sub(r"\s+([?.,=])", r"\1", word), keep_space=True).strip()


# --- Épellation vocale -----------------------------------------------------
LETTER_NAMES = {
    "fr": {"A": "a", "B": "bé", "C": "cé", "D": "dé", "E": "eu", "F": "èf",
           "G": "gé", "H": "ache", "I": "i", "J": "ji", "K": "ka", "L": "èl",
           "M": "èm", "N": "èn", "O": "o", "P": "pé", "Q": "q", "R": "èr",
           "S": "ès", "T": "té", "U": "u", "V": "vé", "W": "double vé",
           "X": "iks", "Y": "i grec", "Z": "zède"},
    "en": {"A": "ay", "B": "bee", "C": "see", "D": "dee", "E": "ee", "F": "eff",
           "G": "gee", "H": "aitch", "I": "eye", "J": "jay", "K": "kay",
           "L": "ell", "M": "em", "N": "en", "O": "oh", "P": "pee", "Q": "cue",
           "R": "ar", "S": "ess", "T": "tee", "U": "you", "V": "vee",
           "W": "double you", "X": "ex", "Y": "why", "Z": "zed"},
}
SYMBOL_NAMES = {
    "fr": {"/": "barre de fraction", ".": "point", ",": "virgule",
           "?": "point d'interrogation", "=": "égale"},
    "en": {"/": "slash", ".": "period", ",": "comma",
           "?": "question mark", "=": "equals"},
}


def spell_text(word, lang):
    """Texte à faire lire à la synthèse vocale pour épeler un mot."""
    letters = LETTER_NAMES.get(lang, {})
    symbols = SYMBOL_NAMES.get(lang, SYMBOL_NAMES["en"])
    groups = []
    for token in re.sub(r"\s+([?.,=])", r"\1", word).split():
        parts = []
        for c in normalize(token):
            parts.append(symbols[c] if c in symbols else letters.get(c, c))
        if parts:
            groups.append(", ".join(parts))
    return ". ".join(groups)


SR = 22050  # fréquence d'échantillonnage du son généré


def _tone(n, freq, amp):
    """Une tonalité de n échantillons, avec attaque/extinction adoucies."""
    ramp = max(1, min(int(SR * 0.006), n // 2))
    w = 2 * math.pi * freq / SR
    out = array("h")
    for i in range(n):
        a = amp
        if i < ramp:
            a *= 0.5 * (1 - math.cos(math.pi * i / ramp))
        elif i >= n - ramp:
            a *= 0.5 * (1 - math.cos(math.pi * (n - 1 - i) / ramp))
        out.append(int(a * math.sin(w * i)))
    return out


def build_wav(text, wpm, eff, freq, volume, path):
    """Écrit un fichier WAV du texte en morse. Retourne la durée en secondes.

    wpm : vitesse des caractères (mots/minute, méthode PARIS : point = 1,2/wpm s).
    eff : vitesse effective Farnsworth (mots/minute). Si eff < wpm, les
          caractères restent à la vitesse wpm et seuls les espaces entre
          caractères et entre mots sont allongés (formule classique de l'ARRL :
          une unité d'espace = (60/eff - 37,2/wpm) / 19 secondes).
    """
    unit = 1.2 / wpm
    if eff and eff < wpm:
        gap_unit = max(unit, (60.0 / eff - 37.2 / wpm) / 19.0)
    else:
        gap_unit = unit
    u = max(1, int(round(unit * SR)))
    char_gap = int(round(3 * gap_unit * SR))
    word_gap = int(round(7 * gap_unit * SR))
    amp = 32767 * 0.8 * (volume / 100.0)
    dit, dah = _tone(u, freq, amp), _tone(3 * u, freq, amp)

    def silence(n):
        return array("h", [0]) * n

    data = array("h")
    data.extend(silence(int(0.3 * SR)))
    for wi, word in enumerate(text.split()):
        if wi:
            data.extend(silence(word_gap))
        for ci, ch in enumerate(word):
            if ci:
                data.extend(silence(char_gap))
            for ei, element in enumerate(MORSE[ch]):
                if ei:
                    data.extend(silence(u))
                data.extend(dit if element == "." else dah)
    data.extend(silence(int(0.15 * SR)))
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(data.tobytes())
    return len(data) / SR


# --------------------------------------------------------------------------
# Indicatifs radioamateurs
# --------------------------------------------------------------------------
F2 = "239"
F3 = "014568"
F4 = "012345689"
D19, D09 = "123456789", "0123456789"
US2 = ["A" + c for c in "ABCDEFGHIJKL"] + [p + c for p in "KNW" for c in string.ascii_uppercase]
JP = ["JA", "JE", "JF", "JG", "JH", "JI", "JJ", "JK", "JL", "JM", "JN", "JO", "JP", "JQ", "JR", "JS"]

# (poids, préfixes possibles, chiffres possibles, longueurs possibles du suffixe)
CALL_RULES = [
    (14, ["F"], F3, (3,)),                                      # France metropole
    (5, ["FM", "FG", "TK"], F3, (3,)),                          # France hors metropole
    (7, ["TM"], F4, (1,4)),                                     # France Indicatifs spéciaux
    (3, ["TX", "TO", "TK"], F4, (1,4)),                         # France Indicatifs spéciaux
    (7, ["F"], F2, (2,)),                                       # France ancien
    (6, ["K", "W", "N"], D09, (2, 3)),                          # États-Unis
    (8, US2, D09, (2, 3)),
    (14, ["DL", "DJ", "DK", "DF", "DG", "DH", "DB", "DC", "DD", "DA"], D19, (2, 3)),  # Allemagne
    (14, ["G", "M", "2E", "MM", "MW", "GM", "GW", "GI"], D09, (3,)),   # Royaume-Uni
    (3, JP, D09, (3,)),                                         # Japon
    (10, ["I", "IK", "IZ", "IW", "IU"], D09, (2, 3)),            # Italie
    (10, ["EA", "EB", "EC", "ED", "EE", "EF"], D19, (3,)),       # Espagne
    (9, ["CT", "CS"], D19, (3,)),                               # Portugal
    (9, ["PA", "PD", "PE", "PH", "PI"], D09, (2, 3)),           # Pays-Bas
    (8, ["ON", "OO", "OP", "OQ", "OR", "OT"], D19, (2, 3)),     # Belgique
    (5, ["HB"], "39", (3,)),                                    # Suisse
    (5, ["OE"], D19, (2, 3)),                                   # Autriche
    (5, ["LX"], D19, (2, 3)),                                   # Luxembourg
    (12, ["SP", "SQ", "SO", "SN", "SR"], D09, (2, 3)),           # Pologne
    (7, ["OK", "OL"], D19, (3,)),                               # Tchéquie
    (1, ["OM"], D19, (3,)),                                     # Slovaquie
    (2, ["HA"], D09, (3,)),                                     # Hongrie
    (2, ["YO"], D19, (3,)),                                     # Roumanie
    (1, ["LZ"], D19, (2, 3)),                                   # Bulgarie
    (1, ["SV"], D19, (3,)),                                     # Grèce
    (3, ["SM", "SA", "SK"], "01234567", (3,)),                  # Suède
    (2, ["LA"], D19, (3,)),                                     # Norvège
    (2, ["OZ"], D19, (3,)),                                     # Danemark
    (2, ["OH"], D19, (2, 3)),                                   # Finlande
    (1, ["TF"], D19, (3,)),                                     # Islande
    (2, ["EI"], D19, (2, 3)),                                   # Irlande
    (2, ["RA", "RK", "RN", "RU", "RV", "RW", "RX", "RZ", "UA", "R"], D19, (2, 3)),  # Russie
    (2, ["UR", "US", "UT"], "3456789", (3,)),                   # Ukraine
    (2, ["ES"], D19, (3,)),                                     # Estonie
    (1, ["YL"], D19, (2, 3)),                                   # Lettonie
    (1, ["LY"], D19, (2, 3)),                                   # Lituanie
    (1, ["9A"], D19, (2, 3)),                                   # Croatie
    (1, ["S5"], D09, (2, 3)),                                   # Slovénie
    (1, ["YU", "YT"], D19, (2, 3)),                             # Serbie
    (3, ["VE", "VA"], D19, (2, 3)),                             # Canada
    (3, ["VK"], D19, (2, 3)),                                   # Australie
    (1, ["ZL"], "1234", (2, 3)),                                # Nouvelle-Zélande
    (3, ["PY", "PU", "PP", "PT"], D19, (3,)),                   # Brésil
    (2, ["LU", "LW"], D19, (3,)),                               # Argentine
    (1, ["XE"], "123", (3,)),                                   # Mexique
    (1, ["CE"], D19, (3,)),                                     # Chili
    (1, ["ZS"], "123456", (2, 3)),                              # Afrique du Sud
    (1, ["CN"], "8", (3,)),                                     # Maroc
    (1, ["4X", "4Z"], D19, (3,)),                               # Israël
    (1, ["TA"], D19, (3,)),                                     # Turquie
    (3, ["BG", "BA", "BD", "BH", "BY"], D19, (3,)),             # Chine
    (1, ["HL"], "12345", (3,)),                                 # Corée du Sud
    (2, ["VU"], D19, (3,)),                                     # Inde
]


COUNTRY_PREFIXES = {
    "France": ["F"], "États-Unis": ["K", "W", "N"] + US2,
    "Allemagne": ["DL", "DJ", "DK", "DF", "DG", "DH", "DB", "DC", "DD", "DA"],
    "Royaume-Uni": ["G", "M", "2E", "MM", "MW", "GM", "GW", "GI"], "Japon": JP,
    "Italie": ["I", "IK", "IZ", "IW", "IU"], "Espagne": ["EA", "EB", "EC", "ED", "EE", "EF"],
    "Portugal": ["CT", "CS"], "Pays-Bas": ["PA", "PD", "PE", "PH", "PI"],
    "Belgique": ["ON", "OO", "OP", "OQ", "OR", "OT"], "Suisse": ["HB"], "Autriche": ["OE"],
    "Luxembourg": ["LX"], "Pologne": ["SP", "SQ", "SO", "SN", "SR"], "Tchéquie": ["OK", "OL"],
    "Slovaquie": ["OM"], "Hongrie": ["HA"], "Roumanie": ["YO"], "Bulgarie": ["LZ"],
    "Grèce": ["SV"], "Suède": ["SM", "SA", "SK"], "Norvège": ["LA"], "Danemark": ["OZ"],
    "Finlande": ["OH"], "Islande": ["TF"], "Irlande": ["EI"],
    "Russie": ["RA", "RK", "RN", "RU", "RV", "RW", "RX", "RZ", "UA", "R"],
    "Ukraine": ["UR", "US", "UT"], "Estonie": ["ES"], "Lettonie": ["YL"], "Lituanie": ["LY"],
    "Croatie": ["9A"], "Slovénie": ["S5"], "Serbie": ["YU", "YT"], "Canada": ["VE", "VA"],
    "Australie": ["VK"], "Nouvelle-Zélande": ["ZL"], "Brésil": ["PY", "PU", "PP", "PT"],
    "Argentine": ["LU", "LW"], "Mexique": ["XE"], "Chili": ["CE"], "Afrique du Sud": ["ZS"],
    "Maroc": ["CN"], "Israël": ["4X", "4Z"], "Turquie": ["TA"],
    "Chine": ["BG", "BA", "BD", "BH", "BY"], "Corée du Sud": ["HL"], "Inde": ["VU"],
}
PREFIX_COUNTRY = {p: country for country, prefixes in COUNTRY_PREFIXES.items() for p in prefixes}


def callsign_country(call):
    """Pays d'un indicatif : préfixe connu le plus long suivi d'un chiffre."""
    base = call.split("/")[0].upper()
    for n in range(len(base) - 1, 0, -1):
        if base[:n] in PREFIX_COUNTRY and base[n].isdigit():
            return PREFIX_COUNTRY[base[:n]]
    return ""


def generate_callsign():
    total = sum(r[0] for r in CALL_RULES)
    x = random.uniform(0, total)
    acc = 0
    for rule in CALL_RULES:
        acc += rule[0]
        if x <= acc:
            break
    _, prefixes, digits, lengths = rule
    suffix = "".join(random.choice(string.ascii_uppercase)
                     for _ in range(random.choice(lengths)))
    call = random.choice(prefixes) + random.choice(digits) + suffix
    r = random.random()
    if r < 0.06:
        call += "/P"
    elif r < 0.09:
        call += "/M"
    return call


# --------------------------------------------------------------------------
# Fichiers : listes et paramètres
# --------------------------------------------------------------------------
ENTRY_RE = re.compile(r"^(.*?)\s*\((.*)\)\s*$")


def parse_entry(line):
    """« QRZ? (Qui m'appelle) » -> ("QRZ?", "Qui m'appelle")."""
    line = line.strip()
    m = ENTRY_RE.match(line)
    if m and m.group(1).strip():
        return m.group(1).strip(), m.group(2).strip()
    return line, ""


def ensure_data_dir():
    """Crée le dossier des listes et y installe les listes fournies.

    Avec un dossier de données séparé (application .app de macOS), les listes
    fournies sont réinstallées quand leur version change ; une copie « .bak »
    de votre fichier précédent est alors conservée. La liste personnalisée
    n'est jamais écrasée.
    """
    os.makedirs(LISTS_DIR, exist_ok=True)
    if (os.path.abspath(LISTS_DIR) == os.path.abspath(DEFAULT_LISTS_DIR)
            or not os.path.isdir(DEFAULT_LISTS_DIR)):
        return
    marker = os.path.join(LISTS_DIR, ".version")
    try:
        with open(marker, encoding="utf-8") as f:
            current = f.read().strip()
    except OSError:
        current = ""
    update = current != str(LISTS_VERSION)
    for name in os.listdir(DEFAULT_LISTS_DIR):
        src = os.path.join(DEFAULT_LISTS_DIR, name)
        dest = os.path.join(LISTS_DIR, name)
        try:
            if not os.path.exists(dest):
                shutil.copy2(src, dest)
            elif update and name != LIST_BY_KEY["perso"][1]:
                with open(src, "rb") as a, open(dest, "rb") as b:
                    different = a.read() != b.read()
                if different:
                    shutil.copy2(dest, dest + ".bak")
                    shutil.copy2(src, dest)
        except OSError:
            pass
    if update:
        try:
            with open(marker, "w", encoding="utf-8") as f:
                f.write(str(LISTS_VERSION))
        except OSError:
            pass


def list_path(key):
    return os.path.join(LISTS_DIR, LIST_BY_KEY[key][1])


def load_list(path):
    """Liste de tuples (mot, explication)."""
    entries = []
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                word, expl = parse_entry(line)
                if key_text(word):
                    entries.append((word, expl))
    except OSError:
        pass
    return entries


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        s.update({k: v for k, v in saved.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    try:
        s["speed"] = clamp(int(s["speed"]), 5, 40)
        s["effective"] = clamp(int(s["effective"]), 5, 40)
        s["freq"] = clamp(int(s["freq"]), 450, 1000)
        s["volume"] = clamp(int(s["volume"]), 0, 100)
        s["voice_rate"] = clamp(int(s["voice_rate"]), -10, 10)
        s["voice_volume"] = clamp(int(s["voice_volume"]), 0, 100)
        s["auto_delay"] = round(clamp(float(s["auto_delay"]), 0.0, 5.0), 1)
        s["key_speed"] = clamp(int(s["key_speed"]), 5, 40)
        s["var_tone_hz"] = clamp(int(s["var_tone_hz"]), 0, 300)
        s["var_speed_pct"] = clamp(int(s["var_speed_pct"]), 0, 50)
    except (TypeError, ValueError):
        s = dict(DEFAULTS)
    for k in ("farnsworth", "voice_on", "read_explanation", "auto_next", "learn_enter",
              "morse_in", "sidetone", "morse_autovalidate", "var_tone", "var_speed"):
        s[k] = bool(s[k])
    if s["key_mode"] not in ("straight", "paddle"):
        s["key_mode"] = "straight"
    if s["iambic"] not in ("A", "B"):
        s["iambic"] = "A"
    if s["sidetone_mode"] not in ("simple", "cont_fast", "cont_mid", "cont_safe"):
        s["sidetone_mode"] = "simple"
    for k in ("key_straight", "key_dit", "key_dah"):
        s[k] = str(s[k]) if str(s[k]).startswith(("key:", "mouse:")) else ""
    s["learn_chars"] = "".join(c for c in LEARN_CHARS if c in str(s["learn_chars"]))
    if s["list"] not in LIST_BY_KEY:
        s["list"] = "fr"
    return s


def save_settings(s):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


# --------------------------------------------------------------------------
# Audio (lecture du morse) et synthèse vocale : outils du système uniquement
# --------------------------------------------------------------------------
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0) if SYSTEM == "Windows" else 0


class Audio:
    def __init__(self):
        self.tmpdir = tempfile.mkdtemp(prefix="cwwp_")
        self.counter = 0
        self.proc = None
        self.cmd = None
        if SYSTEM == "Darwin":
            self.cmd = ["afplay"]
        elif SYSTEM != "Windows":
            for cmd in (["paplay"], ["aplay", "-q"], ["play", "-q"],
                        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
                if shutil.which(cmd[0]):
                    self.cmd = cmd
                    break

    @property
    def available(self):
        return SYSTEM == "Windows" or self.cmd is not None

    def play(self, text, wpm, eff, freq, volume):
        self.stop()
        self.counter += 1
        path = os.path.join(self.tmpdir, "m%d.wav" % self.counter)
        build_wav(text, wpm, eff, freq, volume, path)
        self._purge(keep=path)
        try:
            if SYSTEM == "Windows":
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            elif self.cmd:
                self.proc = subprocess.Popen(
                    self.cmd + [path], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            self.proc = None

    def stop(self):
        try:
            if SYSTEM == "Windows":
                winsound.PlaySound(None, winsound.SND_PURGE)
            elif self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except Exception:
            pass
        self.proc = None

    def _purge(self, keep=None):
        for name in os.listdir(self.tmpdir):
            p = os.path.join(self.tmpdir, name)
            if p != keep:
                try:
                    os.remove(p)
                except OSError:
                    pass

    def cleanup(self):
        self.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)


def rate_to_wpm(n):
    """Vitesse d'élocution -10..+10 -> mots/minute (macOS say, espeak)."""
    return int(clamp(175 * (1.1 ** n), 80, 450))


class Speech:
    """Synthèse vocale du système : PowerShell (Windows), say (macOS), espeak-ng (Linux)."""

    def __init__(self):
        self.proc = None
        self.espeak = None
        if SYSTEM not in ("Windows", "Darwin"):
            self.espeak = shutil.which("espeak-ng") or shutil.which("espeak")
        self.voices = self._list_voices()   # [(libellé, valeur, langue)]
        self.lang_by_voice = {v: lang for _, v, lang in self.voices}

    @property
    def available(self):
        return SYSTEM in ("Windows", "Darwin") or self.espeak is not None

    def lang_of(self, voice):
        return self.lang_by_voice.get(voice, "")

    def busy(self):
        return self.proc is not None and self.proc.poll() is None

    @staticmethod
    def _run(cmd):
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=25,
                               creationflags=NOWIN)
            return r.stdout.decode("utf-8", "replace")
        except Exception:
            return ""

    def _list_voices(self):
        voices = []
        if SYSTEM == "Windows":
            out = self._run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                             "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                             "Add-Type -AssemblyName System.Speech;"
                             "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
                             ".GetInstalledVoices() | ForEach-Object "
                             "{ $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name }"])
            for line in out.splitlines():
                if "|" in line:
                    name, culture = line.strip().split("|", 1)
                    voices.append(("%s (%s)" % (name, culture), name, culture[:2].lower()))
        elif SYSTEM == "Darwin":
            for line in self._run(["say", "-v", "?"]).splitlines():
                m = re.match(r"^(.+?)\s{2,}([A-Za-z]{2,3}[_-][A-Za-z0-9]+)\s+#", line)
                if m:
                    name = m.group(1).strip()
                    voices.append(("%s (%s)" % (name, m.group(2)), name,
                                   m.group(2)[:2].lower()))
        elif self.espeak:
            for line in self._run([self.espeak, "--voices"]).splitlines()[1:]:
                parts = line.split()
                if len(parts) >= 5:
                    voices.append(("%s (%s)" % (parts[3], parts[1]), parts[4],
                                   parts[1][:2].lower()))
        voices.sort(key=lambda v: v[0].lower())
        return voices

    def say(self, text, voice="", rate=0, volume=100):
        self.stop()
        if not text.strip() or volume <= 0:
            return
        try:
            if SYSTEM == "Windows":
                env = dict(os.environ, CWTEXT=text, CWVOICE=voice or "",
                           CWRATE=str(int(rate)), CWVOL=str(int(volume)))
                script = ("Add-Type -AssemblyName System.Speech;"
                          "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                          "if($env:CWVOICE){try{$s.SelectVoice($env:CWVOICE)}catch{}};"
                          "$s.Rate=[int]$env:CWRATE;"
                          "$s.Volume=[int]$env:CWVOL;"
                          "$s.Speak($env:CWTEXT)")
                self.proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                    env=env, creationflags=NOWIN, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL)
            elif SYSTEM == "Darwin":
                # say produit un fichier, lu ensuite par afplay (volume réglable)
                out = os.path.join(tempfile.gettempdir(), "cwwp_say_%d.aiff" % os.getpid())
                env = dict(os.environ, CWV=voice or "", CWR=str(rate_to_wpm(rate)),
                           CWVOL="%.2f" % (volume / 100.0), CWF=out)
                script = ('say -r "$CWR" ${CWV:+-v "$CWV"} -o "$CWF" -f - '
                          '&& afplay -v "$CWVOL" "$CWF"; rm -f "$CWF"')
                self.proc = subprocess.Popen(
                    ["/bin/sh", "-c", script], env=env, stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
                self.proc.stdin.write(text.encode("utf-8"))
                self.proc.stdin.close()
            elif self.espeak:
                cmd = [self.espeak, "--stdin", "-s", str(rate_to_wpm(rate)),
                       "-a", str(int(volume * 2))]
                if voice:
                    cmd += ["-v", voice]
                self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                             stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL)
                self.proc.stdin.write(text.encode("utf-8"))
                self.proc.stdin.close()
        except Exception:
            self.proc = None

    def stop(self):
        p = self.proc
        self.proc = None
        try:
            if p and p.poll() is None:
                if SYSTEM == "Darwin":
                    os.killpg(os.getpgid(p.pid), signal.SIGTERM)
                else:
                    p.terminate()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------
DECODE = {v: k for k, v in MORSE.items()}
WHEEL_BUTTONS = (4, 5) if SYSTEM == "Linux" else ()   # molette = boutons 4 et 5 sous X11
# macOS : bits propres à chaque touche modificatrice (NX_DEVICE*KEYMASK)
MOD_BITS = {"Control_L": 0x1, "Control_R": 0x2000, "Shift_L": 0x2, "Shift_R": 0x4,
            "Alt_L": 0x20, "Alt_R": 0x40, "Meta_L": 0x8, "Meta_R": 0x10}
# macOS : codes matériels des touches (indépendants de la disposition et des touches mortes)
KEYCODE_NAMES = {
    54: "Command droit", 55: "Command gauche", 56: "Majuscule gauche", 57: "Verrouillage majuscule",
    58: "Option gauche", 59: "Contrôle gauche", 60: "Majuscule droite", 61: "Option droite",
    62: "Contrôle droit", 63: "fn", 49: "Espace", 48: "Tabulation", 51: "Effacer",
    117: "Suppr", 123: "Flèche gauche", 124: "Flèche droite", 125: "Flèche bas",
    126: "Flèche haut", 115: "Début", 119: "Fin", 116: "Page précédente", 121: "Page suivante",
}


# Touches modificatrices : le relevé « par code » ne distingue pas gauche et droite ;
# on utilise donc les indicateurs propres à chaque touche (NX_DEVICE*KEYMASK).
MODCODE_BITS = {59: 0x1, 62: 0x2000, 56: 0x2, 60: 0x4, 58: 0x20, 61: 0x40,
                55: 0x8, 54: 0x10, 57: 0x10000}
# noms de touches modificatrices de Tk -> code matériel
KEYSYM_CODES = {"Control_L": 59, "Control_R": 62, "Shift_L": 56, "Shift_R": 60,
                "Alt_L": 58, "Alt_R": 61, "Meta_L": 55, "Meta_R": 54}


def same_key(a, b):
    """Deux affectations désignent-elles la même touche (même code matériel) ?"""
    if a and a.startswith("kc:") and b and b.startswith("kc:"):
        return a.split(":")[1] == b.split(":")[1]
    return a == b
# Linux (X11) : la répétition automatique d'une touche envoie de fausses libérations
DEFER_MS = 8 if SYSTEM == "Linux" else 0


class TkSched:
    """Horloge et minuteries de Tkinter (remplaçable pour les tests)."""

    def __init__(self, root):
        self.root = root

    def now(self):
        return time.perf_counter()

    def after(self, seconds, fn):
        return self.root.after(max(0, int(round(seconds * 1000))), fn)

    def cancel(self, ident):
        try:
            self.root.after_cancel(ident)
        except Exception:
            pass


class Keyer:
    """Décodeur de manipulation morse : pioche ou clé double contact (iambic A/B).

    Pioche : la durée de l'appui donne le point (< 2 unités) ou le trait.
    Double contact : la clé génère elle-même les points (1 unité) et les traits
    (3 unités), séparés d'une unité. Si les deux contacts sont pressés ensemble,
    les éléments alternent (iambic). Mode B : le contact opposé pressé pendant un
    élément est mémorisé, d'où un élément supplémentaire au relâchement.
    Mode A : seul l'état des contacts à la fin de l'élément compte.
    Séparation : plus de 2,5 unités de silence = fin du caractère ; plus de
    5 unités = fin du mot. (Unité = 1,2 / vitesse en mots par minute.)
    """

    def __init__(self, sched, sidetone=None, on_symbol=None, on_char=None,
                 on_word=None, on_active=None):
        self.sched = sched
        self.sidetone = sidetone
        self.on_symbol = on_symbol
        self.on_char = on_char
        self.on_word = on_word
        self.on_active = on_active
        self.mode = "straight"
        self.iambic = "A"
        self.wpm = 15.0
        self._timers = {}
        self.reset()

    def configure(self, mode, iambic, wpm):
        if mode != self.mode:
            self.reset()
        self.mode, self.iambic, self.wpm = mode, iambic, float(wpm)

    def unit(self):
        return 1.2 / self.wpm

    # --- utilitaires ---
    def _cancel(self, name):
        ident = self._timers.pop(name, None)
        if ident is not None:
            self.sched.cancel(ident)

    def _set(self, name, seconds, fn):
        self._cancel(name)

        def fire():
            self._timers.pop(name, None)
            fn()
        self._timers[name] = self.sched.after(seconds, fire)

    def _call(self, fn, *args):
        if fn:
            fn(*args)

    def _sym(self):
        self._call(self.on_symbol, self.symbol)

    def reset(self):
        for name in list(self._timers):
            self._cancel(name)
        self.symbol = ""
        self.down = False
        self.t_down = 0.0
        self.t_end = 0.0
        self.pad = {"dit": False, "dah": False}
        self.latch = {"dit": False, "dah": False}
        self.busy = False
        self.cur = None
        if self.sidetone:
            self.sidetone("off")
        self._sym()

    def _schedule_char(self, t_end):
        u = self.unit()
        now = self.sched.now()
        self._set("char", max(0.0, t_end + 2.5 * u - now), self._end_char)
        self._set("word", max(0.0, t_end + 5.0 * u - now), self._end_word)

    def _end_char(self):
        if not self.symbol:
            return
        ch = DECODE.get(self.symbol, "*")
        self.symbol = ""
        self._sym()
        self._call(self.on_char, ch)

    def _end_word(self):
        self._call(self.on_word)

    # --- pioche ---
    def straight_down(self, t=None):
        if self.mode != "straight" or self.down:
            return
        self.down = True
        self.t_down = self.sched.now() if t is None else t
        self._cancel("char")
        self._cancel("word")
        self._call(self.on_active)
        if self.sidetone:
            self.sidetone("on")

    def straight_up(self, t=None):
        if self.mode != "straight" or not self.down:
            return
        self.down = False
        t = self.sched.now() if t is None else t
        if self.sidetone:
            self.sidetone("off")
        self.symbol += "." if (t - self.t_down) < 2 * self.unit() else "-"
        self._sym()
        self._schedule_char(t)

    # --- double contact ---
    def paddle(self, which, down):
        if self.mode != "paddle":
            return
        self.pad[which] = down
        if not down:
            return
        if self.busy:
            if self.iambic == "B":
                self.latch[which] = True
        else:
            self._start(which)

    def _start(self, which):
        self._cancel("char")
        self._cancel("word")
        self.busy = True
        self.cur = which
        self._call(self.on_active)
        opp = "dah" if which == "dit" else "dit"
        self.latch = {"dit": False, "dah": False}
        if self.iambic == "B" and self.pad[opp]:
            self.latch[opp] = True
        duration = (1 if which == "dit" else 3) * self.unit()
        if self.sidetone:
            self.sidetone("element", which, duration)
        self._set("elem", duration, self._end_element)

    def _end_element(self):
        self.symbol += "." if self.cur == "dit" else "-"
        self._sym()
        self.t_end = self.sched.now()
        self._set("elem", self.unit(), self._after_gap)

    def _after_gap(self):
        cur = self.cur
        opp = "dah" if cur == "dit" else "dit"
        if self.pad[opp] or self.latch[opp]:
            nxt = opp
        elif self.pad[cur] or self.latch[cur]:
            nxt = cur
        else:
            nxt = None
        if nxt:
            self._start(nxt)
        else:
            self.busy = False
            self._schedule_char(self.t_end)


class MacMouse:
    """Lecture directe de l'état des boutons de la souris sous macOS.

    Tk ne signale pas toujours un second bouton pressé pendant que le premier
    est maintenu (cas de la clé double contact : les deux contacts ensemble).
    On interroge donc le système (NSEvent.pressedMouseButtons) en complément.
    """

    def __init__(self):
        self.ok = False
        try:
            import ctypes
            import ctypes.util
            objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc")
                                           or "/usr/lib/libobjc.A.dylib")
            objc.objc_getClass.restype = ctypes.c_void_p
            objc.objc_getClass.argtypes = [ctypes.c_char_p]
            objc.sel_registerName.restype = ctypes.c_void_p
            objc.sel_registerName.argtypes = [ctypes.c_char_p]
            self._cls = objc.objc_getClass(b"NSEvent")
            self._sel = objc.sel_registerName(b"pressedMouseButtons")
            proto = ctypes.CFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p)
            self._send = proto(("objc_msgSend", objc))
            self._sel_mod = objc.sel_registerName(b"modifierFlags")
            self.ok = bool(self._cls) and self.pressed() is not None and self.modifiers() >= 0
        except Exception:
            self.ok = False
        # état d'une touche par son code matériel : sans dépendre de Tk ni des touches mortes
        self.keys_ok = False
        self._ks = None
        self._fl = None
        if self.ok:
            try:
                import ctypes
                fw = ctypes.cdll.LoadLibrary(
                    "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
                fn = fw.CGEventSourceKeyState
                fn.restype = ctypes.c_ubyte
                fn.argtypes = [ctypes.c_int32, ctypes.c_uint16]
                fn(1, 0)
                self._ks = fn
                self.keys_ok = True
                try:
                    fl = fw.CGEventSourceFlagsState
                    fl.restype = ctypes.c_uint64
                    fl.argtypes = [ctypes.c_int32]
                    fl(1)
                    self._fl = fl
                except Exception:
                    self._fl = None
            except Exception:
                self.keys_ok = False

    def flags(self):
        """Indicateurs des modificateurs (gauche / droite distincts), deux sources cumulées."""
        value = 0
        try:
            value |= self.modifiers()
        except Exception:
            pass
        if self._fl is not None:
            try:
                value |= int(self._fl(1))
            except Exception:
                pass
        return value

    def key_state(self, code):
        """La touche de code matériel « code » est-elle enfoncée ?"""
        bit = MODCODE_BITS.get(code)
        if bit is not None:
            return bool(self.flags() & bit)
        return bool(self._ks(1, code))

    def keys_down(self):
        flags = self.flags()
        down = {c for c, bit in MODCODE_BITS.items() if flags & bit}
        down |= {c for c in range(128) if c not in MODCODE_BITS and self._ks(1, c)}
        return down

    def debug(self):
        """Texte de diagnostic : ce que le système indique en ce moment."""
        try:
            ns = self.modifiers()
        except Exception:
            ns = -1
        cg = int(self._fl(1)) if self._fl is not None else -1
        keys = sorted(c for c in range(128) if c not in MODCODE_BITS and self._ks(1, c))
        mods = sorted(c for c, bit in MODCODE_BITS.items() if self.flags() & bit)
        return "drapeaux NS=0x%x CG=0x%x · modificateurs %s · touches %s · boutons %s" % (
            max(ns, 0), max(cg, 0), mods, keys, sorted(self.pressed()))

    def pressed(self):
        """Numéros de boutons Tk actuellement enfoncés (1 = gauche, 2 = droit, 3 = milieu...)."""
        mask = int(self._send(self._cls, self._sel))
        return {i + 1 for i in range(8) if (mask >> i) & 1}

    def modifiers(self):
        """Indicateurs des touches modificatrices (bits « gauche » / « droite » distincts)."""
        return int(self._send(self._cls, self._sel_mod))


def write_tone(path, seconds, freq, volume, loop=False):
    """Fichier WAV d'une tonalité (tonalité de retour pendant la manipulation)."""
    amp = 32767 * 0.8 * (volume / 100.0)
    if loop:       # nombre entier de périodes : bouclage sans claquement
        cycles = max(1, int(round(max(0.1, seconds) * freq)))
        n = int(round(SR * cycles / float(freq)))
        w = 2 * math.pi * cycles / n
        data = array("h", (int(amp * math.sin(w * i)) for i in range(n)))
    else:
        data = _tone(max(1, int(seconds * SR)), freq, amp)
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(data.tobytes())


class MacSound:
    """Lecture de sons courts sans lancer de processus (NSSound, via ctypes).

    Le son démarre en quelques millisecondes, ce qui est indispensable pour la
    tonalité de retour pendant la manipulation.
    """

    def __init__(self):
        self.ok = False
        try:
            import ctypes
            import ctypes.util
            self.ct = ctypes
            self.objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc")
                                                or "/usr/lib/libobjc.A.dylib")
            try:
                ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AppKit.framework/AppKit")
            except OSError:
                pass
            o = self.objc
            o.objc_getClass.restype = ctypes.c_void_p
            o.objc_getClass.argtypes = [ctypes.c_char_p]
            o.sel_registerName.restype = ctypes.c_void_p
            o.sel_registerName.argtypes = [ctypes.c_char_p]
            self.NSSound = o.objc_getClass(b"NSSound")
            self.NSString = o.objc_getClass(b"NSString")
            sel = o.sel_registerName
            self.s_str, self.s_alloc = sel(b"stringWithUTF8String:"), sel(b"alloc")
            self.s_init, self.s_loops = sel(b"initWithContentsOfFile:byReference:"), sel(b"setLoops:")
            self.s_play, self.s_stop = sel(b"play"), sel(b"stop")
            self.s_vol, self.s_isp = sel(b"setVolume:"), sel(b"isPlaying")
            c = ctypes
            self.m_str = self._proto(c.c_void_p, c.c_char_p)
            self.m_alloc = self._proto(c.c_void_p)
            self.m_init = self._proto(c.c_void_p, c.c_void_p, c.c_ubyte)
            self.m_loops = self._proto(None, c.c_ubyte)
            self.m_bool = self._proto(c.c_ubyte)
            self.m_setvol = self._proto(None, c.c_float)
            self.ok = bool(self.NSSound and self.NSString)
        except Exception:
            self.ok = False

    def _proto(self, restype, *argtypes):
        c = self.ct
        return c.CFUNCTYPE(restype, c.c_void_p, c.c_void_p, *argtypes)(("objc_msgSend", self.objc))

    def load(self, path, loop=False):
        try:
            text = self.m_str(self.NSString, self.s_str, path.encode("utf-8"))
            snd = self.m_alloc(self.NSSound, self.s_alloc)
            snd = self.m_init(snd, self.s_init, text, 0)
            if not snd:
                return None
            if loop:
                self.m_loops(snd, self.s_loops, 1)
            return snd
        except Exception:
            return None

    def play(self, snd):
        try:
            self.m_bool(snd, self.s_stop)       # un son déjà en cours ne peut pas être relancé
            return bool(self.m_bool(snd, self.s_play))
        except Exception:
            return False

    def stop(self, snd):
        try:
            self.m_bool(snd, self.s_stop)
        except Exception:
            pass

    def set_volume(self, snd, volume):
        try:
            self.m_setvol(snd, self.s_vol, float(volume))
        except Exception:
            pass

    def is_playing(self, snd):
        try:
            return bool(self.m_bool(snd, self.s_isp))
        except Exception:
            return False


class GatedTone:
    """Tonalité continue (muette) dont on ouvre / ferme le volume par courtes rampes.

    Le son est déjà en cours de lecture : il démarre sans délai, et l'arrêt
    progressif supprime le « plop » d'une coupure brutale.
    """
    UP_MS, DOWN_MS = 4, 8

    def __init__(self, mac, sched):
        self.mac, self.sched = mac, sched
        self.snd = None
        self.freq = None
        self.level = 0.0
        self.ramp = []
        self.pulse = None

    def prepare(self, directory, freq):
        if self.snd and self.freq == freq:
            self._ensure()
            return True
        self.release()
        path = os.path.join(directory, "gate_%d.wav" % freq)
        try:
            write_tone(path, 3.0, freq, 100, loop=True)
        except OSError:
            return False
        snd = self.mac.load(path, loop=True)
        if not snd:
            return False
        self.snd, self.freq, self.level = snd, freq, 0.0
        self.mac.set_volume(snd, 0.0)
        self.mac.play(snd)
        return True

    def _ensure(self):
        if self.snd and not self.mac.is_playing(self.snd):
            self.mac.set_volume(self.snd, self.level)
            self.mac.play(self.snd)

    def _cancel(self):
        for ident in self.ramp:
            self.sched.cancel(ident)
        self.ramp = []

    def _cancel_pulse(self):
        if self.pulse is not None:
            self.sched.cancel(self.pulse)
            self.pulse = None

    def _set(self, value):
        self.level = value
        self.mac.set_volume(self.snd, value)

    def _go(self, target, ms):
        self._cancel()
        start = self.level
        steps = max(1, int(ms))
        for i in range(1, steps + 1):
            value = start + (target - start) * i / steps
            if i == 1:
                self._set(value)                 # premier pas immédiat
            else:
                self.ramp.append(self.sched.after((i - 1) * 0.001, lambda v=value: self._set(v)))

    def on(self, volume):
        if self.snd:
            self._cancel_pulse()
            self._ensure()
            self._go(volume / 100.0, self.UP_MS)

    def off(self):
        if self.snd:
            self._cancel_pulse()
            self._go(0.0, self.DOWN_MS)

    def pulse_for(self, seconds, volume):
        if self.snd:
            self.on(volume)
            self.pulse = self.sched.after(seconds, self._pulse_end)

    def _pulse_end(self):
        self.pulse = None
        self._go(0.0, self.DOWN_MS)

    def release(self):
        self._cancel()
        self._cancel_pulse()
        if self.snd:
            self.mac.stop(self.snd)
        self.snd = None
        self.freq = None


class WinTone:
    """Windows : tonalité produite en continu (waveOut), enveloppe douce.

    Un petit flux audio tourne en permanence (silence quand la clé est relâchée) ;
    la hausse du volume à l'appui (4 ms) et la baisse au relâchement (8 ms) sont
    calculées échantillon par échantillon : pas de « plop ».
    Robustesse : le fil audio est réveillé par un événement du système (et non
    par une attente chronométrée), il a une priorité élevée, et la taille des
    tampons est réglable (plus grands = plus sûrs, mais un peu plus de retard).
    """
    SR_W = 22050
    UP_MS, DOWN_MS = 4, 8

    def __init__(self, sched, buf_ms=5, nbuf=4, lib=None, k32=None):
        self.sched = sched
        self.buf_ms, self.nbuf = buf_ms, nbuf
        self.params = (buf_ms, nbuf)
        self.lib = lib                # winmm (remplaçable pour les tests)
        self.k32 = k32                # kernel32 (idem)
        self.event = None
        self.alive = False
        self.freq = None
        self.target = 0.0
        self.gain = 0.0
        self.phase = 0.0
        self.pulse = None
        self.thread = None
        self.hwo = None
        self.bufs = []

    @property
    def snd(self):
        return self.alive

    @staticmethod
    def _setup(fn, argtypes, restype):
        try:
            fn.argtypes = argtypes
            fn.restype = restype
        except AttributeError:
            pass

    # --- ouverture / fermeture du périphérique ---
    def _open(self):
        import ctypes as c

        class WAVEFORMATEX(c.Structure):
            _pack_ = 1
            _fields_ = [("wFormatTag", c.c_uint16), ("nChannels", c.c_uint16),
                        ("nSamplesPerSec", c.c_uint32), ("nAvgBytesPerSec", c.c_uint32),
                        ("nBlockAlign", c.c_uint16), ("wBitsPerSample", c.c_uint16),
                        ("cbSize", c.c_uint16)]

        class WAVEHDR(c.Structure):
            pass
        WAVEHDR._fields_ = [("lpData", c.c_void_p), ("dwBufferLength", c.c_uint32),
                            ("dwBytesRecorded", c.c_uint32), ("dwUser", c.c_size_t),
                            ("dwFlags", c.c_uint32), ("dwLoops", c.c_uint32),
                            ("lpNext", c.c_void_p), ("reserved", c.c_size_t)]
        lib = self.lib or c.windll.winmm
        k32 = self.k32 or c.windll.kernel32
        self.lib, self.k32 = lib, k32
        st = self._setup
        hdr_p = c.POINTER(WAVEHDR)
        st(lib.waveOutOpen, [c.POINTER(c.c_void_p), c.c_uint, c.POINTER(WAVEFORMATEX),
                             c.c_size_t, c.c_size_t, c.c_uint32], c.c_uint)
        for name in ("waveOutPrepareHeader", "waveOutWrite", "waveOutUnprepareHeader"):
            st(getattr(lib, name), [c.c_void_p, hdr_p, c.c_uint], c.c_uint)
        st(lib.waveOutReset, [c.c_void_p], c.c_uint)
        st(lib.waveOutClose, [c.c_void_p], c.c_uint)
        st(k32.CreateEventW, [c.c_void_p, c.c_int, c.c_int, c.c_wchar_p], c.c_void_p)
        st(k32.WaitForSingleObject, [c.c_void_p, c.c_uint32], c.c_uint32)
        st(k32.CloseHandle, [c.c_void_p], c.c_int)
        st(k32.GetCurrentThread, [], c.c_void_p)
        st(k32.SetThreadPriority, [c.c_void_p, c.c_int], c.c_int)
        try:
            ev = k32.CreateEventW(None, 0, 0, None)
        except Exception:
            ev = None
        self.event = ev or None
        fmt = WAVEFORMATEX(1, 1, self.SR_W, self.SR_W * 2, 2, 16, 0)
        hwo = c.c_void_p()
        flags = 0x00050000 if self.event else 0            # CALLBACK_EVENT
        if lib.waveOutOpen(c.byref(hwo), 0xFFFFFFFF, c.byref(fmt),
                           self.event or 0, 0, flags) != 0 or not hwo.value:
            return False
        self.hwo = hwo
        self.n = int(self.SR_W * self.buf_ms / 1000.0)
        self.nbytes = self.n * 2
        self.zero = bytes(self.nbytes)
        self.bufs = []
        for _ in range(self.nbuf):
            buf = c.create_string_buffer(self.nbytes)
            hdr = WAVEHDR()
            hdr.lpData = c.addressof(buf)
            hdr.dwBufferLength = self.nbytes
            lib.waveOutPrepareHeader(hwo, c.byref(hdr), c.sizeof(hdr))
            lib.waveOutWrite(hwo, c.byref(hdr), c.sizeof(hdr))
            self.bufs.append((hdr, buf))
        return True

    def prepare(self, directory, freq):
        if self.alive and self.freq == freq:
            return True
        self.release()
        try:
            sys.setswitchinterval(0.001)      # le fil audio n'attend pas 5 ms pour parler
        except Exception:
            pass
        try:
            if not self._open():
                self.release()
                return False
        except Exception:
            self.release()
            return False
        self.freq = freq
        self.target = self.gain = 0.0
        self.alive = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return True

    # --- fabrication du son (fil d'exécution séparé) ---
    def _fill(self, buf):
        import ctypes as c
        tgt, g = self.target, self.gain
        if g == 0.0 and tgt == 0.0:
            c.memmove(buf, self.zero, self.nbytes)
            return
        up = max(tgt, 0.05) / (self.UP_MS * self.SR_W / 1000.0)
        down = 1.0 / (self.DOWN_MS * self.SR_W / 1000.0)
        step = 2 * math.pi * self.freq / self.SR_W
        ph = self.phase
        amp = 32767 * 0.8
        out = array("h", [0]) * self.n
        for i in range(self.n):
            if g < tgt:
                g = min(tgt, g + up)
            elif g > tgt:
                g = max(tgt, g - down)
            out[i] = int(amp * g * math.sin(ph))
            ph += step
        self.phase = ph % (2 * math.pi)
        self.gain = g
        if sys.byteorder == "big":
            out.byteswap()
        c.memmove(buf, out.tobytes(), self.nbytes)

    def _run(self):
        import ctypes as c
        k32 = self.k32
        try:
            k32.SetThreadPriority(k32.GetCurrentThread(), 2)   # THREAD_PRIORITY_HIGHEST
        except Exception:
            pass
        period = False
        if not self.event:
            try:
                c.windll.winmm.timeBeginPeriod(1)
                period = True
            except Exception:
                pass
        try:
            while self.alive:
                if self.event:
                    k32.WaitForSingleObject(self.event, 20)    # réveillé par le système
                else:
                    time.sleep(0.001)
                for hdr, buf in self.bufs:
                    if hdr.dwFlags & 1:                        # WHDR_DONE : tampon rejoué
                        self._fill(buf)
                        self.lib.waveOutWrite(self.hwo, c.byref(hdr), c.sizeof(hdr))
        except Exception:
            self.alive = False
        finally:
            if period:
                try:
                    c.windll.winmm.timeEndPeriod(1)
                except Exception:
                    pass

    # --- commandes (appelées par l'interface) ---
    def _cancel_pulse(self):
        if self.pulse is not None:
            self.sched.cancel(self.pulse)
            self.pulse = None

    def on(self, volume):
        if self.alive:
            self._cancel_pulse()
            self.target = max(0.0, min(1.0, volume / 100.0))

    def off(self):
        if self.alive:
            self._cancel_pulse()
            self.target = 0.0

    def pulse_for(self, seconds, volume):
        if self.alive:
            self.on(volume)
            self.pulse = self.sched.after(seconds, self._pulse_end)

    def _pulse_end(self):
        self.pulse = None
        self.target = 0.0

    def release(self):
        import ctypes as c
        self.alive = False
        self.target = 0.0
        self._cancel_pulse()
        th, self.thread = self.thread, None
        if th is not None and th is not threading.current_thread():
            th.join(1.0)
        if self.hwo is not None and self.lib is not None:
            try:
                self.lib.waveOutReset(self.hwo)
                for hdr, _buf in self.bufs:
                    self.lib.waveOutUnprepareHeader(self.hwo, c.byref(hdr), c.sizeof(hdr))
                self.lib.waveOutClose(self.hwo)
            except Exception:
                pass
        if self.event and self.k32 is not None:
            try:
                self.k32.CloseHandle(self.event)
            except Exception:
                pass
        self.event = None
        self.hwo = None
        self.bufs = []
        self.freq = None


class Sidetone:
    """Tonalité de retour pendant la manipulation.

    macOS et Windows : tonalité continue modulée en volume (démarrage immédiat,
    sans « plop »). Linux : lecteur externe (léger retard).
    """

    def __init__(self, player_cmd, sched=None):
        self.dir = tempfile.mkdtemp(prefix="cwst_")
        self.cmd = player_cmd
        self.proc = None
        self.cache = {}
        self.sig = None
        self.gate = None
        if SYSTEM == "Darwin" and sched is not None:
            mac = MacSound()
            if mac.ok:
                self.gate = GatedTone(mac, sched)
        self.sched = sched
        self.mode = "simple"                      # Windows : voir WIN_MODES

    # Windows : (taille d'un tampon en ms, nombre de tampons)
    WIN_MODES = {"cont_fast": (5, 4), "cont_mid": (10, 4), "cont_safe": (20, 4)}

    def set_mode(self, mode):
        """Windows : choisit la méthode (simple = PlaySound, ou flux continu)."""
        if SYSTEM != "Windows" or self.sched is None:
            return
        self.mode = mode
        want = self.WIN_MODES.get(mode)
        if want is None:
            if self.gate:
                self.gate.release()
                self.gate = None
        elif getattr(self.gate, "params", None) != want:
            if self.gate:
                self.gate.release()
            self.gate = WinTone(self.sched, want[0], want[1])

    def describe(self):
        if self.gate and self.gate.snd:
            if SYSTEM == "Windows":
                return "flux continu (%d ms x %d)" % self.gate.params
            return "système audio (volume modulé)"
        if SYSTEM == "Windows":
            if self.mode != "simple":
                return "PlaySound (repli : le flux continu n'a pas pu démarrer)"
            return "PlaySound (simple)"
        if self.gate:
            return "système audio (en attente)"
        return "lecteur externe" if self.cmd else "aucun lecteur audio"

    def _file(self, kind, seconds, freq, volume):
        key = (kind, round(seconds, 3), freq, volume)
        path = self.cache.get(key)
        if not path:
            path = os.path.join(self.dir, "t%d.wav" % len(self.cache))
            write_tone(path, seconds, freq, volume, loop=(kind == "loop"))
            self.cache[key] = path
        return path

    def prepare(self, freq, volume, wpm):
        """Prépare le son à l'avance (aucun retard au premier appui)."""
        if self.gate:
            if self.gate.prepare(self.dir, freq):
                return
            self.gate = None                      # repli : lecteur externe
        sig = (freq, volume, round(wpm, 2))
        if sig != self.sig:
            self.sig = sig
            for path in self.cache.values():
                try:
                    os.remove(path)
                except OSError:
                    pass
            self.cache.clear()
        unit = 1.2 / wpm
        self._file("loop", 0.5, freq, volume)
        for n in (1, 3):
            self._file("el", n * unit, freq, volume)

    def _play(self, path, loop=False):
        try:
            if SYSTEM == "Windows":
                flags = winsound.SND_FILENAME | winsound.SND_ASYNC
                if loop:
                    flags |= winsound.SND_LOOP
                winsound.PlaySound(path, flags)
            elif self.cmd:
                self.stop()
                self.proc = subprocess.Popen(
                    self.cmd + [path], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            self.proc = None

    def element(self, seconds, freq, volume):
        if self.gate:
            self.gate.pulse_for(seconds, volume)
        else:
            self._play(self._file("el", seconds, freq, volume))

    def start(self, freq, volume):
        if self.gate:
            self.gate.on(volume)
        elif SYSTEM == "Windows":
            self._play(self._file("loop", 0.5, freq, volume), loop=True)
        else:
            self._play(self._file("long", 6.0, freq, volume))

    def stop(self):
        try:
            if self.gate:
                self.gate.off()
            elif SYSTEM == "Windows":
                winsound.PlaySound(None, winsound.SND_PURGE)
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except Exception:
            pass
        self.proc = None

    def release(self):
        """Arrête la tonalité continue (fin de la manipulation)."""
        if self.gate:
            self.gate.release()

    def cleanup(self):
        self.stop()
        self.release()
        shutil.rmtree(self.dir, ignore_errors=True)


def describe_key(kid):
    if not kid:
        return "non attribué"
    if kid.startswith("kc:"):
        parts = kid.split(":", 2)
        return "Clavier : %s" % (parts[2] if len(parts) > 2 else "touche n° " + parts[1])
    if kid.startswith("key:"):
        return "Clavier : touche « %s »" % kid[4:]
    if kid.startswith("mouse:"):
        return "Souris : bouton %s" % kid[6:]
    return "non attribué"


class ScrollFrame(ttk.Frame):
    """Zone défilante : toute la fenêtre reste accessible sur un petit écran."""

    def __init__(self, parent):
        super().__init__(parent)
        bg = ttk.Style().lookup("TFrame", "background") or None
        self.canvas = tk.Canvas(self, highlightthickness=0)
        if bg:
            self.canvas.configure(background=bg)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.vbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas, padding=10)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.on_width = None
        self.canvas.bind("<Configure>", self._canvas_configure)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, self._wheel, add="+")

    def _canvas_configure(self, e):
        self.canvas.itemconfigure(self.win, width=e.width)
        if self.on_width:
            self.on_width(e.width)

    def _wheel(self, e):
        if not str(e.widget).startswith(str(self.canvas)):
            return
        if getattr(e, "num", 0) == 4:
            step = -1
        elif getattr(e, "num", 0) == 5:
            step = 1
        elif SYSTEM == "Windows":
            step = -int(e.delta / 120) or (-1 if e.delta > 0 else 1)
        else:
            step = -int(e.delta) or (-1 if e.delta > 0 else 1)
        self.canvas.yview_scroll(step, "units")

    def scroll_to(self, widget):
        def go():
            self.update_idletasks()
            total = self.inner.winfo_height()
            if total > 0:
                self.canvas.yview_moveto(max(0.0, min(1.0, widget.winfo_y() / total)))
        self.after(60, go)


class App:
    def __init__(self, root):
        self.root = root
        ensure_data_dir()
        self.s = load_settings()
        self.audio = Audio()
        self.speech = Speech()
        self.running = False
        self.state = "idle"                 # idle | asking | revealed
        self.word = ""
        self.expl = ""
        self.keytext = ""
        self.words = None                   # cache de la liste choisie
        self.last_word = None
        self.fails_word = 0
        self.cur_wpm = float(self.s["speed"])
        self.cur_eff = float(self.eff_now())
        self.last_timing = self.timing()
        self.found = 0
        self.failed = 0
        self.auto_id = None
        self.learn = {}                     # statistiques de l'apprentissage
        self.sess = None                    # session d'exercice en cours (scores enregistrés)
        self.capture = None                 # rôle en cours d'affectation d'une touche
        self.down_ids = {}                  # touches / boutons actuellement enfoncés -> rôle
        self.pending_up = {}                # libérations en attente (filtre de répétition)
        self.train_text = ""
        self.validate_id = None
        self.sched = TkSched(root)
        self.sidetone = Sidetone(self.audio.cmd, self.sched)
        self.label_wait = None              # (rôle, code, heure) : nom de touche à compléter
        self._snap = None                   # état des touches au début de l'affectation
        self.mouse = MacMouse() if SYSTEM == "Darwin" else None
        self.poll_id = None
        self.last_raw = "aucun"
        self.build_ui()
        self.keyer = Keyer(self.sched, sidetone=self.cb_sidetone, on_symbol=self.cb_symbol,
                           on_char=self.cb_char, on_word=self.cb_word, on_active=self.cb_active)
        self.apply_keyer_settings()
        self.update_training_view()
        if self.mouse and self.mouse.ok:
            self._poll_inputs()
        self.update_info()
        self.update_scores()
        if not self.audio.available:
            messagebox.showwarning(
                APP_NAME,
                "Aucun lecteur audio en ligne de commande n'a été trouvé.\n"
                "Sous Linux, installez par exemple : pulseaudio-utils (paplay) "
                "ou alsa-utils (aplay).")

    # ----- construction -----
    def build_ui(self):
        root = self.root
        root.title("%s %s" % (APP_NAME, APP_VERSION))
        self.set_window_icon()
        root.geometry("820x860")
        root.minsize(720, 560)
        self.list_map = {label: key for key, label, _, _ in LISTS}
        ttk.Label(root, text="%s  %s" % (APP_NAME, APP_VERSION), font=("Helvetica", 16, "bold"),
                  padding=(10, 8, 10, 0)).pack(anchor="w")
        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=6, pady=(4, 6))
        self.tab_ex = ScrollFrame(self.nb)
        self.tab_learn = ScrollFrame(self.nb)
        self.tab_par = ScrollFrame(self.nb)
        self.nb.add(self.tab_ex, text="Exercice")
        self.nb.add(self.tab_learn, text="Apprentissage")
        self.nb.add(self.tab_par, text="Paramètres")
        self.tab_about = ttk.Frame(self.nb)
        self.nb.add(self.tab_about, text="A propos")
        self.build_about(self.tab_about)
        self.nb.select(self.tab_ex)                  # onglet affiché au démarrage
        self.scroll = self.tab_ex                    # défilement vers l'exercice / les résultats
        self.build_params(self.tab_par.inner)
        self.build_learning(self.tab_learn.inner)
        self.build_exercise(self.tab_ex.inner)
        self.build_results(self.tab_ex.inner)
        root.update_idletasks()
        try:
            first = next(iter(self.learn_checks.values()))
            self.learn_cell = max(36, first.winfo_reqwidth() + 4)
        except Exception:
            pass
        self.tab_ex.on_width = self.on_resize_ex
        self.tab_learn.on_width = self.on_resize_learn
        self.on_resize_ex(max(400, root.winfo_width() - 40))
        root.bind_all("<Control-r>", lambda e: self.repeat())
        root.bind_all("<Control-s>", lambda e: self.solution())
        root.bind_all("<Control-n>", lambda e: self.skip())
        for seq, fn in (("<KeyPress>", self.on_kd), ("<KeyRelease>", self.on_ku),
                        ("<ButtonPress>", self.on_md), ("<ButtonRelease>", self.on_mu)):
            root.bind_all(seq, fn, add="+")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_about(self, tab):
        """Onglet « A propos » : version et auteur en haut, documentation défilante en bas."""
        top = ttk.Frame(tab, padding=(10, 14, 10, 8))
        top.pack(fill="x")
        ttk.Label(top, text="%s - %s" % (APP_NAME, APP_VERSION),
                  font=("Helvetica", 16, "bold")).pack(anchor="w")
        ttk.Label(top, text="F1UBL - Stéphan Robert\nClaude AI\n2026", font=("Helvetica", 13)).pack(
            anchor="w", pady=(6, 0))
        ttk.Separator(tab).pack(fill="x", padx=10)
        box = ttk.Frame(tab, padding=(10, 8, 10, 10))
        box.pack(fill="both", expand=True)
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        text = tk.Text(box, wrap="none", font="TkFixedFont", width=80, height=20)
        vsb = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        hsb = ttk.Scrollbar(box, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        text.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        content = None
        for folder in (BASE_DIR, DATA_DIR, os.path.join(BASE_DIR, "..", "..", "..", "..")):
            try:
                with open(os.path.join(folder, "DOCUMENTATION.txt"), encoding="utf-8-sig") as f:
                    content = f.read()
                break
            except OSError:
                continue
        text.insert("1.0", content if content is not None else
                    "Documentation introuvable : placez le fichier DOCUMENTATION.txt dans le "
                    "dossier de l'application :\n%s" % BASE_DIR)
        text.configure(state="disabled")

    def build_params(self, main):
        pf = ttk.LabelFrame(main, text="Paramètres", padding=8)
        pf.pack(fill="x", pady=(6, 6))
        pf.columnconfigure(1, weight=1)
        s = self.s
        self.v_speed = tk.IntVar(value=s["speed"])
        self.v_farns = tk.BooleanVar(value=s["farnsworth"])
        self.v_eff = tk.IntVar(value=s["effective"])
        self.v_freq = tk.IntVar(value=s["freq"])
        self.v_vol = tk.IntVar(value=s["volume"])
        self.v_vvol = tk.IntVar(value=s["voice_volume"])
        self.v_rate = tk.IntVar(value=s["voice_rate"])
        self.v_voice_on = tk.BooleanVar(value=s["voice_on"])
        self.v_readexpl = tk.BooleanVar(value=s["read_explanation"])
        self.v_auto = tk.BooleanVar(value=s["auto_next"])
        self.v_delay = tk.DoubleVar(value=s["auto_delay"])

        def scale(r, var, lo, hi, resolution=1):
            sc = tk.Scale(pf, from_=lo, to=hi, orient="horizontal", variable=var,
                          command=self.on_change, width=12, length=280,
                          resolution=resolution)
            sc.grid(row=r, column=1, sticky="ew", padx=8)
            return sc

        ttk.Label(pf, text="Vitesse des caractères (mots/min)").grid(row=0, column=0, sticky="w")
        scale(0, self.v_speed, 5, 40)

        ttk.Checkbutton(pf, text="Farnsworth (mots/min)",
                        variable=self.v_farns, command=self.on_change
                        ).grid(row=1, column=0, sticky="w")
        self.sc_eff = scale(1, self.v_eff, 5, 40)

        ttk.Label(pf, text="Tonalité (Hz)").grid(row=2, column=0, sticky="w")
        scale(2, self.v_freq, 450, 1000)
        ttk.Label(pf, text="Volume CW (%)").grid(row=3, column=0, sticky="w")
        scale(3, self.v_vol, 0, 100)
        ttk.Label(pf, text="Volume voix (%)").grid(row=4, column=0, sticky="w")
        scale(4, self.v_vvol, 0, 100)

        ttk.Label(pf, text="Voix").grid(row=5, column=0, sticky="w", pady=2)
        self.voice_map = {"(voix par défaut du système)": ""}
        for label, value, _lang in self.speech.voices:
            self.voice_map[label] = value
        self.cb_voice = ttk.Combobox(pf, state="readonly", values=list(self.voice_map))
        inv = {v: k for k, v in self.voice_map.items()}
        self.cb_voice.set(inv.get(s["voice"], "(voix par défaut du système)"))
        self.cb_voice.grid(row=5, column=1, sticky="ew", padx=8)
        self.cb_voice.bind("<<ComboboxSelected>>", self.on_change)

        ttk.Checkbutton(pf, text="Voix active", variable=self.v_voice_on,
                        command=self.on_change).grid(row=6, column=0, sticky="w", pady=2)

        ttk.Label(pf, text="Vitesse de la voix").grid(row=7, column=0, sticky="w")
        scale(7, self.v_rate, -10, 10)

        ttk.Checkbutton(pf, text="Lire l'explication de l'abreviation",
                        variable=self.v_readexpl, command=self.on_change
                        ).grid(row=8, column=0, columnspan=3, sticky="w", pady=2)

        ttk.Checkbutton(pf, text="Mot suivant automatique",
                        variable=self.v_auto, command=self.on_change
                        ).grid(row=9, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Label(pf, text="Temporisation (secondes)").grid(
            row=10, column=0, sticky="w")
        self.sc_delay = scale(10, self.v_delay, 0, 5, resolution=0.1)

        ttk.Label(pf, text="Exercice").grid(row=11, column=0, sticky="w", pady=2)
        self.list_map = {label: key for key, label, _, _ in LISTS}
        self.cb_list = ttk.Combobox(pf, state="readonly", values=[l[1] for l in LISTS])
        self.cb_list.set(LIST_BY_KEY[s["list"]][0])
        self.cb_list.grid(row=11, column=1, sticky="ew", padx=8)
        self.cb_list.bind("<<ComboboxSelected>>", self.on_list_param)
        btns = ttk.Frame(pf)
        btns.grid(row=11, column=2, sticky="e")
        ttk.Button(btns, text="Éditer ma liste…", command=self.edit_custom_list).pack(side="left", padx=2)
        ttk.Button(btns, text="Dossier des listes", command=self.open_lists_dir).pack(side="left", padx=2)
        self.build_keying(pf)
        self.build_variation(pf)
        self.refresh_param_states()

    def build_variation(self, pf):
        s = self.s
        self.v_vtone = tk.BooleanVar(value=s["var_tone"])
        self.v_vtone_hz = tk.IntVar(value=s["var_tone_hz"])
        self.v_vspeed = tk.BooleanVar(value=s["var_speed"])
        self.v_vspeed_pct = tk.IntVar(value=s["var_speed_pct"])
        vf = ttk.LabelFrame(pf, text="Variations aléatoires entre les mots", padding=6)
        vf.grid(row=13, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        vf.columnconfigure(1, weight=1)
        ttk.Checkbutton(vf, text="Variations de tonalité", variable=self.v_vtone,
                        command=self.on_change).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(vf, text="Variation de tonalité : ± (Hz)").grid(row=1, column=0, sticky="w")
        self.sc_vtone = tk.Scale(vf, from_=0, to=300, orient="horizontal", variable=self.v_vtone_hz,
                                 command=self.on_change, width=12, length=280)
        self.sc_vtone.grid(row=1, column=1, sticky="ew", padx=8)
        ttk.Checkbutton(vf, text="Variations de la vitesse", variable=self.v_vspeed,
                        command=self.on_change).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Label(vf, text="Variation de vitesse : ± (%)").grid(row=3, column=0, sticky="w")
        self.sc_vspeed = tk.Scale(vf, from_=0, to=50, orient="horizontal", variable=self.v_vspeed_pct,
                                  command=self.on_change, width=12, length=280)
        self.sc_vspeed.grid(row=3, column=1, sticky="ew", padx=8)

    def build_keying(self, pf):
        s = self.s
        self.v_morse_in = tk.BooleanVar(value=s["morse_in"])
        self.v_key_mode = tk.StringVar(value=s["key_mode"])
        self.v_iambic = tk.StringVar(value=s["iambic"])
        self.v_key_speed = tk.IntVar(value=s["key_speed"])
        self.v_sidetone = tk.BooleanVar(value=s["sidetone"])
        self.v_autoval = tk.BooleanVar(value=s["morse_autovalidate"])
        kf = ttk.LabelFrame(pf, text="Manipulation", padding=6)
        kf.grid(row=12, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        kf.columnconfigure(1, weight=1)
        ttk.Checkbutton(kf, text="Répondre en CW",
                        variable=self.v_morse_in, command=self.on_change
                        ).grid(row=0, column=0, columnspan=3, sticky="w")
        modes = ttk.Frame(kf)
        modes.grid(row=1, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Radiobutton(modes, text="Pioche", value="straight", variable=self.v_key_mode,
                        command=self.on_change).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(modes, text="Clé double contact", value="paddle", variable=self.v_key_mode,
                        command=self.on_change).pack(side="left", padx=(0, 14))
        self.rb_iambic = [
            ttk.Radiobutton(modes, text="Iambic A", value="A", variable=self.v_iambic, command=self.on_change),
            ttk.Radiobutton(modes, text="Iambic B", value="B", variable=self.v_iambic, command=self.on_change)]
        for rb in self.rb_iambic:
            rb.pack(side="left", padx=(0, 10))
        ttk.Label(kf, text="Vitesse (mots/min)").grid(row=2, column=0, sticky="w")
        tk.Scale(kf, from_=5, to=40, orient="horizontal", variable=self.v_key_speed,
                 command=self.on_change, width=12, length=280).grid(row=2, column=1, sticky="ew", padx=8)
        self.lbl_key, self.btn_key = {}, {}
        for i, (role, label) in enumerate((("straight", "Pioche"), ("dit", "Contact point"),
                                           ("dah", "Contact trait"))):
            ttk.Label(kf, text=label + " :").grid(row=3 + i, column=0, sticky="w", pady=1)
            self.lbl_key[role] = ttk.Label(kf, text="")
            self.lbl_key[role].grid(row=3 + i, column=1, sticky="w", padx=8)
            self.btn_key[role] = ttk.Button(kf, text="Choisir la touche ou le bouton…",
                                            command=lambda r=role: self.start_capture(r))
            self.btn_key[role].grid(row=3 + i, column=2, sticky="e")
        ttk.Checkbutton(kf, text="Tonalité CW ?",
                        variable=self.v_sidetone, command=self.on_change
                        ).grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Checkbutton(kf, text="Valider la réponse après un silence",
                        variable=self.v_autoval, command=self.on_change
                        ).grid(row=7, column=0, columnspan=3, sticky="w")
        self.modes = [("simple", "Simple (compatible ; léger claquement possible)"),
                      ("cont_fast", "Continue, faible latence (environ 20 ms)"),
                      ("cont_mid", "Continue, équilibrée (environ 40 ms)"),
                      ("cont_safe", "Continue, robuste (environ 80 ms)")]
        row = 8
        if SYSTEM == "Windows":
            ttk.Label(kf, text="Type tonalité").grid(row=row, column=0, sticky="w", pady=(4, 0))
            self.cb_mode = ttk.Combobox(kf, state="readonly", values=[l for _k, l in self.modes])
            self.cb_mode.set(dict(self.modes)[s["sidetone_mode"]])
            self.cb_mode.grid(row=row, column=1, columnspan=2, sticky="ew", padx=8, pady=(4, 0))
            self.cb_mode.bind("<<ComboboxSelected>>", self.on_change)
            row += 1
        ttk.Button(kf, text="Test tonalité", command=self.test_sidetone).grid(
            row=row, column=0, sticky="w", pady=(6, 0))
        self.lbl_test = ttk.Label(kf, text="", foreground="#666666")
        self.lbl_test.grid(row=row, column=1, columnspan=2, sticky="w", padx=8, pady=(6, 0))
        self.refresh_key_labels()
        self.refresh_key_states()

    def build_learning(self, main):
        lf = ttk.LabelFrame(main, text="Apprentissage (caractères travaillés avec le type d'exercice « Apprentissage »)", padding=8)
        lf.pack(fill="x", pady=(0, 6))
        self.learn_vars = {}
        self.learn_checks = {}
        self.learn_groups = []
        self.learn_sig = None
        self.learn_cell = 48
        area = ttk.Frame(lf)
        area.pack(fill="x")
        selected = self.s["learn_chars"]
        for chars in (string.ascii_uppercase, string.digits, "/.,?="):
            self.learn_groups.append(chars)
            for c in chars:
                v = tk.BooleanVar(value=c in selected)
                self.learn_vars[c] = v
                self.learn_checks[c] = ttk.Checkbutton(area, text=c, variable=v, width=3, command=self.on_learn_change)
        self.v_learn_enter = tk.BooleanVar(value=self.s["learn_enter"])
        ttk.Checkbutton(lf, text="Valider avec Entrée ?", variable=self.v_learn_enter, command=self.on_change).pack(anchor="w", pady=(6, 0))
        bar = ttk.Frame(lf)
        bar.pack(anchor="w", pady=(6, 0))
        ttk.Button(bar, text="Tout cocher", command=lambda: self.set_learn(LEARN_CHARS, True)).pack(side="left", padx=2)
        ttk.Button(bar, text="Tout décocher", command=lambda: self.set_learn(LEARN_CHARS, False)).pack(side="left", padx=2)
        ttk.Button(bar, text="Lettres", command=lambda: self.toggle_learn(string.ascii_uppercase)).pack(side="left", padx=2)
        ttk.Button(bar, text="Chiffres", command=lambda: self.toggle_learn(string.digits)).pack(side="left", padx=2)
        ttk.Button(bar, text="Ponctuation", command=lambda: self.toggle_learn("/.,?=")).pack(side="left", padx=2)

    def reflow_learning(self, width):
        """Répartit les cases des caractères selon la largeur disponible.

        Toutes les cases sont dans une seule grille : les colonnes restent
        alignées d'une ligne à l'autre et il n'y a pas d'écart anormal.
        """
        avail = max(6, int(width // self.learn_cell))
        blocks = []
        for chars in self.learn_groups:
            n = len(chars)
            rows = -(-n // avail)
            cols = -(-n // rows)
            blocks.append((chars, rows, cols))
        lines, cur, used = [], [], 0
        for blk in blocks:                  # groupes côte à côte tant que ça tient
            need = blk[2] + (1 if cur else 0)
            if cur and used + need > avail:
                lines.append(cur)
                cur, used = [blk], blk[2]
            else:
                cur.append(blk)
                used += need
        if cur:
            lines.append(cur)
        sig = tuple(tuple(blk for blk in line) for line in lines)
        if sig == self.learn_sig:
            return
        self.learn_sig = sig
        for chk in self.learn_checks.values():
            chk.grid_forget()
        row0 = 0
        for line in lines:
            col0 = 0
            for bi, (chars, rows, cols) in enumerate(line):
                for i, c in enumerate(chars):
                    left = 18 if (bi > 0 and i % cols == 0) else 0
                    self.learn_checks[c].grid(row=row0 + i // cols, column=col0 + i % cols, sticky="w", padx=(left, 0))
                col0 += cols
            row0 += max(blk[1] for blk in line)

    def on_resize_learn(self, width):
        """Répartit les cases des caractères selon la largeur de l'onglet."""
        self.reflow_learning(width - 60)

    def on_resize_ex(self, width):
        """Adapte les textes de l'onglet Exercice à sa largeur."""
        wrap = max(300, width - 80)
        self.lbl_msg.config(wraplength=wrap)
        self.lbl_expl.config(wraplength=wrap)
        self.lbl_train.config(wraplength=wrap)
        self.lbl_diag.config(wraplength=wrap)

    def build_exercise(self, main):
        ex = ttk.LabelFrame(main, text="Exercice", padding=10)
        ex.pack(fill="x", pady=(0, 6))
        self.ex_frame = ex

        trow = ttk.Frame(ex)
        trow.pack(fill="x", pady=(0, 8))
        ttk.Label(trow, text="Type d'exercice :").pack(side="left")
        self.cb_list2 = ttk.Combobox(trow, state="readonly", values=[l[1] for l in LISTS])
        self.cb_list2.set(LIST_BY_KEY[self.s["list"]][0])
        self.cb_list2.pack(side="left", fill="x", expand=True, padx=8)
        self.cb_list2.bind("<<ComboboxSelected>>", self.on_list_exercise)

        row = ttk.Frame(ex)
        row.pack(fill="x")
        self.btn_start = ttk.Button(row, text="Démarrer", command=self.toggle)
        self.btn_start.pack(side="left", padx=2)
        ttk.Button(row, text="Répéter (Ctrl+R)", command=self.repeat).pack(side="left", padx=2)
        ttk.Button(row, text="Solution (Ctrl+S)", command=self.solution).pack(side="left", padx=2)
        ttk.Button(row, text="Quitter", command=self.on_close).pack(side="right", padx=2)

        wordrow = ttk.Frame(ex)
        wordrow.pack(pady=(12, 0))
        self.lbl_word = ttk.Label(wordrow, text="—", font=("Helvetica", 34, "bold"), anchor="center")
        self.lbl_word.pack(side="left")
        self.lbl_country = ttk.Label(wordrow, text="", font=("Helvetica", 18))
        self.lbl_country.pack(side="left", padx=(18, 0))
        self.lbl_expl = ttk.Label(ex, text="", font=("Helvetica", 15, "italic"),
                                  anchor="center", wraplength=680)
        self.lbl_expl.pack(fill="x", pady=(0, 4))
        self.lbl_msg = ttk.Label(ex, text="Choisissez un type d'exercice puis cliquez sur Démarrer.",
                                 anchor="center", wraplength=680)
        self.lbl_msg.pack(fill="x", pady=(0, 8))

        self.train_frame = ttk.LabelFrame(ex, text="Ce que vous manipulez", padding=6)
        self.lbl_train = ttk.Label(self.train_frame, text="…", font=("Helvetica", 24),
                                   wraplength=680, anchor="w", justify="left")
        self.lbl_train.pack(fill="x")
        self.lbl_diag = ttk.Label(self.train_frame, text="", foreground="#666666", wraplength=680)
        self.lbl_diag.pack(fill="x", pady=(4, 0))
        ttk.Button(self.train_frame, text="Effacer", command=self.clear_train).pack(anchor="e")

        erow = ttk.Frame(ex)
        self.erow = erow
        erow.pack(fill="x")
        ttk.Label(erow, text="Réponse :").pack(side="left")
        self.v_entry = tk.StringVar()
        self.entry = ttk.Entry(erow, textvariable=self.v_entry, font=("Helvetica", 18))
        self.entry.pack(side="left", fill="x", expand=True, padx=8)
        self.entry.bind("<Return>", self.on_enter)
        self.v_entry.trace_add("write", self._entry_changed)
        self.entry.bind("<KeyPress>", self.on_kd)       # empêche la saisie des touches de la clé
        self.entry.bind("<KeyRelease>", self.on_ku)
        self.entry.state(["disabled"])
        self.lbl_pattern = ttk.Label(ex, text="", font=("Helvetica", 22), anchor="center")
        self.lbl_pattern.pack(fill="x", pady=(6, 0))

        srow = ttk.Frame(ex)
        srow.pack(fill="x", pady=(12, 0))
        self.lbl_found = ttk.Label(srow, text="", foreground="#1a9a1a",
                                   font=("Helvetica", 14, "bold"))
        self.lbl_found.pack(side="left", padx=(0, 18))
        self.lbl_failed = ttk.Label(srow, text="", foreground="#d11a1a",
                                    font=("Helvetica", 14, "bold"))
        self.lbl_failed.pack(side="left", padx=(0, 18))
        self.lbl_pct = ttk.Label(srow, text="", font=("Helvetica", 14, "bold"))
        self.lbl_pct.pack(side="left")
        ttk.Button(srow, text="Historique des scores…", command=self.show_history).pack(side="right", padx=2)
        ttk.Button(srow, text="Remise à zéro", command=self.reset_scores).pack(side="right", padx=2)
        ttk.Button(ex, text="Ouvrir le dossier des scores (scores.csv)",
                   command=self.open_scores_dir).pack(anchor="e", pady=(6, 0))

        self.lbl_info = ttk.Label(ex, text="", foreground="#555555")
        self.lbl_info.pack(anchor="w", pady=(8, 0))

    def build_results(self, main):
        self.res_frame = ttk.LabelFrame(main, text="Résultats de l'apprentissage", padding=8)
        # affiché seulement à la fin d'un exercice d'apprentissage
        cols = ("car", "err", "ok", "perr", "pok")
        self.tree = ttk.Treeview(self.res_frame, columns=cols, show="headings", height=8)
        for col, title, width in (("car", "Caractère", 90), ("err", "Erreurs", 80),
                                  ("ok", "Bonnes réponses", 120), ("perr", "% d'erreurs", 100),
                                  ("pok", "% de bonnes réponses", 150)):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="center")
        self.tree.pack(fill="x")
        self.lbl_res = ttk.Label(self.res_frame, text="", foreground="#555555")
        self.lbl_res.pack(anchor="w", pady=(6, 0))

    def set_window_icon(self):
        icon_dir = os.path.join(BASE_DIR, "icone")
        try:
            if SYSTEM == "Windows":
                self.root.iconbitmap(os.path.join(icon_dir, "icone.ico"))
            else:
                self._icon = tk.PhotoImage(file=os.path.join(icon_dir, "icone.png"))
                self.root.iconphoto(True, self._icon)
        except Exception:
            pass

    # ----- paramètres -----
    def eff_now(self):
        s = self.s
        return min(s["effective"], s["speed"]) if s["farnsworth"] else s["speed"]

    def timing(self):
        s = self.s
        return (s["speed"], s["farnsworth"], s["effective"])

    def refresh_param_states(self):
        self.sc_eff.config(state="normal" if self.s["farnsworth"] else "disabled")
        self.sc_delay.config(state="normal" if self.s["auto_next"] else "disabled")
        self.sc_vtone.config(state="normal" if self.s["var_tone"] else "disabled")
        self.sc_vspeed.config(state="normal" if self.s["var_speed"] else "disabled")

    def on_list_param(self, *_):
        if hasattr(self, "cb_list2"):
            self.cb_list2.set(self.cb_list.get())
        self.on_change()

    def on_list_exercise(self, *_):
        self.cb_list.set(self.cb_list2.get())
        self.on_change()

    def on_change(self, *_):
        s = self.s
        try:
            s["speed"] = clamp(int(self.v_speed.get()), 5, 40)
            s["effective"] = clamp(int(self.v_eff.get()), 5, 40)
            s["freq"] = clamp(int(self.v_freq.get()), 450, 1000)
            s["volume"] = clamp(int(self.v_vol.get()), 0, 100)
            s["voice_volume"] = clamp(int(self.v_vvol.get()), 0, 100)
            s["voice_rate"] = clamp(int(self.v_rate.get()), -10, 10)
            s["auto_delay"] = round(clamp(float(self.v_delay.get()), 0.0, 5.0), 1)
            s["key_speed"] = clamp(int(self.v_key_speed.get()), 5, 40)
            s["var_tone_hz"] = clamp(int(self.v_vtone_hz.get()), 0, 300)
            s["var_speed_pct"] = clamp(int(self.v_vspeed_pct.get()), 0, 50)
        except (tk.TclError, ValueError):
            return
        s["morse_in"] = bool(self.v_morse_in.get())
        s["var_tone"] = bool(self.v_vtone.get())
        s["var_speed"] = bool(self.v_vspeed.get())
        s["key_mode"] = self.v_key_mode.get()
        s["iambic"] = self.v_iambic.get()
        s["sidetone"] = bool(self.v_sidetone.get())
        if hasattr(self, "cb_mode"):
            keys = {label: key for key, label in self.modes}
            s["sidetone_mode"] = keys.get(self.cb_mode.get(), s["sidetone_mode"])
        s["morse_autovalidate"] = bool(self.v_autoval.get())
        s["farnsworth"] = bool(self.v_farns.get())
        s["voice_on"] = bool(self.v_voice_on.get())
        s["read_explanation"] = bool(self.v_readexpl.get())
        s["auto_next"] = bool(self.v_auto.get())
        s["learn_enter"] = bool(self.v_learn_enter.get())
        s["voice"] = self.voice_map.get(self.cb_voice.get(), "")
        new_list = self.list_map.get(self.cb_list.get(), s["list"])
        list_changed = new_list != s["list"]
        if list_changed and self.running:
            self.stop()                    # l'exercice précédent est arrêté (et son score enregistré)
        s["list"] = new_list
        label = LIST_BY_KEY[new_list][0]
        self.cb_list.set(label)
        if hasattr(self, "cb_list2"):
            self.cb_list2.set(label)
        save_settings(s)
        self.refresh_param_states()
        self.refresh_key_states()
        self.apply_keyer_settings()
        try:
            self.sidetone.set_mode(s["sidetone_mode"])
        except Exception:
            pass
        if not s["auto_next"]:
            self.cancel_auto()
        elif self.running and self.state == "revealed" and self.auto_id is None:
            self.schedule_auto()
        if self.timing() != self.last_timing:
            self.last_timing = self.timing()
            self.cur_wpm = float(s["speed"])
            self.cur_eff = float(self.eff_now())
        self.update_info()
        if list_changed:
            self.words = None
            self.last_word = None
            self.update_training_view()
            self.lbl_word.config(text="—", foreground="")
            self.lbl_country.config(text="")
            self.lbl_expl.config(text="")
            self.lbl_msg.config(
                text="Type d'exercice modifié : cliquez sur Démarrer pour lancer le nouvel exercice.")

    def cur_tone(self):
        if self.s["var_tone"]:
            return getattr(self, "cur_freq", self.s["freq"])
        return self.s["freq"]

    def vary_word(self):
        """Variations aléatoires de tonalité et de vitesse, pour le mot qui commence."""
        s = self.s
        self.cur_freq = s["freq"]
        if s["var_tone"] and s["var_tone_hz"]:
            delta = random.uniform(-s["var_tone_hz"], s["var_tone_hz"])
            self.cur_freq = int(clamp(s["freq"] + delta, 200, 2000))
        if s["var_speed"] and s["var_speed_pct"]:
            base = float(s["speed"])
            factor = 1 + random.uniform(-s["var_speed_pct"], s["var_speed_pct"]) / 100.0
            self.cur_wpm = round(clamp(base * factor, 5, 60), 1)
            self.cur_eff = round(max(5.0, min(self.cur_wpm, self.cur_eff * self.cur_wpm / base)), 1)

    def update_info(self):
        s = self.s
        text = "Vitesse actuelle : %g mots/min" % self.cur_wpm
        if self.cur_eff < self.cur_wpm:
            text += " (Farnsworth, effective %g mots/min)" % self.cur_eff
        text += " · Ton : %d Hz · Volume : %d %%" % (self.cur_tone(), s["volume"])
        self.lbl_info.config(text=text)

    # ----- apprentissage : choix des caractères -----
    def on_learn_change(self):
        self.s["learn_chars"] = "".join(c for c in LEARN_CHARS if self.learn_vars[c].get())
        save_settings(self.s)

    def set_learn(self, chars, value):
        for c in chars:
            self.learn_vars[c].set(value)
        self.on_learn_change()

    def toggle_learn(self, chars):
        all_on = all(self.learn_vars[c].get() for c in chars)
        self.set_learn(chars, not all_on)

    def new_learn_stats(self):
        return {c: {"ok": 0, "err": 0, "miss": 0, "boost": False, "streak": 0}
                for c in LEARN_CHARS}

    def pick_learn_char(self):
        chars = [c for c in LEARN_CHARS if self.learn_vars[c].get()]
        if not chars:
            return None
        weights = [2 if self.learn[c]["boost"] else 1 for c in chars]
        c = random.choices(chars, weights=weights)[0]
        for _ in range(4):
            if c != self.last_word or len(chars) < 2:
                break
            c = random.choices(chars, weights=weights)[0]
        return c

    def record_learn(self, ok):
        """Mise à jour des statistiques et des probabilités du caractère courant."""
        st = self.learn.get(self.word)
        if st is None:
            return
        if ok:
            st["ok"] += 1
            if st["boost"]:
                st["streak"] += 1
                if st["streak"] >= 2:        # deux bonnes réponses : retour à la normale
                    st["boost"] = False
                    st["miss"] = 0
                    st["streak"] = 0
        else:
            st["err"] += 1
            st["miss"] += 1
            st["streak"] = 0
            if st["miss"] > 2:               # plus de deux erreurs : deux fois plus de chances
                st["boost"] = True

    def show_learn_results(self):
        rows = []
        for c, st in self.learn.items():
            total = st["ok"] + st["err"]
            if total:
                rows.append((c, st["err"], st["ok"],
                             100.0 * st["err"] / total, 100.0 * st["ok"] / total))
        rows.sort(key=lambda r: (-r[1], -r[3], r[0]))
        self.tree.delete(*self.tree.get_children())
        for c, err, ok, perr, pok in rows:
            self.tree.insert("", "end", values=(c, err, ok, "%.0f %%" % perr, "%.0f %%" % pok))
        self.tree.config(height=max(1, min(len(rows), 41)))
        self.lbl_res.config(
            text=("Triés du caractère le plus raté au moins raté."
                  if rows else "Aucun caractère n'a été travaillé."))
        self.res_frame.pack(fill="x", pady=(0, 6))
        self.scroll.scroll_to(self.res_frame)

    def begin_session(self):
        """Nouvelle série d'apprentissage : statistiques remises à zéro."""
        self.learn = self.new_learn_stats()
        self.res_frame.pack_forget()

    # ----- manipulation en morse -----
    def apply_keyer_settings(self):
        s = self.s
        self.keyer.configure(s["key_mode"], s["iambic"], s["key_speed"])

    def refresh_key_labels(self):
        for role in ("straight", "dit", "dah"):
            self.lbl_key[role].config(text=describe_key(self.s["key_" + role]))

    def refresh_key_states(self):
        paddle = self.s["key_mode"] == "paddle"
        for rb in self.rb_iambic:
            rb.config(state="normal" if paddle else "disabled")
        self.btn_key["straight"].config(state="disabled" if paddle else "normal")
        for role in ("dit", "dah"):
            self.btn_key[role].config(state="normal" if paddle else "disabled")

    def start_capture(self, role):
        self.capture = role
        self._snap = None
        self._fn_wait = 0
        self._last_keysym = None
        self.root.focus_set()
        self.lbl_key[role].config(
            text="Appuyez sur la touche ou le bouton de la souris à utiliser (Échap : annuler)…")

    def _kc_kid(self, code):
        return "kc:%d:%s" % (code, KEYCODE_NAMES.get(code, "touche n° %d" % code))

    def _assign(self, kid):
        if not self.capture:
            return
        role, self.capture = self.capture, None
        code = kid.split(":")[1] if kid.startswith("kc:") else ""
        if kid == "key:Escape" or code == "53":
            pass
        elif kid == "key:Return" or code in ("36", "76"):
            messagebox.showinfo(APP_NAME, "La touche Entrée sert à valider : choisissez-en une autre.")
        else:
            other = {"dit": "dah", "dah": "dit"}.get(role)
            if other and same_key(self.s["key_" + other], kid):
                self.s["key_" + other] = ""
            if code and ":touche n° " in kid:
                last = getattr(self, "_last_keysym", None)
                if last and time.time() - last[1] < 0.5:
                    kid = "kc:%s:touche « %s »" % (code, last[0])
                else:
                    self.label_wait = (role, int(code), time.time())
            self.s["key_" + role] = kid
            save_settings(self.s)
        self.refresh_key_labels()

    def _relabel(self, keysym):
        """Complète le nom d'une touche choisie par son code (nom donné par Tk)."""
        lw = self.label_wait
        if not lw or time.time() - lw[2] > 1.0:
            return
        self.label_wait = None
        role, code, _ = lw
        if self.s["key_" + role].startswith("kc:%d:touche n° " % code):
            self.s["key_" + role] = "kc:%d:touche « %s »" % (code, keysym)
            save_settings(self.s)
            self.refresh_key_labels()

    def _mode_kids(self):
        s = self.s
        kids = [s["key_straight"]] if s["key_mode"] == "straight" else [s["key_dit"], s["key_dah"]]
        return [k for k in kids if k]

    def _swallow(self):
        """Une touche de la clé est-elle enfoncée ? Alors la frappe ne doit pas saisir de texte."""
        m = self.mouse
        if not (m and m.ok and m.keys_ok and self.keying_enabled()):
            return False
        for kid in self._mode_kids():
            if kid.startswith("kc:") and m.key_state(int(kid.split(":")[1])):
                return True
        return False

    def keying_enabled(self):
        if not self.running:
            return False
        if self.s["list"] == "training":
            return self.state == "training"
        return bool(self.s["morse_in"]) and self.state == "asking"

    def _role_of(self, kid):
        s = self.s
        if s["key_mode"] == "straight":
            return "straight" if kid == s["key_straight"] else None
        if kid == s["key_dit"]:
            return "dit"
        if kid == s["key_dah"]:
            return "dah"
        return None

    def on_kd(self, e):
        self._raw("touche « %s » enfoncée" % e.keysym)
        self._last_keysym = (e.keysym, time.time())
        self._relabel(e.keysym)
        if self._swallow():
            return "break"
        return self._down("key:" + e.keysym)

    def on_ku(self, e):
        self._raw("touche « %s » relâchée" % e.keysym)
        return self._up("key:" + e.keysym)

    def on_md(self, e):
        if e.num in WHEEL_BUTTONS:
            return None
        self._raw("bouton %d de la souris enfoncé" % e.num)
        return self._down("mouse:%d" % e.num)

    def on_mu(self, e):
        if e.num in WHEEL_BUTTONS:
            return None
        self._raw("bouton %d de la souris relâché" % e.num)
        return self._up("mouse:%d" % e.num)

    def _raw(self, text):
        """Mémorise le dernier événement reçu (affiché pendant l'entraînement)."""
        self.last_raw = text
        if self.running and self.s["list"] == "training":
            self.update_diag()

    def update_diag(self):
        if not hasattr(self, "lbl_diag"):
            return

        def state(on):
            return "ENFONCÉ" if on else "relâché"
        if self.s["key_mode"] == "straight":
            st = "pioche : %s" % state(self.keyer.down)
        else:
            st = "point : %s · trait : %s" % (state(self.keyer.pad["dit"]),
                                              state(self.keyer.pad["dah"]))
        text = "Contacts — %s   (dernier événement : %s) · tonalité : %s" % (
            st, getattr(self, "last_raw", "aucun"), self.sidetone.describe())
        m = getattr(self, "mouse", None)
        if m and m.ok:
            try:
                text += "\nRelevé système : " + m.debug()
            except Exception:
                pass
        self.lbl_diag.config(text=text)

    def _polled(self, kid):
        """Entrée relevée directement auprès du système (macOS), plutôt que par Tk."""
        m = self.mouse
        if not (m and m.ok and kid):
            return False
        if kid.startswith("kc:"):
            return m.keys_ok
        return kid.startswith("mouse:") or kid[4:] in MOD_BITS

    def _poll_capture(self):
        """Affectation d'une touche / d'un bouton : repère le premier nouvel appui."""
        m = self.mouse
        buttons = m.pressed()
        keys = m.keys_down() if m.keys_ok else set()
        snap, self._snap = self._snap, (buttons, keys)
        if snap is None:
            return
        new_keys, new_buttons = keys - snap[1], buttons - snap[0]
        if new_keys:
            real = new_keys - {63}              # « fn » accompagne les flèches : la vraie touche prime
            if not real and self._fn_wait < 25:
                self._fn_wait += 1              # « fn » seul : attendre un peu la vraie touche
                self._snap = snap
                return
            self._assign(self._kc_kid(min(real or new_keys)))
        elif new_buttons:
            self._assign("mouse:%d" % min(new_buttons))

    def _poll_inputs(self):
        """Relevé direct des boutons de souris et des touches attribués (macOS).

        Tk ne signale pas un second bouton / une seconde touche Ctrl, Maj, Alt,
        Command pressés pendant que le premier est maintenu, ni les touches mortes
        (^, `) correctement. Les codes matériels des touches n'ont pas ces défauts.
        """
        self.poll_id = self.root.after(2, self._poll_inputs)
        m = self.mouse
        if not (m and m.ok):
            return
        self._tick = getattr(self, "_tick", 0) + 1
        if self._tick % 40 == 0 and self.running and self.s["list"] == "training":
            self.update_diag()
        try:
            if self.root.focus_displayof() is None:      # fenêtre inactive : on ignore
                self._snap = None
                return
            if self.capture:
                self._poll_capture()
                return
        except Exception:
            return
        if not self.running:
            return
        kids = [k for k in self._mode_kids() if self._polled(k)]
        if not kids:
            return
        try:
            buttons, mods = m.pressed(), m.flags()
        except Exception:
            return
        for kid in kids:
            if kid.startswith("mouse:"):
                on = int(kid[6:]) in buttons
            elif kid.startswith("kc:"):
                on = m.key_state(int(kid.split(":")[1]))
            else:
                on = bool(mods & MOD_BITS[kid[4:]])
            if on:
                if kid not in self.down_ids and self.keying_enabled():
                    self._press(kid)
            elif kid in self.down_ids:
                self._finish_up(kid)

    def _press(self, kid):
        role = self._role_of(kid)
        if role and kid not in self.down_ids:
            self.down_ids[kid] = role
            self.key_event(role, True, time.perf_counter())

    def _down(self, kid):
        if self.capture:
            m = self.mouse
            code = KEYSYM_CODES.get(kid[4:]) if kid.startswith("key:") else None
            if code is not None and m and m.ok and m.keys_ok:
                self._assign(self._kc_kid(code))      # Ctrl, Maj, Option, Command : gauche / droite
            elif not (m and m.ok and m.keys_ok):      # sinon : affectation par relevé direct
                self._assign(kid)
            return "break"
        role = self._role_of(kid)
        if not role or not self.keying_enabled():
            return None
        if self._polled(kid):                 # géré par le relevé direct (macOS)
            return "break"
        if kid in self.pending_up:            # fausse libération : répétition automatique
            self.root.after_cancel(self.pending_up.pop(kid)[0])
            return "break"
        if kid in self.down_ids:
            return "break"
        self.down_ids[kid] = role
        self.key_event(role, True, time.perf_counter())
        return "break"

    def _up(self, kid):
        if self._polled(kid):
            return "break" if kid in self.down_ids else None
        if kid not in self.down_ids:
            return None
        if kid in self.pending_up:
            return "break"
        if kid.startswith("key:") and DEFER_MS:
            aid = self.root.after(DEFER_MS, lambda: self._finish_up(kid))
            self.pending_up[kid] = (aid, time.perf_counter())
        else:
            self._finish_up(kid)
        return "break"

    def _finish_up(self, kid):
        pending = self.pending_up.pop(kid, None)
        t = pending[1] if pending else time.perf_counter()
        role = self.down_ids.pop(kid, None)
        if role:
            self.key_event(role, False, t)

    def key_event(self, role, down, t):
        self.update_diag()
        if role == "straight":
            if down:
                self.keyer.straight_down(t)
            else:
                self.keyer.straight_up(t)
        else:
            self.keyer.paddle(role, down)
        self.update_diag()

    # --- retours du décodeur ---
    def cb_sidetone(self, action, kind=None, duration=None):
        s = self.s
        if not s["sidetone"]:
            return
        if action == "on":
            self.sidetone.start(s["freq"], s["volume"])
        elif action == "off":
            self.sidetone.stop()
        else:
            self.sidetone.element(duration, s["freq"], s["volume"])

    def cb_symbol(self, pattern):
        if hasattr(self, "lbl_pattern"):
            self.lbl_pattern.config(text="  ".join("·" if c == "." else "—" for c in pattern))

    def cb_active(self):
        if self.validate_id is not None:
            try:
                self.root.after_cancel(self.validate_id)
            except Exception:
                pass
            self.validate_id = None

    def cb_char(self, ch):
        if self.s["list"] == "training":
            self.train_text += ch
            self.update_train()
            return
        if self.state != "asking":
            return
        if ch == "*":
            self.lbl_msg.config(text="Caractère non reconnu, recommencez.")
            return
        self.v_entry.set(self.v_entry.get() + ch)
        if self.s["morse_autovalidate"] and self.s["list"] != "learn":
            delay = max(1.5, 12 * 1.2 / self.s["key_speed"])
            self.cb_active()
            self.validate_id = self.root.after(int(delay * 1000), self._morse_validate)

    def cb_word(self):
        if self.s["list"] == "training":
            self.train_text += " "
            self.update_train()
        elif self.state == "asking" and self.s["list"] != "learn":
            text = self.v_entry.get()
            if text and not text.endswith(" "):
                self.v_entry.set(text + " ")

    def _morse_validate(self):
        self.validate_id = None
        if self.running and self.state == "asking" and normalize(self.v_entry.get()):
            self.check_answer()

    def update_train(self):
        self.lbl_train.config(text=self.train_text[-400:] or "…")

    def clear_train(self):
        self.train_text = ""
        self.update_train()

    def update_training_view(self):
        if self.s["list"] == "training":
            self.train_frame.pack(fill="x", pady=(4, 6), before=self.erow)
        else:
            self.train_frame.pack_forget()

    def training_help(self):
        s = self.s
        if s["key_mode"] == "straight":
            keys = "pioche : " + describe_key(s["key_straight"])
        else:
            keys = "point : %s ; trait : %s (iambic %s)" % (
                describe_key(s["key_dit"]), describe_key(s["key_dah"]), s["iambic"])
        return "Manipulez en morse, le texte décodé s'affiche ci-dessus. (" + keys + ")"

    # ----- enregistrement des scores -----
    def start_session(self):
        self.sess = {"t0": time.time(), "label": LIST_BY_KEY[self.s["list"]][0],
                     "total": 0, "ok": 0, "bad": 0, "attempts": 0}

    def record_attempt(self, answer):
        """Compare chaque essai au mot, caractère par caractère."""
        if not self.sess:
            return
        target = normalize(self.word)
        n = len(target)
        matched = 0
        if answer:
            blocks = difflib.SequenceMatcher(None, target, answer, autojunk=False)
            matched = sum(b.size for b in blocks.get_matching_blocks())
        self.sess["total"] += n
        self.sess["ok"] += matched
        self.sess["bad"] += n - matched
        self.sess["attempts"] += 1

    def finish_session(self):
        """Enregistre l'exercice dans scores.csv ; retourne un résumé."""
        sess, self.sess = self.sess, None
        if not sess or not sess["attempts"]:
            return ""
        seconds = int(time.time() - sess["t0"])
        rate = 100.0 * sess["ok"] / sess["total"] if sess["total"] else 0.0
        duration = "%02d:%02d:%02d" % (seconds // 3600, seconds % 3600 // 60, seconds % 60)
        rate_txt = ("%.1f" % rate).replace(".", ",") + " %"
        row = [time.strftime("%Y-%m-%d %H:%M"), duration, sess["label"],
               sess["total"], sess["ok"], sess["bad"], rate_txt]
        try:
            new = not os.path.exists(SCORES_FILE)
            with open(SCORES_FILE, "a", newline="",
                      encoding="utf-8-sig" if new else "utf-8") as f:
                w = csv.writer(f, delimiter=";")
                if new:
                    w.writerow(SCORE_HEADER)
                w.writerow(row)
        except OSError:
            return "Les scores n'ont pas pu être enregistrés."
        return "Exercice enregistré : %s, %d caractères, taux de réussite %s." % (
            duration, sess["total"], rate_txt)

    def show_history(self):
        rows = []
        try:
            with open(SCORES_FILE, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f, delimiter=";"))[1:]
        except OSError:
            pass
        win = tk.Toplevel(self.root)
        win.title("Historique des scores")
        win.geometry("900x380")
        if not rows:
            ttk.Label(win, text="Aucun exercice enregistré pour le moment.\n"
                      "Les scores sont enregistrés quand vous arrêtez un exercice.",
                      padding=20).pack()
        else:
            box = ttk.Frame(win)
            box.pack(fill="both", expand=True, padx=8, pady=8)
            cols = list(range(len(SCORE_HEADER)))
            tree = ttk.Treeview(box, columns=cols, show="headings")
            widths = (130, 80, 250, 130, 120, 130, 110)
            for i, title in enumerate(SCORE_HEADER):
                tree.heading(i, text=title)
                tree.column(i, width=widths[i], anchor="center" if i != 2 else "w")
            sb = ttk.Scrollbar(box, command=tree.yview)
            tree.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            tree.pack(side="left", fill="both", expand=True)
            for r in reversed(rows):
                tree.insert("", "end", values=r)
        ttk.Label(win, text="Fichier : %s" % SCORES_FILE, foreground="#666666").pack(
            anchor="w", padx=8, pady=(0, 6))

    # ----- voix -----
    def spell_lang(self):
        return (self.speech.lang_of(self.s["voice"]) or "fr")[:2].lower()

    def say(self, text):
        if self.s["voice_on"]:
            self.speech.say(text, self.s["voice"], self.s["voice_rate"],
                            self.s["voice_volume"])

    def speak_entry(self):
        spell = LIST_BY_KEY[self.s["list"]][2]
        text = spell_text(self.word, self.spell_lang()) if spell else self.word
        if self.expl and self.s["read_explanation"]:
            text += ". " + self.expl
        self.say(text)

    # ----- mot suivant automatique -----
    def cancel_auto(self):
        if self.auto_id is not None:
            try:
                self.root.after_cancel(self.auto_id)
            except Exception:
                pass
            self.auto_id = None

    def schedule_auto(self):
        self.cancel_auto()
        if self.running and self.s["auto_next"]:
            self.auto_id = self.root.after(150, self._auto_wait)

    def _auto_wait(self):
        self.auto_id = None
        if not (self.running and self.state == "revealed" and self.s["auto_next"]):
            return
        if self.speech.busy():                      # attendre la fin de la voix
            self.auto_id = self.root.after(150, self._auto_wait)
            return
        self.auto_id = self.root.after(int(self.s["auto_delay"] * 1000), self._auto_fire)

    def _auto_fire(self):
        self.auto_id = None
        if self.running and self.state == "revealed":
            self.next_word()

    # ----- scores -----
    def score_numbers(self):
        total = self.found + self.failed
        pct = 100.0 * self.found / total if total else 0.0
        return self.found, self.failed, pct

    def update_scores(self):
        f, e, p = self.score_numbers()
        self.lbl_found.config(text="Trouvés : %d" % f)
        self.lbl_failed.config(text="Échecs : %d" % e)
        self.lbl_pct.config(text="Réussite : %.0f %%" % p)

    def reset_scores(self):
        self.found = self.failed = 0
        self.update_scores()

    # ----- exercice -----
    def toggle(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def prepare_sidetone(self, force=False):
        s = self.s
        if s["sidetone"] or force:
            try:
                self.sidetone.set_mode(s["sidetone_mode"])
                self.sidetone.prepare(s["freq"], s["volume"], s["key_speed"])
            except Exception:
                pass

    def test_sidetone(self):
        """Joue une séquence d'essai : un son long, puis point, trait, point, trait."""
        s = self.s
        self.prepare_sidetone(force=True)
        st, root = self.sidetone, self.root
        steps = [(0, lambda: st.start(s["freq"], s["volume"])), (700, st.stop)]
        for t in (900, 1500):
            steps.append((t, lambda: st.element(0.06, s["freq"], s["volume"])))
        for t in (1150, 1750):
            steps.append((t, lambda: st.element(0.18, s["freq"], s["volume"])))
        for ms, fn in steps:
            root.after(ms, fn)
        root.after(2300, lambda: (st.stop(), None if self.running else st.release()))
        desc = st.describe()                 # avant la libération du flux
        self.lbl_test.config(text="Test en cours… méthode : %s" % desc)
        root.after(2400, lambda: self.lbl_test.config(text="Test terminé. Méthode : %s" % desc))

    def start(self):
        self.prepare_sidetone()
        if self.s["list"] == "learn" and not self.s["learn_chars"]:
            messagebox.showinfo(APP_NAME, "Cochez au moins un caractère dans la partie Apprentissage.")
            return
        self.words = None
        self.last_word = None
        if self.s["list"] == "training":
            self.begin_session()
            self.running = True
            self.state = "training"
            self.btn_start.config(text="Arrêter")
            self.entry.state(["disabled"])
            self.train_text = ""
            self.update_train()
            self.keyer.reset()
            self.lbl_word.config(text="—", foreground="")
            self.lbl_country.config(text="")
            self.lbl_expl.config(text="")
            self.lbl_msg.config(text=self.training_help())
            self.update_info()
            self.root.focus_set()
            self.scroll.scroll_to(self.ex_frame)
            return
        self.begin_session()
        self.start_session()
        self.running = True
        self.btn_start.config(text="Arrêter")
        self.entry.state(["!disabled"])
        self.scroll.scroll_to(self.ex_frame)
        self.next_word()

    def stop(self):
        was_learning = self.running and self.s["list"] == "learn"
        self.running = False
        summary = self.finish_session()
        self.state = "idle"
        self.cancel_auto()
        self.cb_active()
        self.keyer.reset()
        self.sidetone.stop()
        self.sidetone.release()
        self.down_ids.clear()
        self.audio.stop()
        self.speech.stop()
        self.btn_start.config(text="Démarrer")
        self.v_entry.set("")
        self.entry.state(["disabled"])
        self.lbl_word.config(text="—", foreground="")
        self.lbl_country.config(text="")
        self.lbl_expl.config(text="")
        self.lbl_msg.config(text=("Exercice arrêté. " + summary).strip())
        if was_learning:
            self.show_learn_results()

    def pick_entry(self):
        key = self.s["list"]
        if key == "calls":
            return generate_callsign(), ""
        if key == "learn":
            c = self.pick_learn_char()
            return (c, "") if c else None
        if self.words is None:
            path = list_path(key)
            if key == "perso" and not os.path.exists(path):
                self.write_custom("")
            self.words = load_list(path)
            if not self.words:
                messagebox.showwarning(
                    APP_NAME,
                    "La liste « %s » est vide ou introuvable :\n%s"
                    % (LIST_BY_KEY[key][0], path))
                return None
        entry = random.choice(self.words)
        for _ in range(5):
            if entry[0] != self.last_word or len(self.words) < 2:
                break
            entry = random.choice(self.words)
        return entry

    def next_word(self):
        self.cancel_auto()
        entry = self.pick_entry()
        if entry is None:
            self.stop()
            return
        self.word, self.expl = entry
        self.keytext = key_text(self.word)
        self.last_word = self.word
        self.state = "asking"
        self.fails_word = 0
        self.cur_wpm = float(self.s["speed"])
        self.cur_eff = float(self.eff_now())
        self.vary_word()
        self.v_entry.set("")
        self.lbl_word.config(text="?", foreground="")
        self.lbl_country.config(text="")
        self.lbl_expl.config(text="")
        if self._immediate_learn():
            self.lbl_msg.config(text="Écoutez et tapez le caractère (vérification immédiate).")
        elif self.s["auto_next"]:
            self.lbl_msg.config(text="Écoutez et tapez la réponse : elle est vérifiée dès qu'elle est "
                                     "complète (Entrée valide aussi).")
        else:
            self.lbl_msg.config(text="Écoutez, tapez la réponse puis appuyez sur Entrée.")
        self.update_info()
        self.entry.focus_set()
        self.play_morse()

    def play_morse(self):
        self.speech.stop()
        self.cb_active()
        self.keyer.reset()
        s = self.s
        self.audio.play(self.keytext, self.cur_wpm, self.cur_eff, self.cur_tone(), s["volume"])

    def reveal(self, color, message):
        self.state = "revealed"
        self.lbl_word.config(text=self.word, foreground=color)
        self.lbl_country.config(
            text=callsign_country(self.word) if self.s["list"] == "calls" else "")
        self.lbl_expl.config(text=self.expl)
        if self.s["auto_next"]:
            message = message.split(" Appuyez")[0] + " Mot suivant automatique (Entrée pour aller plus vite)."
        self.lbl_msg.config(text=message)
        self.speak_entry()
        self.schedule_auto()

    def _immediate_learn(self):
        """Apprentissage : vérification dès le caractère saisi (sans Entrée) ?"""
        return self.s["list"] == "learn" and ((not self.s["learn_enter"]) or self.s["auto_next"])

    def _should_autocheck(self):
        """La réponse saisie doit-elle être vérifiée automatiquement (sans Entrée) ?

        - Apprentissage : dès qu'un caractère est saisi si « Valider avec Entrée »
          est décoché, ou si « Mot suivant automatique » est coché.
        - Autres exercices : avec « Mot suivant automatique », dès que la réponse
          a autant de caractères que la réponse attendue.
        """
        text = normalize(self.v_entry.get())
        if not (self.running and self.state == "asking" and text):
            return False
        if self.s["list"] == "learn":
            return self._immediate_learn()
        return bool(self.s["auto_next"]) and len(text) >= len(normalize(self.word))

    def _entry_changed(self, *_):
        if not (self.running and self.state == "asking"):
            return
        text = self.v_entry.get()
        if not text.strip():
            return
        if self._immediate_learn() and not normalize(text):   # caractère inutilisable en morse
            self.root.after(1, lambda: self.v_entry.set(""))
            return
        if self._should_autocheck():
            self.root.after(1, self._immediate_check)

    def _immediate_check(self):
        if self._should_autocheck():
            self.check_answer()

    def on_enter(self, _event=None):
        if not self.running:
            return
        if self.state == "revealed":
            self.next_word()
            return
        self.check_answer()

    def check_answer(self):
        if self.state != "asking":
            return
        answer = normalize(self.v_entry.get())
        if not answer:
            self.play_morse()
            return
        self.audio.stop()
        self.record_attempt(answer)
        if answer == normalize(self.word):
            self.found += 1
            if self.s["list"] == "learn":
                self.record_learn(True)
            self.update_scores()
            self.reveal("#1a9a1a", "Correct ! Appuyez sur Entrée pour le mot suivant.")
        else:
            self.failed += 1
            self.fails_word += 1
            if self.s["list"] == "learn":
                self.record_learn(False)
            msg = "Incorrect (« %s »). Écoutez à nouveau." % self.v_entry.get().strip()
            if self.fails_word % 5 == 0:
                new = max(5.0, round(self.cur_wpm * 0.9, 1))
                if new < self.cur_wpm:
                    self.cur_wpm = new
                    self.cur_eff = max(5.0, min(round(self.cur_eff * 0.9, 1), new))
                    msg += " Vitesse réduite à %g mots/min." % new
            self.lbl_msg.config(text=msg)
            self.v_entry.set("")
            self.update_info()
            self.update_scores()
            self.play_morse()

    def repeat(self):
        if self.running and self.state in ("asking", "revealed"):
            self.cancel_auto()
            self.play_morse()
            self.entry.focus_set()

    def solution(self):
        if not (self.running and self.state == "asking"):
            return
        self.audio.stop()
        self.failed += 1
        self.record_attempt("")
        if self.s["list"] == "learn":
            self.record_learn(False)
        self.update_scores()
        self.reveal("#d11a1a", "Voici la solution. Appuyez sur Entrée pour le mot suivant.")
        self.entry.focus_set()

    def skip(self):
        if self.running and self.state in ("asking", "revealed"):
            self.next_word()

    # ----- liste personnalisée -----
    def write_custom(self, text):
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        try:
            with open(list_path("perso"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + ("\n" if lines else ""))
            return True
        except OSError as e:
            messagebox.showerror(APP_NAME, "Écriture impossible :\n%s" % e)
            return False

    def open_scores_dir(self):
        folder = os.path.dirname(os.path.abspath(SCORES_FILE))
        try:
            os.makedirs(folder, exist_ok=True)
            if SYSTEM == "Windows":
                os.startfile(folder)                  # noqa
            elif SYSTEM == "Darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            messagebox.showinfo(APP_NAME, "Dossier des scores :\n%s" % folder)

    def open_lists_dir(self):
        try:
            if SYSTEM == "Windows":
                os.startfile(LISTS_DIR)           # noqa
            elif SYSTEM == "Darwin":
                subprocess.Popen(["open", LISTS_DIR])
            else:
                subprocess.Popen(["xdg-open", LISTS_DIR])
        except Exception:
            messagebox.showinfo(APP_NAME, "Dossier des listes :\n%s" % LISTS_DIR)

    def edit_custom_list(self):
        path = list_path("perso")
        try:
            with open(path, encoding="utf-8-sig") as f:
                content = f.read()
        except OSError:
            content = ""
        win = tk.Toplevel(self.root)
        win.title("Ma liste personnalisée")
        win.geometry("460x540")
        ttk.Label(win, wraplength=430, text=(
            "Un mot par ligne, avec si vous le souhaitez une explication entre "
            "parenthèses, par exemple : « QRZ? (Qui m'appelle) ».\n"
            "Caractères utilisables : lettres, chiffres et / . , ? = "
            "(les accents sont ignorés au moment de l'émission).")).pack(padx=10, pady=8, anchor="w")
        box = ttk.Frame(win)
        box.pack(fill="both", expand=True, padx=10)
        text = tk.Text(box, undo=True, width=44, height=20)
        sb = ttk.Scrollbar(box, command=text.yview)
        text.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", content)

        def save():
            if self.write_custom(text.get("1.0", "end")):
                self.words = None
                win.destroy()

        bar = ttk.Frame(win)
        bar.pack(pady=8)
        ttk.Button(bar, text="Enregistrer", command=save).pack(side="left", padx=4)
        ttk.Button(bar, text="Annuler", command=win.destroy).pack(side="left", padx=4)

    # ----- fermeture -----
    def on_close(self):
        self.finish_session()
        self.cancel_auto()
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
        self.keyer.reset()
        self.sidetone.cleanup()
        self.audio.cleanup()
        self.speech.stop()
        self.root.destroy()


def main():
    if SYSTEM == "Windows":
        try:   # la barre des tâches utilise alors l'icône de l'application
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CWWordPractice.App")
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
