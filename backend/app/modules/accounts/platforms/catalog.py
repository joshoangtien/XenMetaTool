"""The installed platforms, in tab order. Only ChatGPT has actions so far; the rest just store accounts."""

from app.modules.accounts.platforms.base import PlatformPlugin
from app.modules.accounts.platforms.chatgpt import PLUGIN as CHATGPT

COMMON = ("password", "totp_secret", "recovery_email", "cookie")

INSTALLED: tuple[PlatformPlugin, ...] = (
    CHATGPT,
    PlatformPlugin(
        key="cursor",
        label="Cursor",
        color="#71717a",
        url="https://cursor.com/dashboard",
        billing_url="https://cursor.com/pricing",
        credentials=(*COMMON, "session_token"),
    ),
    PlatformPlugin(
        key="grok",
        label="Grok",
        color="#94a3b8",
        url="https://grok.com",
        billing_url="https://grok.com/plans",
        credentials=(*COMMON, "session_token"),
    ),
    PlatformPlugin(
        key="kiro",
        label="Kiro",
        color="#8b5cf6",
        url="https://app.kiro.dev",
        billing_url="https://kiro.dev/pricing",
        credentials=(*COMMON, "access_token", "refresh_token"),
    ),
    PlatformPlugin(
        key="gemini",
        label="Gemini",
        color="#0ea5e9",
        url="https://gemini.google.com",
        billing_url="https://one.google.com/about/plans",
        credentials=(*COMMON, "api_key"),
    ),
    PlatformPlugin(
        key="deepseek",
        label="DeepSeek",
        color="#2563eb",
        url="https://chat.deepseek.com",
        billing_url="https://platform.deepseek.com/top_up",
        credentials=(*COMMON, "api_key"),
    ),
)
