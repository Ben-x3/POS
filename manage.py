#!/usr/bin/env python
import os
import sys

# === Cargar variables desde .env (si existe) ===
def load_dotenv_from_file():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.join(base_dir, ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    except Exception:
        # Si falla el .env, seguimos con el entorno actual
        pass

def main():
    load_dotenv_from_file()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pos_local.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "No se pudo importar Django. ¿Está el entorno activo y Django instalado?"
        ) from exc
    execute_from_command_line(sys.argv)

if __name__ == "__main__":
    main()
