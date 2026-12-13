from cryptography.fernet import Fernet


def test_fernet_round_trip() -> None:
    cipher = Fernet(Fernet.generate_key())
    plaintext = "provider-app-password"
    encrypted = cipher.encrypt(plaintext.encode("utf-8"))
    assert cipher.decrypt(encrypted).decode("utf-8") == plaintext


def test_ciphertext_does_not_contain_plaintext() -> None:
    cipher = Fernet(Fernet.generate_key())
    plaintext = "provider-app-password"
    encrypted = cipher.encrypt(plaintext.encode("utf-8"))
    assert plaintext.encode("utf-8") not in encrypted
