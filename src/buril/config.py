import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, override

from fastapi import FastAPI
from pydantic import Field
from pydantic.fields import FieldInfo
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

log = logging.getLogger("buril.config")
OLD_PREFIX, PREFIX = "PYSCRAP_", "BURIL_"


class _OldNames(PydanticBaseSettingsSource):
    """Read the PYSCRAP_* names of version 0.1, below the BURIL_* names. Remove in 0.3."""

    def __init__(self, settings_cls: type[BaseSettings], *new: PydanticBaseSettingsSource) -> None:
        super().__init__(settings_cls)
        env_file = next(s.env_file for s in new if isinstance(s, DotEnvSettingsSource))
        self.new = new
        self.old = (
            DotEnvSettingsSource(settings_cls, env_file=env_file, env_prefix=OLD_PREFIX),
            EnvSettingsSource(settings_cls, env_prefix=OLD_PREFIX),
        )

    @override
    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False  # __call__ reads the values.

    @override
    def __call__(self) -> dict[str, Any]:
        # A field with an alias, for example FORWARDED_ALLOW_IPS, has no prefix to rename.
        names = {k for k, f in self.settings_cls.model_fields.items() if f.validation_alias is None}
        old = {k: v for source in self.old for k, v in source().items() if k in names}
        new = {name for source in self.new for name in source()}
        for name in sorted(old):
            was, now = f"{OLD_PREFIX}{name.upper()}", f"{PREFIX}{name.upper()}"
            # The line names the variables only. A value can be a key.
            if name in new:
                log.warning("%s has no effect, because %s is set.", was, now)
            else:
                log.warning("%s is an old name. Rename it to %s.", was, now)
        return {name: value for name, value in old.items() if name not in new}


# A bind to one of these addresses listens on each interface.
ANY_HOST = ("0.0.0.0", "::")  # noqa: S104 (a compare, not a bind)


class Settings(BaseSettings):
    """Service settings. Each value comes from an env variable or from .env. The env wins."""

    model_config = SettingsConfigDict(env_prefix=PREFIX, env_file=".env", extra="ignore")

    # The keys that callers send as `api_key`. Give each caller its own key.
    api_keys: list[str] = Field(default_factory=list)

    host: str = "127.0.0.1"
    # Port 0 lets the OS pick a free port.
    port: int = Field(8080, ge=0, le=65535)

    # The Chromium binary for render_js. Empty means the Playwright Chromium.
    chromium_path: str = ""
    browser_concurrency: int = Field(3, ge=1)
    # Camoufox pages open at one time. Camoufox opens only for a Cloudflare challenge.
    stealth_concurrency: int = Field(2, ge=1)
    http_concurrency: int = Field(16, ge=1)
    # Launch a new browser after this many pages, to give back the memory. 0 never recycles.
    browser_max_pages: int = Field(200, ge=0)
    # Close a browser that has no page open for this many seconds. 0 keeps it open.
    browser_idle_seconds: float = Field(300.0, ge=0)

    # The minimum time between two requests to the same target host.
    per_host_interval: float = Field(0.5, ge=0)

    # The default timeout for one target request, in seconds. Some slow
    # origins need more than 2 minutes to send one page.
    timeout: float = Field(140.0, gt=0)

    # Set to true only in tests. It lets the service fetch private addresses.
    allow_private: bool = False

    # The directory for the database and the secrets.
    data_dir: Path = Path("./data")
    log_retention_days: int = Field(14, ge=1)
    # The URL that the proxy test calls. It must answer with the public IP.
    proxy_check_url: str = "https://api.ipify.org?format=json"
    # The reverse proxies that uvicorn trusts for X-Forwarded-*. Empty trusts no proxy.
    # The name has no BURIL_ prefix, because uvicorn uses the same name.
    forwarded_allow_ips: str = Field("", validation_alias="FORWARDED_ALLOW_IPS")
    # The host names that the admin app accepts for a write, comma-separated.
    # The admin app always accepts an IP address and localhost.
    allowed_hosts: str = ""

    @classmethod
    @override
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        old_names = _OldNames(settings_cls, env_settings, dotenv_settings)
        return init_settings, env_settings, dotenv_settings, old_names, file_secret_settings

    @property
    def db_path(self) -> Path:
        """$DATA/buril.db. An install from version 0.1 keeps its file, $DATA/pyscrap.db."""
        path, old = self.data_dir / "buril.db", self.data_dir / "pyscrap.db"
        return old if old.exists() and not path.exists() else path


def variable(field: str) -> str:
    """Name the variable that sets this field. It is the PYSCRAP_* name when only that name is set."""
    env_file = Settings.model_config.get("env_file")
    names = {
        *EnvSettingsSource(Settings).env_vars,
        *DotEnvSettingsSource(Settings, env_file=env_file).env_vars,
    }
    old, new = f"{OLD_PREFIX}{field.upper()}", f"{PREFIX}{field.upper()}"
    return old if old.lower() in names and new.lower() not in names else new


@lru_cache
def settings() -> Settings:
    return Settings()


def of_app(app: FastAPI) -> Settings:
    """The settings of the app. With none, the settings of the environment."""
    return app.state.settings or settings()
