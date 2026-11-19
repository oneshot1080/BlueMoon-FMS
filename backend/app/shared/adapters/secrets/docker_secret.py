import os
from pathlib import Path

from app.shared.application.ports import SecretProviderPort


class DockerSecretProvider(SecretProviderPort):
    """Read secrets from Docker Secrets (/run/secrets/*) with explicit fallback for local tests."""

    def __init__(self, secrets_dir: str = "/run/secrets") -> None:
        self._secrets_dir = Path(secrets_dir)
        self._cache: dict[str, str] = {}

    def get_secret(self, name: str) -> str:
        if name in self._cache:
            return self._cache[name]

        secret_file = self._secrets_dir / name
        if secret_file.is_file():
            value = secret_file.read_text(encoding="utf-8").strip()
            self._cache[name] = value
            return value

        env_fallback = os.getenv(f"BLUEMOON_TEST_{name.upper()}")
        if env_fallback is not None:
            self._cache[name] = env_fallback.strip()
            return self._cache[name]

        raise RuntimeError(
            f"Không tìm thấy Docker Secret '{name}' tại '{secret_file}'. "
            "Hãy chạy scripts/init_dev_secrets.sh hoặc kiểm tra mount /run/secrets."
        )
