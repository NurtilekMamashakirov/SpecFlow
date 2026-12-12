import secrets
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".env"
with path.open("x") as out:
    path.chmod(0o600)
    for key in ("POSTGRES_PASSWORD", "JWT_SECRET"):
        out.write(f"{key}={secrets.token_hex(32)}\n")
    out.write("API_PORT=8000\n")
