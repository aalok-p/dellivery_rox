from typing import Any
import httpx
from app.channels.base import InboundMessage, OutboundMessage
from app.config import get_settings

class TelegramChannel:
    name = "telegram"
    def __init__(self, token: str, timeout: float = 15.0):
        self.token = token
        self.api = f"https://api.telegram.org/bot{token}"
        self.http = httpx.AsyncClient(timeout=timeout)

    async def send(self, recipient_id: str, message: OutboundMessage) -> dict[str, Any]:
        response = await self.http.post(
            f"{self.api}/sendMessage",
            json={"chat_id": recipient_id, "text": message.text},
        )
        response.raise_for_status()
        data = response.json()
        return data.get("result") or data

    async def verify(self, payload: dict[str, Any], headers: dict[str, str]) -> bool:
        return True

    def parse_inbound(self, payload: dict[str, Any]) -> InboundMessage | None:
        message = payload.get("message") or payload.get("edited_message")
        if not message:
            return None
        chat = message.get("chat") or {}
        sender_id = chat.get("id")
        text = message.get("text")
        if sender_id is None:
            return None

        case_token = None
        if text and text.startswith("/start"):
            parts = text.split(maxsplit=1)
            case_token = parts[1].strip() if len(parts) > 1 else ""
            text = None

        return InboundMessage(
            channel=self.name,
            sender_id=str(sender_id),
            text=text,
            case_token=case_token,
            raw=payload,
        )

    async def close(self) -> None:
        await self.http.aclose()

_channel: TelegramChannel | None = None

def get_telegram_channel() -> TelegramChannel:
    global _channel
    if _channel is None:
        settings = get_settings()
        token = settings.telegram_bot_token.get_secret_value()
        _channel = TelegramChannel(token=token)
    return _channel
