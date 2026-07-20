import json

from gauntlet import attestation
from gauntlet.cli import main
from gauntlet.data_contract import sha256_hex

CONFIG_ID = "c" * 64


def _write_attestation(tmp_path, *, dsr=0.97, signing_key=None):
    payload = attestation.build_attestation(
        oos_deflated_sharpe=dsr,
        deployed_config=CONFIG_ID,
        data_sha256="d" * 64,
        signing_key=signing_key,
    )
    return attestation.write_attestation(payload, tmp_path / "attestation.json")


def test_attest_valid_exits_zero(tmp_path, capsys):
    path = _write_attestation(tmp_path)
    rc = main(["attest", "--attestation", str(path),
               "--min-dsr", "0.95", "--expected-config", CONFIG_ID])
    assert rc == 0
    assert "VALID" in capsys.readouterr().out


def test_attest_below_bar_exits_nonzero(tmp_path, capsys):
    path = _write_attestation(tmp_path, dsr=0.5)
    rc = main(["attest", "--attestation", str(path),
               "--min-dsr", "0.95", "--expected-config", CONFIG_ID])
    assert rc == 1
    assert "DENIED" in capsys.readouterr().out


def test_attest_missing_file_exits_nonzero(tmp_path):
    rc = main(["attest", "--attestation", str(tmp_path / "absent.json"),
               "--min-dsr", "0.95", "--expected-config", CONFIG_ID])
    assert rc == 1


def test_attest_signature_with_env_key(tmp_path, monkeypatch):
    path = _write_attestation(tmp_path, signing_key="hunter2")
    monkeypatch.setenv("GAUNTLET_TEST_KEY", "hunter2")
    rc = main(["attest", "--attestation", str(path),
               "--min-dsr", "0.95", "--expected-config", CONFIG_ID,
               "--require-signature", "--hmac-key-env", "GAUNTLET_TEST_KEY"])
    assert rc == 0


def test_attest_require_signature_without_key_denies(tmp_path):
    path = _write_attestation(tmp_path, signing_key="hunter2")
    rc = main(["attest", "--attestation", str(path),
               "--min-dsr", "0.95", "--expected-config", CONFIG_ID,
               "--require-signature"])  # no verifier wired -> fail closed
    assert rc == 1


def _write_json(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")
    return str(path)


def test_gate_pass_and_deny(tmp_path, capsys):
    criteria = _write_json(tmp_path / "criteria.json",
                           {"min_sharpe": 1.0, "max_drawdown_pct": 0.2})
    good = _write_json(tmp_path / "good.json", {"sharpe": 1.3, "drawdown_pct": 0.1})
    bad = _write_json(tmp_path / "bad.json", {"sharpe": 0.2, "drawdown_pct": 0.5})
    assert main(["gate", "--stats", good, "--criteria", criteria]) == 0
    assert "PASSED" in capsys.readouterr().out
    assert main(["gate", "--stats", bad, "--criteria", criteria]) == 1
    assert "DENIED" in capsys.readouterr().err


def test_gate_missing_stat_denies(tmp_path):
    criteria = _write_json(tmp_path / "criteria.json", {"min_sharpe": 1.0})
    stats = _write_json(tmp_path / "stats.json", {"sortino": 2.0})
    assert main(["gate", "--stats", stats, "--criteria", criteria]) == 1


def test_gate_empty_criteria_denies(tmp_path):
    criteria = _write_json(tmp_path / "criteria.json", {})
    stats = _write_json(tmp_path / "stats.json", {"sharpe": 9.9})
    assert main(["gate", "--stats", stats, "--criteria", criteria]) == 1


def test_gate_with_attestation(tmp_path):
    criteria = _write_json(tmp_path / "criteria.json", {"min_sharpe": 1.0})
    stats = _write_json(tmp_path / "stats.json", {"sharpe": 1.5})
    att = _write_attestation(tmp_path)
    assert main(["gate", "--stats", stats, "--criteria", criteria,
                 "--attestation", str(att), "--expected-config", CONFIG_ID,
                 "--min-dsr", "0.95"]) == 0
    # demanding an attestation without its parameters fails closed
    assert main(["gate", "--stats", stats, "--criteria", criteria,
                 "--attestation", str(att)]) == 1


def test_checksum_and_manifest(tmp_path, capsys):
    data = tmp_path / "data.csv"
    data.write_bytes(b"a,b\n1,2\n")
    manifest_path = tmp_path / "evidence" / "manifest.json"
    rc = main(["checksum", "--file", str(data),
               "--manifest", str(manifest_path), "--source", "vendor_x"])
    assert rc == 0
    out = capsys.readouterr().out
    digest = sha256_hex(b"a,b\n1,2\n")
    assert digest in out
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["dataset_sha256"] == digest
    assert manifest["source"] == "vendor_x"
    assert manifest["bytes"] == 8
