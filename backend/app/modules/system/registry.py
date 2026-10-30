"""Known runtime settings (editable from the UI). Modules add their own keys via `Module.settings`;
unknown keys are rejected so the settings table can't be used as an arbitrary data store."""

DEFAULTS: dict[str, str] = {}


def register(defaults: dict[str, str]) -> None:
    for k, v in defaults.items():
        DEFAULTS.setdefault(k, v)
