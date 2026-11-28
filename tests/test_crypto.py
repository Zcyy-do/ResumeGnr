from app.services.crypto import decrypt_text, encrypt_text, mask_email, mask_phone


def test_encrypt_roundtrip():
    plain = '{"basics":{"email":"a@example.com","phone":"13812345678"}}'
    token = encrypt_text(plain)
    assert token.startswith("enc:")
    assert token != plain
    assert decrypt_text(token) == plain


def test_encrypt_is_idempotent():
    token = encrypt_text("hello")
    assert encrypt_text(token) == token


def test_plaintext_passthrough():
    assert decrypt_text("plain-json") == "plain-json"
    assert encrypt_text("") == ""


def test_masks_sensitive_fields():
    assert mask_email("zhangsan@example.com").startswith("z***")
    assert mask_phone("13812345678") == "138****5678"
    assert mask_email("") == ""
    assert mask_phone("abc") == "***"