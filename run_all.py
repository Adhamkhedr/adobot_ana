# run_all.py
import subprocess, sys, signal, os

PROCS = []

def start(cmd):
    print("▶", " ".join(cmd))
    return subprocess.Popen(cmd)

try:
    # Backend (FastAPI)
    PROCS.append(start(["uvicorn", "main:app", "--reload", "--port", "8000"]))

    # Frontend (Streamlit)
    PROCS.append(start(["streamlit", "run", "streamlit_app.py", "--server.port", "8501"]))

    # Wait until one of them exits
    for p in PROCS:
        p.wait()

except KeyboardInterrupt:
    pass
finally:
    print("\n⏹  Shutting down...")
    for p in PROCS:
        try:
            p.terminate()
        except Exception:
            pass
