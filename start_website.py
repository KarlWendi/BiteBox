"""Start the BiteBox API and Streamlit website locally with cross-platform .venv and .env support."""
import importlib.util
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

API_HEALTH_URL = "http://127.0.0.1:8000/health"
WEBSITE_URL = "http://localhost:8501"
PROJECT_FOLDER = Path(__file__).resolve().parent
ENV_FILE = PROJECT_FOLDER / ".env"


def load_dotenv(env_path=ENV_FILE, environ=None):
    """Load simple KEY=VALUE entries from .env without overwriting existing variables."""
    target = os.environ if environ is None else environ
    path = Path(env_path)
    if not path.is_file():
        return []
    loaded = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key not in target:
            target[key] = value
            loaded.append(key)
    return loaded


def find_project_python(project_folder=PROJECT_FOLDER):
    """Return the workspace virtualenv Python if present, otherwise None."""
    folder = Path(project_folder)
    for candidate in (
        folder / ".venv" / "bin" / "python",
        folder / ".venv" / "Scripts" / "python.exe",
    ):
        if candidate.is_file():
            return candidate
    return None


def relaunch_with_project_python_if_needed(project_folder=PROJECT_FOLDER):
    """Use the local .venv if the current interpreter lacks required packages."""
    missing_packages = [
        package
        for package in ("uvicorn", "streamlit", "httpx", "fastapi")
        if importlib.util.find_spec(package) is None
    ]
    if not missing_packages:
        return

    venv_python = find_project_python(project_folder)
    if venv_python and venv_python.resolve() != Path(sys.executable).resolve():
        print(
            "Current Python is missing BiteBox packages; "
            f"restarting with {venv_python}..."
        )
        raise SystemExit(
            subprocess.call([str(venv_python), str(Path(__file__).resolve())])
        )

    missing = ", ".join(missing_packages)
    raise RuntimeError(
        f"The selected Python ({sys.executable}) is missing: {missing}. "
        "Install dependencies with: python -m pip install -r requirements.txt"
    )


def wait_for_url(url, attempts=60):
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=1):
                return True
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.5)
    return False


def wait_for_website(attempts=60):
    return wait_for_url(WEBSITE_URL, attempts=attempts)


def _stop_process(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()


def main():
    relaunch_with_project_python_if_needed()
    loaded_keys = load_dotenv()
    if loaded_keys:
        print(f"Loaded {len(loaded_keys)} setting(s) from {ENV_FILE.name}.")

    env = os.environ.copy()
    api_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api:app"],
        cwd=PROJECT_FOLDER,
        env=env,
    )
    website_process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "website.py",
            "--server.headless=true",
        ],
        cwd=PROJECT_FOLDER,
        env=env,
    )

    try:
        if not wait_for_url(API_HEALTH_URL, attempts=40):
            print(f"Warning: API health check did not respond at {API_HEALTH_URL}.")
        if wait_for_website():
            webbrowser.open(WEBSITE_URL)
        else:
            print(f"The website did not start in time. Try opening {WEBSITE_URL}")

        website_process.wait()
    except KeyboardInterrupt:
        pass
    finally:
        _stop_process(website_process)
        _stop_process(api_process)


if __name__ == "__main__":
    main()
