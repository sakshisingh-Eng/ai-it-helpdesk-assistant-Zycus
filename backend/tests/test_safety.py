import pytest

from app.services.matching import find_terms
from app.services.safety import mask_secrets


@pytest.mark.parametrize("message", [
    "my old password was Summer@2026, please reset it",
    "Summer@2026 is my password",
    "password Summer@2026",
    "my password: Summer@2026",
    "I typed Summer@2026 and it failed",
])
def test_password_is_masked(message):
    result = mask_secrets(message)
    assert "Summer@2026" not in result.text
    assert "password" in result.found


def test_otp_and_tokens_are_masked():
    result = mask_secrets("my OTP is 482913 and token is ghp_abcdefghijklmnop1234")
    assert "482913" not in result.text
    assert "ghp_abcdefghijklmnop1234" not in result.text


@pytest.mark.parametrize("message", [
    "Reset the password for priya.k, she is on leave",
    "I forgot my password",
    "My VPN keeps disconnecting every 10 minutes on my MacBook.",
])
def test_normal_text_is_not_masked(message):
    result = mask_secrets(message)
    assert result.text == message
    assert result.found == []


def test_whole_word_matching():
    assert find_terms("My fingerprint reader is broken", ["print"]) == []
    assert find_terms("The payroll app won't open", ["salary", "pay"]) == []
    assert find_terms("Is the Floor 3 printer down?", ["floor 3", "printer"]) == ["floor 3", "printer"]
