"""The installed platforms, in tab order. None has actions yet, so nothing here talks to a platform."""

from app.modules.accounts.platforms.base import PlatformPlugin

INSTALLED: tuple[PlatformPlugin, ...] = (
    PlatformPlugin(
        key="chatgpt",
        label="ChatGPT",
        color="#10b981",
        url="https://chatgpt.com",
        billing_url="https://chatgpt.com/#pricing",
        credentials=("password", "access_token", "refresh_token", "session_token"),
    ),
    PlatformPlugin(
        key="cursor",
        label="Cursor",
        color="#71717a",
        url="https://cursor.com/dashboard",
        billing_url="https://cursor.com/pricing",
        credentials=("password", "session_token"),
    ),
    PlatformPlugin(
        key="grok",
        label="Grok",
        color="#94a3b8",
        url="https://grok.com",
        billing_url="https://grok.com/plans",
        credentials=("password", "session_token"),
    ),
    PlatformPlugin(
        key="kiro",
        label="Kiro",
        color="#8b5cf6",
        url="https://app.kiro.dev",
        billing_url="https://kiro.dev/pricing",
        credentials=("password", "access_token", "refresh_token"),
    ),
    PlatformPlugin(
        key="gemini",
        label="Gemini",
        color="#0ea5e9",
        url="https://gemini.google.com",
        billing_url="https://one.google.com/about/plans",
        credentials=("password", "api_key"),
    ),
    PlatformPlugin(
        key="deepseek",
        label="DeepSeek",
        color="#2563eb",
        url="https://chat.deepseek.com",
        billing_url="https://platform.deepseek.com/top_up",
        credentials=("password", "api_key"),
    ),
)
