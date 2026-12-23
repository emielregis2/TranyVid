"""Show a Windows native-like folder selector in the user's desktop session."""
import json
import sys
import tkinter as tk
from tkinter import filedialog

def main():
    root=tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path=filedialog.askdirectory(parent=root, initialdir=sys.argv[1] if len(sys.argv)>1 else None,
                                 title="TranyVid: wybierz aktywny katalog", mustexist=False)
    root.destroy()
    print(json.dumps(path or ""))

if __name__=="__main__":
    main()
