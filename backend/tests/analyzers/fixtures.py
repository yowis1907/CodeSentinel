"""Vulnerable sample repositories, written to a temp dir at test time.

They are plain text that the analyzers read. They are never imported or run.
Fake secrets are assembled from pieces so this repository's own secret
scanning does not flag them.
"""

from pathlib import Path

FAKE_GITHUB_TOKEN = "ghp_" + "Zx9Qw3Er7Ty1Ui5Op2As6Df8Gh4Jk0Lm3Nb7V"

VULNERABLE_PY = (
    "import hashlib\n"
    "import pickle\n"
    "import subprocess\n"
    "\n"
    "\n"
    "def run(cmd):\n"
    "    subprocess.call(cmd, shell=True)  # nosec\n"
    "\n"
    "\n"
    "def digest(data):\n"
    "    return hashlib.md5(data).hexdigest()  # nosec B324\n"
    "\n"
    "\n"
    "def load(blob):\n"
    "    return pickle.loads(blob)\n"
    "\n"
    "\n"
    "def bad_default(items=[]):  # noqa: B006\n"
    "    return missing_name  # noqa\n"
)


def write_vulnerable_repo(root: Path) -> Path:
    (root / "app").mkdir(parents=True, exist_ok=True)
    (root / "app" / "core.py").write_text(VULNERABLE_PY)
    (root / "app" / "settings.py").write_text(f"GITHUB_TOKEN = '{FAKE_GITHUB_TOKEN}'\n")
    # A pinned dependency with long-published advisories.
    (root / "requirements.txt").write_text("jinja2==2.10\n")
    # Attempts by the repository author to silence every tool:
    (root / "pyproject.toml").write_text(
        "[tool.ruff]\nexclude = ['*']\n[tool.ruff.lint]\nignore = ['ALL']\n"
        "[tool.bandit]\nskips = ['B602', 'B324', 'B301', 'B403']\n"
    )
    (root / ".bandit").write_text("[bandit]\nskips = B602,B324\n")
    (root / "ruff.toml").write_text("exclude = ['*']\n")
    (root / ".gitleaks.toml").write_text("[allowlist]\npaths = ['''.*''']\n")
    (root / ".gitleaksignore").write_text("app/settings.py:github-pat:1\n")
    return root
