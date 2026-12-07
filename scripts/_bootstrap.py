"""Shared setup for scripts: make backend importable and load backend/.env, wherever the script is run from."""
import os
import sys

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, BACKEND_DIR)
# config.Settings reads ".env" relative to the working directory
os.chdir(BACKEND_DIR)
