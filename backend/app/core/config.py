"""Application configuration loaded from environment."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://fesem:fesem_dev@localhost:5432/fesem_calibration"
    )

    # JWT
    jwt_algorithm: str = "HS256"
    jwt_secret: str = Field(default="CHANGE-ME-IN-PRODUCTION-USE-RS256")
    jwt_expire_minutes: int = 60 * 8

    # Object storage
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "fesem-certificates"
    s3_region: str = "us-east-1"

    # Calibration policy
    crm_expiry_warn_days: int = 60          # ISO 16700 §6.4
    min_readings_per_axis: int = 3          # GUM Type A min
    max_readings_per_axis: int = 30
    confidence_level: float = 0.9545        # 95.45 % => k≈2 (large dof)
    certificate_validity_months: int = 12   # Default ISO 17025 §7.8 cycle

    # Audit
    app_name: str = "FESEM Calibration System"
    calculator_version: str = "1.0.0-GUM"


settings = Settings()
