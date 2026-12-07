"""Start the dashboard over HTTPS (TLS) - encryption in transit.
  python scripts/run_secure.py [port]     -> https://localhost:8502  (browser warns: self-signed cert; choose Advanced > Continue)"""
import sys, subprocess, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from make_cert import make

if __name__ == "__main__":
    port = sys.argv[1] if len(sys.argv) > 1 else "8502"
    crt, key = make()
    print(f"Serving EarthScape over HTTPS on https://localhost:{port}")
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"), "--server.port", port,
                    "--server.sslCertFile", str(crt), "--server.sslKeyFile", str(key)], cwd=ROOT)
