import json

import pytest

from gauntlet import attestation

CONFIG_ID = "c" * 64
DATA_SHA = "d" * 64


def _write(tmp_path, payload):
    path = tmp_path / "attestation.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _valid_payload(**overrides):
    payload = attestation.build_attestation(
        oos_deflated_sharpe=0.97,
        deployed_config=CONFIG_ID,
        data_sha256=DATA_SHA,
        generated_at="2026-07-19T00:00:00+00:00",
    )
    payload.update(overrides)
    return payload


def _validate(path, **overrides):
    kwargs = dict(min_oos_deflated_sharpe=0.95, expected_deployed_config=CONFIG_ID)
    kwargs.update(overrides)
    return attestation.validate_attestation(path, **kwargs)


def test_valid_attestation_passes(tmp_path):
    result = _validate(_write(tmp_path, _valid_payload()))
    assert result.valid is True
    assert result.failures == ()


def test_build_stamps_spec_and_legacy_files_still_validate(tmp_path):
    assert _valid_payload()["spec"] == attestation.SPEC
    legacy = _valid_payload()
    del legacy["spec"]  # files frozen before the extraction have no spec field
    assert _validate(_write(tmp_path, legacy)).valid is True


def test_missing_file_denies(tmp_path):
    result = _validate(tmp_path / "absent.json")
    assert result.valid is False
    assert "missing" in result.failures[0]


def test_invalid_json_denies(tmp_path):
    path = tmp_path / "attestation.json"
    path.write_text("{not json", encoding="utf-8")
    assert _validate(path).valid is False


def test_missing_required_field_denies(tmp_path):
    payload = _valid_payload()
    del payload["data_sha256"]
    result = _validate(_write(tmp_path, payload))
    assert result.valid is False
    assert any("data_sha256" in f for f in result.failures)


def test_below_threshold_denies(tmp_path):
    result = _validate(_write(tmp_path, _valid_payload(oos_deflated_sharpe=0.80)))
    assert result.valid is False
    assert any("0.8" in f for f in result.failures)


def test_optimistic_cost_model_denies(tmp_path):
    result = _validate(_write(tmp_path, _valid_payload(cost_model="zero_cost")))
    assert result.valid is False
    assert any("cost_model" in f for f in result.failures)


def test_survivorship_not_true_denies(tmp_path):
    result = _validate(_write(tmp_path, _valid_payload(survivorship_free=False)))
    assert result.valid is False


def test_config_mismatch_denies(tmp_path):
    result = _validate(_write(tmp_path, _valid_payload(deployed_config="e" * 64)))
    assert result.valid is False
    assert any("deployed_config" in f for f in result.failures)


def test_malformed_data_hash_denies(tmp_path):
    result = _validate(_write(tmp_path, _valid_payload(data_sha256="short")))
    assert result.valid is False


def test_signature_roundtrip(tmp_path):
    key = "secret"
    payload = attestation.build_attestation(
        oos_deflated_sharpe=0.97,
        deployed_config=CONFIG_ID,
        data_sha256=DATA_SHA,
        signing_key=key,
    )
    path = _write(tmp_path, payload)
    result = _validate(
        path, require_signature=True,
        signature_verifier=attestation.make_hmac_verifier(key),
    )
    assert result.valid is True


def test_signature_required_without_verifier_denies(tmp_path):
    # requiring a signature before a verifier is wired must fail CLOSED
    payload = _valid_payload(signature=attestation.sign_payload(_valid_payload(), "secret"))
    result = _validate(_write(tmp_path, payload), require_signature=True)
    assert result.valid is False
    assert any("signature" in f for f in result.failures)


def test_tampered_signed_payload_denies(tmp_path):
    key = "secret"
    payload = attestation.build_attestation(
        oos_deflated_sharpe=0.97,
        deployed_config=CONFIG_ID,
        data_sha256=DATA_SHA,
        signing_key=key,
    )
    payload["oos_deflated_sharpe"] = 9.99  # tamper AFTER signing
    result = _validate(
        _write(tmp_path, payload), require_signature=True,
        signature_verifier=attestation.make_hmac_verifier(key),
    )
    assert result.valid is False
    assert any("signature verification failed" in f for f in result.failures)


def test_wrong_key_denies(tmp_path):
    payload = attestation.build_attestation(
        oos_deflated_sharpe=0.97,
        deployed_config=CONFIG_ID,
        data_sha256=DATA_SHA,
        signing_key="right-key",
    )
    result = _validate(
        _write(tmp_path, payload), require_signature=True,
        signature_verifier=attestation.make_hmac_verifier("wrong-key"),
    )
    assert result.valid is False


def test_broken_verifier_denies(tmp_path):
    def broken(_unsigned, _sig):
        raise RuntimeError("verifier exploded")

    payload = _valid_payload(signature="deadbeef")
    result = _validate(
        _write(tmp_path, payload), require_signature=True, signature_verifier=broken
    )
    assert result.valid is False
    assert any("verification error" in f for f in result.failures)


def test_deployment_config_id_changes_with_any_param():
    rows = [("calm", "max_daily_loss_pct", "0.03"), ("stress", "max_daily_loss_pct", "0.02")]
    base = attestation.deployment_config_id(rows)
    tweaked = attestation.deployment_config_id(
        [("calm", "max_daily_loss_pct", "0.06"), rows[1]]
    )
    assert base != tweaked
    assert base == attestation.deployment_config_id(list(reversed(rows)))  # order-stable


def test_write_attestation_roundtrip(tmp_path):
    payload = _valid_payload()
    path = attestation.write_attestation(payload, tmp_path / "evidence" / "a.json")
    assert _validate(path).valid is True


def test_never_raises_on_garbage(tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
    result = _validate(path)  # array, not object: deny, don't crash
    assert result.valid is False
