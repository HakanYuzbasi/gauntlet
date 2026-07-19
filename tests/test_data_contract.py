import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

from gauntlet import data_contract as dc


@dataclass(frozen=True)
class Reading:
    as_of: datetime
    value: float


NOW = datetime(2026, 7, 19, 12, 0, tzinfo=timezone.utc)
RAW = b"date,value\n2026-07-19,1.0\n"


def _snapshot(records=None, raw=RAW, policy=None):
    return dc.load_snapshot(
        records if records is not None else [Reading(NOW - timedelta(hours=2), 1.0)],
        source="vendor_x",
        dataset_sha256=dc.sha256_hex(raw),
        policy=policy,
    )


def test_fresh_verified_snapshot_is_admissible():
    _snapshot().assert_admissible(NOW, raw_bytes=RAW)


def test_empty_dataset_denies():
    with pytest.raises(dc.DataContractError, match="empty"):
        _snapshot(records=[]).assert_admissible(NOW)


def test_stale_dataset_denies():
    old = [Reading(NOW - timedelta(days=10), 1.0)]
    with pytest.raises(dc.DataContractError, match="stale"):
        _snapshot(records=old).assert_admissible(NOW)


def test_naive_now_denies():
    with pytest.raises(dc.DataContractError, match="timezone-aware"):
        _snapshot().assert_admissible(datetime(2026, 7, 19, 12, 0))


def test_naive_record_denies():
    naive = [Reading(datetime(2026, 7, 19, 10, 0), 1.0)]
    with pytest.raises(dc.DataContractError, match="timezone-naive"):
        _snapshot(records=naive).assert_admissible(NOW)


def test_record_without_as_of_denies():
    with pytest.raises(dc.DataContractError, match="as_of"):
        _snapshot(records=[object()]).assert_admissible(NOW)


def test_hash_mismatch_denies():
    with pytest.raises(dc.DataContractError, match="hash mismatch"):
        _snapshot().assert_admissible(NOW, raw_bytes=RAW + b"tampered")


def test_malformed_provenance_hash_denies():
    snap = dc.load_snapshot(
        [Reading(NOW, 1.0)], source="vendor_x", dataset_sha256="not-a-hash"
    )
    with pytest.raises(dc.DataContractError, match="missing/malformed"):
        snap.assert_admissible(NOW)


def test_historical_requires_raw_bytes():
    # years-old data: freshness is meaningless, provenance is mandatory
    old = [Reading(NOW - timedelta(days=3650), 1.0)]
    snap = _snapshot(records=old)
    snap.assert_admissible_historical(RAW)
    with pytest.raises(dc.DataContractError, match="hash mismatch"):
        snap.assert_admissible_historical(RAW + b"x")
    with pytest.raises(dc.DataContractError):
        snap.assert_admissible_historical(None)


def test_negative_staleness_policy_refused():
    with pytest.raises(dc.DataContractError):
        dc.StalenessPolicy(max_staleness_days=-1)


def test_provenance_verify_roundtrip():
    prov = dc.Provenance("vendor_x", "2026-07-19T00:00:00+00:00", dc.sha256_hex(RAW))
    assert prov.verify(RAW) is True
    assert prov.verify(b"other") is False
    assert dc.Provenance("v", "t", "bad").verify(RAW) is False


def test_write_manifest(tmp_path):
    snap = _snapshot()
    path = dc.write_manifest(snap, tmp_path / "evidence" / "manifest.json",
                             extra={"note": "unit-test"})
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["dataset_sha256"] == dc.sha256_hex(RAW)
    assert manifest["rows"] == 1
    assert manifest["source"] == "vendor_x"
    assert manifest["first_date"] == "2026-07-19"
    assert manifest["note"] == "unit-test"
