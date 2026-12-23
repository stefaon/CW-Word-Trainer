import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import cw_word_practice
    cw_word_practice.main()
except Exception as exc:
    import tkinter
    from tkinter import messagebox
    tkinter.Tk().withdraw()
    messagebox.showerror("CW Word Trainer", str(exc))
