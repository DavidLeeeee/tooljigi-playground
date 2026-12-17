from playground_core.observability.redact import redact, redact_text


def test_secrets_and_personal_data_are_hidden() -> None:
    text = redact_text("key sk-ant-api03-abcdefghijklmnop and kim@tooljigi-demo.com call 010-1234-5678 "
                       "Authorization: Bearer abc.def.ghi")
    assert "abcdefghijklmnop" not in text
    assert "kim@" not in text and "k***@tooljigi-demo.com" in text
    assert "1234-5678" not in text and "5678" in text
    assert "abc.def.ghi" not in text


def test_secret_keys_in_mappings() -> None:
    out = redact({"api_key": "x", "nested": {"password": "y"}, "path": "a.txt"})
    assert out == {"api_key": "***", "nested": {"password": "***"}, "path": "a.txt"}
