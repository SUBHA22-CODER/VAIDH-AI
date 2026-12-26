"""Model tiers and cost accounting."""
from pydantic import BaseModel

from ..config import Settings
from ..schemas.core import Tier


class ModelSpec(BaseModel):
    tier: Tier
    name: str
    base_url: str
    # API spend per million tokens. Local inference has no API price; compute is reported as seconds instead.
    usd_in_per_m: float | None = None
    usd_out_per_m: float | None = None


def registry(s: Settings) -> dict[Tier, ModelSpec]:
    return {
        Tier.FAST: ModelSpec(tier=Tier.FAST, name=s.fast_model, base_url=s.fast_base_url),
        Tier.REASONING: ModelSpec(tier=Tier.REASONING, name=s.reasoning_model, base_url=s.reasoning_base_url),
    }


def estimate_tokens(text: str) -> int:
    """Labelled estimate (about 4 characters per token), used for budgeting before a call."""
    return max(1, (len(text) + 3) // 4)
