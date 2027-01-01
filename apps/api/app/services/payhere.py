from functools import cache
from hashlib import md5
from typing import Any

import httpx
from fastapi import HTTPException
from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class PayHereSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    billing_merchant_id: str = ""
    billing_merchant_secret: SecretStr = SecretStr("")
    billing_app_id: str = ""
    billing_app_secret: SecretStr = SecretStr("")
    billing_public_url: HttpUrl | None = None
    billing_monthly_lkr: int = Field(default=0, ge=0, le=100000)
    billing_sandbox: bool = True

    @property
    def configured(self) -> bool:
        return bool(self.billing_merchant_id and self.billing_merchant_secret.get_secret_value()
                    and self.billing_app_id and self.billing_app_secret.get_secret_value()
                    and self.billing_public_url and self.billing_public_url.scheme == "https"
                    and self.billing_monthly_lkr > 0)

    @property
    def origin(self) -> str:
        return "https://sandbox.payhere.lk" if self.billing_sandbox else "https://www.payhere.lk"

    def checksum(self, *fields: str) -> str:
        secret = md5(self.billing_merchant_secret.get_secret_value().encode()).hexdigest().upper()
        return md5(("".join(fields) + secret).encode()).hexdigest().upper()


@cache
def payhere_settings() -> PayHereSettings:
    return PayHereSettings()


class PayHereMerchant:
    def __init__(self, settings: PayHereSettings) -> None:
        self.settings = settings

    def request(self, method: str, path: str, body: dict | None = None) -> Any:
        root = self.settings.origin + "/merchant/v1"
        auth = (self.settings.billing_app_id, self.settings.billing_app_secret.get_secret_value())
        try:
            with httpx.Client(timeout=8, follow_redirects=False) as client:
                issued = client.post(root + "/oauth/token", auth=auth,
                                     data={"grant_type": "client_credentials"})
                issued.raise_for_status()
                token = issued.json()["access_token"]
                result = client.request(method, root + path, json=body,
                                        headers={"Authorization": "Bearer " + token})
                result.raise_for_status()
                data = result.json()
                if data.get("status") != 1:
                    raise ValueError
                return data.get("data")
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            raise HTTPException(503, "The payment provider could not confirm the request.") from exc
