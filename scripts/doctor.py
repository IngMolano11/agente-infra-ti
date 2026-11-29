"""Diagnóstico multiplataforma (Windows/Linux) del entorno del proyecto.

Comprueba versión de Python, dependencias instaladas, Docker, espacio libre,
presencia de variables en .env (sin imprimir valores) y conectividad opcional
con servicios locales (Qdrant, Ollama). Devuelve código != 0 ante fallos críticos.
"""

from __future__ import annotations

import argparse
import importlib
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values

REQUIRED_MODULES = [
    "google.genai",
    "qdrant_client",
    "pydantic",
    "pydantic_settings",
    "httpx",
    "telegram",
    "pypdf",
    "openpyxl",
    "structlog",
]


def check_python_version() -> tuple[bool, str]:
    major, minor, micro = sys.version_info[:3]
    ok = (major == 3) and (11 <= minor <= 13)
    return ok, f"Python {major}.{minor}.{micro} (esperado 3.11–3.13)"


def check_modules() -> tuple[bool, list[str]]:
    missing = []
    for mod in REQUIRED_MODULES:
        try:
            importlib.import_module(mod)
        except Exception as exc:  # noqa: BLE001
            missing.append(f"{mod} ({exc.__class__.__name__})")
    return len(missing) == 0, missing


def check_disk_space(min_gb: float = 5.0) -> tuple[bool, str]:
    usage = shutil.disk_usage(Path.cwd())
    free_gb = usage.free / (1024**3)
    return free_gb >= min_gb, f"{free_gb:.1f} GB libres (mínimo recomendado: {min_gb:.0f} GB)"


def check_docker() -> tuple[bool, str]:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False, "docker no encontrado en PATH"
    proc = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode == 0:
        return True, f"Docker activo (Server {proc.stdout.strip()})"
    return False, "Docker instalado pero daemon detenido (abre Docker Desktop)"


def check_env_file() -> tuple[bool, list[str]]:
    env_path = Path(".env")
    if not env_path.exists():
        return False, [".env no existe todavía (copia .env.example a .env para fases con API)"]
    values = dotenv_values(env_path)
    issues = []
    for key in ("GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN"):
        val = (values.get(key) or "").strip()
        if not val or val.startswith("your_"):
            issues.append(f"{key} sin configurar en .env")
    return len(issues) == 0, issues


def check_http_service(name: str, url: str) -> tuple[bool, str]:
    try:
        resp = httpx.get(url, timeout=3.0)
        return resp.status_code < 400, f"{name} respondió HTTP {resp.status_code} ({url})"
    except Exception as exc:  # noqa: BLE001
        return False, f"{name} inaccesible en {url} ({exc.__class__.__name__})"


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico del entorno del agente Infra TI.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Falla también si Docker, .env, Qdrant u Ollama no están listos.",
    )
    args = parser.parse_args()

    critical_failures = 0

    def report(label: str, ok: bool, detail: str, critical: bool = True) -> None:
        nonlocal critical_failures
        icon = "[OK]  " if ok else ("[FAIL]" if critical else "[WARN]")
        print(f"{icon} {label}: {detail}")
        if not ok and critical:
            critical_failures += 1

    print("=== Diagnóstico del Entorno (Agente Infraestructura de TI — Ruta 1) ===")
    py_ok, py_msg = check_python_version()
    report("Versión de Python", py_ok, py_msg, critical=True)

    mods_ok, missing = check_modules()
    report(
        "Dependencias Python",
        mods_ok,
        "todas instaladas" if mods_ok else f"faltan: {', '.join(missing)}",
        critical=True,
    )

    disk_ok, disk_msg = check_disk_space()
    report("Espacio en disco", disk_ok, disk_msg, critical=True)

    env_example_ok = Path(".env.example").exists()
    report(
        "Plantilla .env.example",
        env_example_ok,
        "presente" if env_example_ok else "no encontrada",
        critical=True,
    )

    docker_ok, docker_msg = check_docker()
    report("Docker Engine", docker_ok, docker_msg, critical=args.strict)

    env_ok, env_issues = check_env_file()
    report(
        "Variables .env",
        env_ok,
        "claves presentes (valores ocultos)" if env_ok else "; ".join(env_issues),
        critical=args.strict,
    )

    env_vals = dotenv_values(".env") if Path(".env").exists() else {}
    qdrant_url = (env_vals.get("QDRANT_URL") or "http://localhost:6333").rstrip("/")
    ollama_url = (env_vals.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")

    qd_ok, qd_msg = check_http_service("Qdrant", f"{qdrant_url}/healthz")
    report("Servicio Qdrant", qd_ok, qd_msg, critical=args.strict)

    ol_ok, ol_msg = check_http_service("Ollama", f"{ollama_url}/api/tags")
    report("Servicio Ollama", ol_ok, ol_msg, critical=args.strict)

    print("======================================================================")
    if critical_failures:
        print(f"Resultado: FALLO ({critical_failures} comprobaciones críticas fallaron).")
        return 1
    print("Resultado: OK (entorno base listo).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
