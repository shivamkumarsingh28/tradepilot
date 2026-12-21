from tradepilot.security.pii import mask_text, unmask_text


def test_masks_phone_and_email_and_restores():
    text = "Call +971 50 123 4567 or mail buyer@example.com for 20 bags cement"
    masked, vault = mask_text(text)
    assert "+971" not in masked and "buyer@example.com" not in masked
    assert "20 bags cement" in masked
    assert unmask_text(masked, vault) == text
