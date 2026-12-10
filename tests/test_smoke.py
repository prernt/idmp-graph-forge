import forge


def test_main_exists() -> None:
    assert callable(forge.main)