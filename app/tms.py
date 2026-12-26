import asyncio
import random
import time
from functools import lru_cache
from typing import Any
from urllib.parse import quote
import httpx
from app.config import get_settings

class TmsError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class TmsNotFound(TmsError):
    pass


class TmsValidationError(TmsError):
    pass


def parse_response(response: httpx.Response) -> Any:
    if response.status_code == 404:
        raise TmsNotFound(f"TMS resource not found: {response.text[:200]}", 404)
    if 400 <= response.status_code < 500:
        raise TmsValidationError(
            f"TMS rejected request ({response.status_code}): {response.text[:200]}",
            response.status_code,
        )
    if response.status_code >= 500:
        raise TmsError(f"TMS server error ({response.status_code})", response.status_code)
    return response.json()

class RateLimiter:
    def __init__(self, per_minute: int):
        self.capacity = float(per_minute)
        self.tokens = float(per_minute)
        self.rate = per_minute / 60
        self.updated = time.monotonic()
        self.lock = asyncio.Lock()

    async def acquire(self) -> None:
        while True:
            async with self.lock:
                now = time.monotonic()
                self.tokens = min(
                    self.capacity,
                    self.tokens + (now - self.updated) * self.rate,
                )
                self.updated = now
                if self.tokens >= 1:
                    self.tokens -= 1
                    return
                wait = (1 - self.tokens) / self.rate
            await asyncio.sleep(wait)

class CircuitBreaker:
    def __init__(self, threshold: int = 5, cooldown: float = 30):
        self.threshold = threshold
        self.cooldown = cooldown
        self.failures = 0
        self.opened_until = 0.0

    def check(self) -> None:
        if time.monotonic() < self.opened_until:
            raise TmsError("TMS circuit open, try later")

    def record_success(self) -> None:
        self.failures = 0
        self.opened_until = 0.0

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_until = time.monotonic() + self.cooldown
class TmsClient:
    def __init__(self, base_url: str, api_key: str, rate_limit: int, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.rate_limiter = RateLimiter(rate_limit)
        self.breaker = CircuitBreaker()
        self.timeout = timeout
        self.http = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    async def request(self, method: str, path: str, *,params: dict[str, Any] | None = None, json: dict[str, Any] | None = None, idempotency_key: str | None = None, max_attempts: int = 4) -> httpx.Response:
        headers = {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        last_error: TmsError | None = None
        for attempt in range(max_attempts):
            self.breaker.check()
            await self.rate_limiter.acquire()
            response = await self.send(method, path, params, json, headers)
            if response is None:
                self.breaker.record_failure()
                last_error = TmsError("TMS network error")
                await asyncio.sleep(self.backoff(attempt))
                continue

            if response.status_code == 429:
                retry_after = float(response.headers.get("Retry-After", "2"))
                await asyncio.sleep(retry_after)
                continue
            if response.status_code >= 500:
                self.breaker.record_failure()
                last_error = TmsError("TMS server error", response.status_code)
                await asyncio.sleep(self.backoff(attempt))
                continue

            self.breaker.record_success()
            return response

        raise last_error or TmsError("TMS request failed")

    async def send(self, method, path, params, json, headers) -> httpx.Response | None:
        try:
            return await self.http.request(
                method, path, params=params, json=json, headers=headers
            )
        except httpx.HTTPError:
            return None

    @staticmethod
    def backoff(attempt: int) -> float:
        return min(8.0, 0.5 * 2**attempt) + random.uniform(0, 0.25)

    async def list_ndr(self,*, status: str = "open", page: int = 1, per_page: int = 50, awb: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {
            "status": status,
            "page": page,
            "per_page": per_page,
        }
        if awb:
            params["awb"] = awb
        response = await self.request("GET", "/v1/ndr", params=params)
        return parse_response(response)

    async def get_shipment(self, awb: str) -> dict[str, Any]:
        response = await self.request("GET", f"/v1/shipments/{quote(awb)}")
        return parse_response(response)

    async def get_pincode(self, pincode: str) -> dict[str, Any]:
        response = await self.request("GET", f"/v1/pincodes/{quote(pincode)}")
        return parse_response(response)

    async def schedule_reattempt(self, awb: str, *, date: str, slot: str, note: str | None = None, idempotency_key: str) -> dict[str, Any]:
        body = {"date": date, "slot": slot, "note": note}
        response = await self.request(
            "POST",
            f"/v1/shipments/{quote(awb)}/reattempt",
            json=body,
            idempotency_key=idempotency_key,
        )
        return parse_response(response)

    async def update_address(self, awb: str, *, line1: str, landmark: str, city: str, pincode: str,idempotency_key: str) -> dict[str, Any]:
        body = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}
        response = await self.request(
            "POST",
            f"/v1/shipments/{quote(awb)}/address",
            json=body,
            idempotency_key=idempotency_key,
        )
        return parse_response(response)

    async def set_prepaid(self, awb: str, *, idempotency_key: str) -> dict[str, Any]:
        response = await self.request(
            "POST",
            f"/v1/shipments/{quote(awb)}/payment-mode",
            json={"mode": "prepaid"},
            idempotency_key=idempotency_key,
        )
        return parse_response(response)

    async def mark_rto(self, awb: str, *, reason: str, idempotency_key: str) -> dict[str, Any]:
        response = await self.request(
            "POST",
            f"/v1/shipments/{quote(awb)}/rto",
            json={"reason": reason},
            idempotency_key=idempotency_key,
        )
        return parse_response(response)

    async def opt_out(self, awb: str, *, idempotency_key: str) -> dict[str, Any]:
        response = await self.request(
            "POST",
            f"/v1/shipments/{quote(awb)}/opt-out",
            json={},
            idempotency_key=idempotency_key,
        )
        return parse_response(response)

    async def create_webhook(self, url: str) -> dict[str, Any]:
        response = await self.request("POST", "/v1/webhooks", json={"url": url})
        return parse_response(response)

    async def create_sandbox_ndr(self,*,reason_code: str, language: str | None = None, customer_name: str | None = None) -> dict[str, Any]:
        body = {
            "reason_code": reason_code,
            "language": language,
            "customer_name": customer_name,
        }
        response = await self.request("POST", "/v1/sandbox/ndr", json=body)
        return parse_response(response)

    async def close(self) -> None:
        await self.http.aclose()

@lru_cache
def get_tms_client() -> TmsClient:
    settings = get_settings()
    return TmsClient(
        base_url=settings.tms_base_url,
        api_key=settings.tms_api_key.get_secret_value(),
        rate_limit=settings.tms_rate_limit,
        timeout=settings.tms_timeout,
    )
