import os

import pytest

POSIX = os.name == "posix"


class FakeMsvcrt:
    LK_NBLCK = 2

    def __init__(self):
        self.calls = []

    def locking(self, fd, mode, length):
        self.calls.append((fd, mode, length))


def test_non_posix_lock_uses_first_byte_msvcrt_locking(tmp_path, monkeypatch):
    from scripts.demo import seed_competition_sandbox as seed

    fake = FakeMsvcrt()
    monkeypatch.setattr(seed, "IS_POSIX", False)
    monkeypatch.setattr(seed, "_fcntl", None)
    monkeypatch.setattr(seed, "_msvcrt", fake)
    with (tmp_path / "lock").open("w+") as handle:
        seed.lock_nonblocking(handle)
        assert fake.calls == [(handle.fileno(), fake.LK_NBLCK, 1)]


@pytest.mark.skipif(not POSIX, reason="fcntl.flock is available on POSIX only")
def test_posix_lock_still_uses_flock(tmp_path):
    from scripts.demo import seed_competition_sandbox as seed

    path = tmp_path / "lock"
    with path.open("w+") as first, path.open("r+") as second:
        seed.lock_nonblocking(first, posix=True)
        with pytest.raises(BlockingIOError):
            seed.lock_nonblocking(second, posix=True)


def test_non_posix_path_checks_skip_owner_mode_but_keep_shape(tmp_path, monkeypatch):
    from scripts.demo import seed_competition_sandbox as seed

    monkeypatch.setattr(seed, "IS_POSIX", False)
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o755)
    assert seed.require_private_path(shared) == shared.resolve()

    plain = tmp_path / "plain.txt"
    plain.write_text("synthetic", encoding="utf-8")
    assert seed.resolve_temp_path(plain) == plain.resolve()


@pytest.mark.skipif(not POSIX, reason="POSIX ownership and symlink creation")
def test_posix_path_checks_enforce_owner_mode_and_reject_symlinks(tmp_path):
    from scripts.demo import seed_competition_sandbox as seed

    shared = tmp_path / "shared"
    shared.mkdir()
    with pytest.raises(ValueError):
        seed.require_private_path(shared, posix=True)

    link = tmp_path / "link"
    link.symlink_to(shared, target_is_directory=True)
    with pytest.raises(ValueError):
        seed.resolve_temp_path(link)
