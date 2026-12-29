"""Small ACT input checks using local CPU data, with no model downloads."""

import numpy as np
import pytest

av = pytest.importorskip("av")
pa = pytest.importorskip("pyarrow")
pytest.importorskip("torch")
pytest.importorskip("lerobot")
from scripts.advanced import train_house_assembly_act as train  # noqa: E402


def test_same_length_recording_cannot_reuse_the_other_images(tmp_path):
    def write(path, level):
        with av.open(str(path), "w") as output:
            stream = output.add_stream("ffv1", rate=30)
            stream.width = stream.height = 16
            stream.pix_fmt = "yuv420p"
            for _ in range(2):
                rgb = np.full((16, 16, 3), level, np.uint8)
                output.mux(stream.encode(av.VideoFrame.from_ndarray(rgb, format="rgb24")))
            output.mux(stream.encode())

    cache = tmp_path / "front.npy"
    video = tmp_path / "front.mkv"
    for level in (0, 255):
        write(video, level)
        for _ in range(2):
            mm = train._stream_decode_to_memmap([video], 2, cache, 8, 8, batch_size=1)
            assert mm.shape == (2, 8, 8, 3)
            assert abs(mm.mean() - level) <= 2
            del mm
    assert len(list(tmp_path.glob("front_*.npy"))) == 2


@pytest.mark.parametrize("episodes,frames", [
    ([0, 0, 1, 1], [0, 1, 0, 1]),
    ([0, 0, 1, 1], [0, 2, 0, 1]),
    ([0, 1, 0, 1], [0, 0, 0, 0]),
    ([0, 0, 1, 1], [0, 1, 1, 2]),
])
def test_episode_boundaries(tmp_path, monkeypatch, episodes, frames):
    (tmp_path / "meta").mkdir()
    (tmp_path / "meta/info.json").write_text("{}", encoding="utf-8")
    (tmp_path / "data").mkdir()
    table = pa.table({"episode_index": episodes, "frame_index": frames,
                      "observation.state": [[0.] * 9] * 4, "action": [[1.] * 8] * 4})
    train.pq.write_table(table, tmp_path / "data/demo.parquet")
    monkeypatch.setattr(train, "_stream_decode_to_memmap", lambda *a: np.zeros((4, 8, 8, 3), np.uint8))
    if episodes == [0, 0, 1, 1] and frames == [0, 1, 0, 1]:
        data = train.load_lerobot_dataset(tmp_path, tmp_path / "cache")
        assert data["end_idx"].tolist() == [1, 1, 3, 3]
    else:
        with pytest.raises(ValueError, match="recording order"):
            train.load_lerobot_dataset(tmp_path, tmp_path / "cache")
