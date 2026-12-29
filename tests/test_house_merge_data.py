"""Merging datasets must leave existing paths alone, even on invalid input."""

import pytest

from scripts.advanced.merge_house_datasets import checked_paths


def test_merge_requires_separate_new_directory(tmp_path):
    inputs = [tmp_path / name for name in ("right", "left")]
    for root in inputs:
        (root / "meta").mkdir(parents=True)
        (root / "meta" / "info.json").write_text("{}", encoding="utf-8")
    keep = tmp_path / "user.txt"
    keep.write_text("intact", encoding="utf-8")
    for existing in [tmp_path, inputs[0], inputs[1], keep]:
        with pytest.raises(FileExistsError):
            checked_paths(inputs, existing)
    with pytest.raises(ValueError, match="separate"):
        checked_paths(inputs, inputs[0] / "output")
    with pytest.raises(ValueError, match="distinct"):
        checked_paths([inputs[0], inputs[0]], tmp_path / "new")
    with pytest.raises(ValueError, match="distinct"):
        checked_paths(inputs[:1], tmp_path / "new")
    with pytest.raises(FileNotFoundError):
        checked_paths([inputs[0], tmp_path / "absent"], tmp_path / "new")
    assert keep.read_text(encoding="utf-8") == "intact"
    assert checked_paths(inputs, tmp_path / "new") == (inputs, tmp_path / "new")
    assert not (tmp_path / "new").exists()
