from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import Settings
from app.modules.identity.adapters.outbound.casbin_service import CasbinPolicyEngine
from app.modules.identity.adapters.outbound.security_adapters import (
    Argon2PasswordHasher,
    PyJwtTokenService,
)
from app.shared.adapters.crypto.aes_hmac import AesHmacCccdCrypto
from app.shared.adapters.persistence.database import create_db_engine, create_db_session_factory
from app.shared.adapters.secrets.docker_secret import DockerSecretProvider


@dataclass
class AppContainer:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    secrets: DockerSecretProvider
    cccd_crypto: AesHmacCccdCrypto
    password_hasher: Argon2PasswordHasher
    token_service: PyJwtTokenService
    policy_engine: CasbinPolicyEngine


def build_container(
    *,
    settings: Settings | None = None,
    database_url: str | None = None,
) -> AppContainer:
    cfg = settings or Settings()
    secrets = DockerSecretProvider(cfg.secrets_dir)
    resolved_db_url = database_url or cfg.build_database_url(secrets.get_secret("db_password"))
    engine = create_db_engine(resolved_db_url)
    session_factory = create_db_session_factory(engine=engine)
    cccd_crypto = AesHmacCccdCrypto(
        enc_key_b64=secrets.get_secret("cccd_enc_key"),
        hmac_key_b64=secrets.get_secret("cccd_hmac_key"),
    )
    token_service = PyJwtTokenService(secret=secrets.get_secret("jwt_secret"))
    policy_engine = CasbinPolicyEngine(engine=engine, model_path=cfg.casbin_model_path)
    return AppContainer(
        settings=cfg,
        engine=engine,
        session_factory=session_factory,
        secrets=secrets,
        cccd_crypto=cccd_crypto,
        password_hasher=Argon2PasswordHasher(),
        token_service=token_service,
        policy_engine=policy_engine,
    )
