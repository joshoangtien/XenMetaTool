"""Temp-mail providers. Add one by implementing `MailProvider` and registering it in `get_provider`."""

from app.modules.mail.providers.base import MailProvider, ProviderError, ProviderMessage, ProviderSession


def get_provider(name: str = "guerrilla") -> MailProvider:
    from app.modules.mail.providers.guerrilla import GuerrillaProvider

    if name != "guerrilla":
        raise ProviderError(f"Unknown mail provider {name!r}")
    return GuerrillaProvider.shared()


__all__ = ["MailProvider", "ProviderError", "ProviderMessage", "ProviderSession", "get_provider"]
