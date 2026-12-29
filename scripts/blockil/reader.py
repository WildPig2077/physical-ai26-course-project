"""Read only front RGB and 8-D action from an already split LeRobot 3.0 recording."""

import json

import av
import numpy as np
import pyarrow.parquet as pq

from policy import features

STEPS = np.array([[22, 26, 30, 34], [526, 536, 546, 556], [1048, 1058, 1068, 1078]])


def source(folder, ep):
    info = json.loads((folder / "meta/info.json").read_text(encoding="utf-8-sig"))
    assert info["fps"] == 60 and info["codebase_version"] == "v3.0"
    meta = next(
        x
        for f in sorted((folder / "meta/episodes").rglob("*.parquet"))
        for x in pq.read_table(f).to_pylist()
        if x["episode_index"] == ep
    )
    p = folder / info["data_path"].format(
        chunk_index=meta["data/chunk_index"], file_index=meta["data/file_index"]
    )
    table = pq.read_table(p, columns=["episode_index", "frame_index", "action"])
    table = table.filter(np.array(table["episode_index"]) == ep).sort_by(
        [("frame_index", "ascending")]
    )
    assert np.array_equal(
        np.array(table["frame_index"]), np.arange(int(meta["length"]))
    )
    a = np.asarray(table["action"].to_pylist(), np.float32)
    name = "observation.images.front"
    key = f"videos/{name}/"
    video = folder / info["video_path"].format(
        video_key=name,
        chunk_index=meta[key + "chunk_index"],
        file_index=meta[key + "file_index"],
    )
    start = int(round(meta[key + "from_timestamp"] * 60))
    return a, video, start


def decode(video, start):
    wanted = STEPS.ravel().tolist()
    result = {}
    with av.open(str(video)) as vid:
        st = vid.streams.video[0]
        st.thread_count = 3
        if start > 0:
            vid.seek(int(start / 60 / st.time_base), stream=st, backward=True)
        for f in vid.decode(video=0):
            k = int(round(60 * f.time)) - start
            if k in wanted:
                result[k] = f.to_ndarray(format="rgb24")
            if k >= max(wanted):
                break
    assert len(result) == len(wanted), (video, start, result.keys())
    return result


def vectors(frames):
    return np.stack(
        [[features(frames[int(t)])[j] for t in row] for j, row in enumerate(STEPS)]
    )
