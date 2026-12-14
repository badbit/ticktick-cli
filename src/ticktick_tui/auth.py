from __future__ import annotations

import os

import keyring

SERVICE = "ticktick-terminal"
ACCOUNT = "api-token"


def get_token():
    # Precedence: the environment variable wins over the login keyring entry,
    # so a stale exported TICKTICK_API_TOKEN shadows a freshly saved token.
    token = os.environ.get("TICKTICK_API_TOKEN", "").strip()
    if token:
        return token
    try:
        return (keyring.get_password(SERVICE, ACCOUNT) or "").strip() or None
    except Exception:
        return None


def save_token(token):
    token = token.strip()
    # No plaintext fallback: only native credential vaults.
    backend = keyring.get_keyring()
    allowed = ("keyring.backends.SecretService", "keyring.backends.macOS", "keyring.backends.Windows")
    if backend.__class__.__module__ == "keyring.backends.chainer":
        backend = next((b for b in backend.backends if b.__class__.__module__.startswith(allowed)), None)
    if backend is None or not backend.__class__.__module__.startswith(allowed):
        raise RuntimeError("No hay un almacén seguro disponible. Usa TICKTICK_API_TOKEN en esta sesión.")
    backend.set_password(SERVICE, ACCOUNT, token)

