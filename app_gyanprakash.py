"""SN Voice Hisab — Gyanprakash
Ye file sirf customer ki alag tables (gyanprakash_*) chunti hai; poora app app.py se chalta hai.
Streamlit Cloud par Main file path: app_gyanprakash.py
"""
import os
import runpy

os.environ["TABLE_PREFIX"] = "gyanprakash"
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"), run_name="__main__")
