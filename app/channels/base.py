from dataclasses import dataclass, field
from typing import Any, Protocol

@dataclass
class InboundMessage:
    channel: str
    sender_id: str
    text: str | None
    case_token: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

@dataclass
class OutboundMessage:
    text: str
    buttons: list[str] = field(default_factory=list)

class Channel(Protocol):
    name: str

    async def send(self, recipient_id: str, message: OutboundMessage) -> dict[str, Any]:
        ...
    async def verify(self, payload: dict[str, Any], headers: dict[str, str]) -> bool:
        ...
    def parse_inbound(self, payload: dict[str, Any]) -> InboundMessage | None:
        ...
