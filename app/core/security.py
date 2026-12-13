from cryptography.fernet import Fernet, InvalidToken
from app.core.config import settings

_cipher = Fernet(settings.encryption_key.get_secret_value().encode("ascii"))

def encrypt_secret(value: str) -> str:
    if not value:
        raise ValueError("Secret cannot be empty")
    return _cipher.encrypt(value.encode("utf-8")).decode("ascii")

def decrypt_secret(ciphertext: str) -> str:
    try:
        return _cipher.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Cannot decrypt stored secret; verify ENCRYPTION_KEY") from exc
