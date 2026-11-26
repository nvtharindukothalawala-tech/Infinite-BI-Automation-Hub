"""Tests for exclusive batch processing protection."""

import json

import pytest

from src.processing_lock import (
    processing_lock,
    ProcessingLockError,
)


def test_lock_created(tmp_path):

    path = tmp_path / "batch.lock"

    with processing_lock(path) as owner:

        assert path.is_file()

        stored = json.loads(
            path.read_text(encoding="utf-8")
        )

        assert stored == owner

        assert owner["pid"] > 0


def test_lock_released_after_success(tmp_path):

    path = tmp_path / "batch.lock"

    with processing_lock(path):

        assert path.exists()

    assert not path.exists()


def test_concurrent_execution_rejected(tmp_path):

    path = tmp_path / "batch.lock"

    with processing_lock(path):

        with pytest.raises(ProcessingLockError):

            with processing_lock(path):

                pass

        assert path.exists()


def test_lock_released_after_exception(tmp_path):

    path = tmp_path / "batch.lock"

    with pytest.raises(RuntimeError):

        with processing_lock(path):

            raise RuntimeError("Synthetic failure")

    assert not path.exists()


def test_existing_lock_preserved(tmp_path):

    path = tmp_path / "batch.lock"

    path.write_text(
        "existing lock",
        encoding="utf-8",
    )

    with pytest.raises(ProcessingLockError):

        with processing_lock(path):

            pass

    assert path.read_text(
        encoding="utf-8"
    ) == "existing lock"


def test_changed_lock_not_removed(tmp_path):

    path = tmp_path / "batch.lock"

    with processing_lock(path):

        path.write_text(
            json.dumps({"lock_id": "different-owner"}),
            encoding="utf-8",
        )

    assert path.exists()


def test_lock_can_be_reused(tmp_path):

    path = tmp_path / "batch.lock"

    with processing_lock(path) as first:

        first_id = first["lock_id"]

    with processing_lock(path) as second:

        assert second["lock_id"] != first_id


def test_independent_lock_paths(tmp_path):

    first = tmp_path / "first.lock"

    second = tmp_path / "second.lock"

    with processing_lock(first):

        with processing_lock(second):

            assert first.exists()

            assert second.exists()

    assert not first.exists()

    assert not second.exists()
