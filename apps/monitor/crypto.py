import base64
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _get_fernet() -> Fernet:
    configured_key = getattr(settings, "TOKEN_ENCRYPTION_KEY", "")
    if configured_key:
        key = configured_key.encode("utf-8") if isinstance(configured_key, str) else configured_key
    else:
        digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def generate_token(nbytes: int = 32) -> str:
    """生成高强度 URL-safe 随机巡检 Token。"""
    return secrets.token_urlsafe(nbytes)


def encrypt_token(plain_token: str) -> str:
    """使用 Fernet 对明文 Token 进行对称加密，返回 UTF-8 密文字符串。"""
    if not plain_token:
        raise ValueError("Token must not be empty.")
    return _get_fernet().encrypt(plain_token.encode("utf-8")).decode("utf-8")


def decrypt_token(encrypted_token: str) -> str:
    """解密密文 Token，密文损坏或密钥不匹配时抛出 ValueError。"""
    if not encrypted_token:
        raise ValueError("Encrypted token must not be empty.")
    try:
        return _get_fernet().decrypt(encrypted_token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError) as exc:
        raise ValueError("Invalid or corrupted encrypted token.") from exc
