"""Phát hiện nhịp (beat) và điểm nhấn của bài nhạc để cắt hình khớp theo nhạc.

Dùng (qua CLI của VlogKit):
    vlog beats "Audio/music/bai-hat.mp3"        # -> Audio/music/bai-hat.beats.json

Output: tempo (BPM), `beats` (giây), `downbeats` (beat mạnh, giả định nhịp 4/4), `onsets_strong` (điểm nhấn
âm lượng cao: chỗ đẹp để đặt cut, whoosh, title), `sections` (ranh giới đoạn nhạc thô).
Cách dùng trong EDL: chọn `in/out` để mỗi cut rơi vào beat; với montage, mỗi shot dài 2 hoặc 4 beat.
"""
import json
import sys
from pathlib import Path

import librosa
import numpy as np


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    y, sr = librosa.load(str(src), sr=22050, mono=True)
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    beats = librosa.frames_to_time(beat_frames, sr=sr)
    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    onsets = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, units="frames")
    strength = onset_env[onsets]
    strong = librosa.frames_to_time(onsets[strength > np.percentile(strength, 85)], sr=sr) if len(onsets) else []
    # Ranh giới đoạn nhạc: phân cụm đặc trưng chroma theo beat
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    sync = librosa.util.sync(chroma, beat_frames)
    k = max(2, min(8, len(beat_frames) // 32))
    bounds = librosa.segment.agglomerative(sync, k) if sync.shape[1] > k else []
    sections = [round(float(beats[min(b, len(beats) - 1)]), 2) for b in bounds] if len(beats) else []

    data = {"source": src.name, "duration": round(len(y) / sr, 2), "tempo": round(float(np.atleast_1d(tempo)[0]), 1),
            "beats": [round(float(b), 3) for b in beats], "downbeats": [round(float(b), 3) for b in beats[::4]],
            "onsets_strong": [round(float(t), 3) for t in strong], "sections": sections}
    out = src.with_suffix(".beats.json")
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"{src.name}: {data['tempo']} BPM, {len(beats)} beat, {len(strong)} điểm nhấn, đoạn nhạc tại {sections} → {out}")


if __name__ == "__main__":
    main()
