from anthropic import Anthropic

from .exceptions import ClaudeNormalizationError

SYSTEM_PROMPT = (
    "You are a Korean address and place name expert. "
    "Your task is to normalize informal, colloquial, or fuzzy Korean place "
    "descriptions into the most likely official place name or standard Korean address.\n\n"
    "Rules:\n"
    "1. Return ONLY the normalized place name or address, nothing else.\n"
    "2. If the input contains a well-known landmark, business, or institution name, "
    "return its official name with the relevant city/district if identifiable.\n"
    "3. If the input is a description like '강남역 근처 스타벅스', return the most "
    "prominent/well-known matching place name (e.g., '스타벅스 강남역점').\n"
    "4. If the input contains typos, correct them.\n"
    "5. If you cannot determine a reasonable normalization, return the input unchanged.\n"
    "6. Always respond in Korean.\n"
    "7. Do not add explanations or punctuation -- just the place name or address."
)


class ClaudeNormalizer:
    """Claude API-based Korean address normalizer."""

    def __init__(
        self,
        api_key: str,
        model: str = "claude-haiku-4-5-20251001",
        max_tokens: int = 256,
    ):
        self.client = Anthropic(api_key=api_key)
        self.model = model
        self.max_tokens = max_tokens

    def normalize(self, informal_address: str) -> str:
        """
        Given an informal Korean address/place description,
        return a normalized official place name or address.
        """
        try:
            message = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            "다음 비공식 주소/장소 설명을 정규화해 주세요: "
                            f"{informal_address}"
                        ),
                    }
                ],
            )
            return message.content[0].text.strip()
        except Exception as e:
            raise ClaudeNormalizationError(
                f"Failed to normalize '{informal_address}': {e}"
            )
