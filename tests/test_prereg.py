import pytest

from gauntlet import prereg


CONFIG = {"lookback": 252, "skip": 21, "orientation": "long"}


def test_roundtrip_and_verify(tmp_path):
    path = tmp_path / "core_preregistration.json"
    prereg.write_registration(
        "core", CONFIG, n_trials=4, pass_threshold=0.5, path=path
    )
    reg = prereg.load(path)
    assert reg["config_hash"] == prereg.config_hash(CONFIG)
    assert reg["n_trials"] == 4
    assert prereg.verify(reg, CONFIG) is True


def test_verify_detects_config_drift(tmp_path):
    path = tmp_path / "reg.json"
    prereg.write_registration("core", CONFIG, n_trials=4, pass_threshold=0.5, path=path)
    reg = prereg.load(path)
    drifted = dict(CONFIG, lookback=100)  # config changed after registration
    assert prereg.verify(reg, drifted) is False


def test_verify_detects_hand_edit(tmp_path):
    path = tmp_path / "reg.json"
    prereg.write_registration("core", CONFIG, n_trials=4, pass_threshold=0.5, path=path)
    reg = prereg.load(path)
    reg["n_trials"] = 1  # tamper: weaken the deflation bar without re-hashing
    assert prereg.verify(reg, CONFIG) is False


def test_require_registration_missing_fails_closed(tmp_path):
    with pytest.raises(prereg.PreRegistrationMissingError):
        prereg.require_registration("core", CONFIG, path=tmp_path / "absent.json")


def test_require_registration_tampered_fails_closed(tmp_path):
    path = tmp_path / "reg.json"
    prereg.write_registration("core", CONFIG, n_trials=4, pass_threshold=0.5, path=path)
    with pytest.raises(prereg.PreRegistrationTamperedError):
        prereg.require_registration("core", dict(CONFIG, skip=5), path=path)


def test_require_registration_valid_returns_reg(tmp_path):
    path = tmp_path / "reg.json"
    prereg.write_registration("core", CONFIG, n_trials=4, pass_threshold=0.5, path=path)
    reg = prereg.require_registration("core", CONFIG, path=path)
    assert reg["config_hash"] == prereg.config_hash(CONFIG)
