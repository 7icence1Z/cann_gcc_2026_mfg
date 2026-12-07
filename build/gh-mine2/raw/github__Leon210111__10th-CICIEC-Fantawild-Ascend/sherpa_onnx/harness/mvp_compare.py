#!/usr/bin/env python3
"""MVP: compare static vs dynamic om with identical 93-frame input."""

import numpy as np
import soundfile as sf
import kaldi_native_fbank as knf
from ais_bench.infer.interface import InferSession


def compute_feat(path, snip_edges=False):
    data, sr = sf.read(path, always_2d=True, dtype="float32")
    samples = np.ascontiguousarray(data[:, 0])
    opts = knf.FbankOptions()
    opts.frame_opts.dither = 0
    opts.frame_opts.snip_edges = snip_edges
    opts.frame_opts.window_type = "hamming"
    opts.frame_opts.samp_freq = sr
    opts.mel_opts.num_bins = 80
    fbank = knf.OnlineFbank(opts)
    fbank.accept_waveform(sr, (samples * 32768).tolist())
    fbank.input_finished()
    feats = np.stack([fbank.get_frame(i) for i in range(fbank.num_frames_ready)])
    T = (feats.shape[0] - 7) // 6 + 1
    feats = np.lib.stride_tricks.as_strided(
        feats, shape=(T, 560), strides=(6 * 80 * 4, 4)
    )
    return np.copy(feats)


def infer(model_path, x, prompt, mode):
    sess = InferSession(device_id=0, model_path=model_path, debug=False)
    out = sess.infer([x[None], prompt], mode=mode, custom_sizes=10000000)
    logits = np.array(out[0][0])  # (T, vocab)
    return logits


def decode(logits, tokens_path):
    tokens = {}
    with open(tokens_path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            tokens[i] = line.strip().split()[0]
    idx = logits.argmax(axis=-1)
    prev, ids = -1, []
    for i in idx:
        if i != prev:
            ids.append(i)
        prev = i
    ids = [i for i in ids if i != 0]
    return "".join(tokens[i] for i in ids).replace("▁", " ")


def main():
    wav = "./zh.wav"
    tokens = "./tokens.txt"
    static_om = "./sensevoice_static_93.om"
    dynamic_om = "../../models/sensevoice_310B.om"
    prompt = np.array([0, 1, 2, 14], dtype=np.int32)

    # Use snip_edges=False to get 93 frames (matches static model)
    feats = compute_feat(wav, snip_edges=False)
    print(f"features.shape: {feats.shape}")  # expect (93, 560)

    # Static model
    logits_s = infer(static_om, feats, prompt, "static")
    text_s = decode(logits_s, tokens)
    print(f"\n[static]  logits={logits_s.shape}  min={logits_s.min():.3f}  max={logits_s.max():.3f}")
    print(f"[static]  text: {text_s}")

    # Dynamic model — same 93-frame input
    logits_d = infer(dynamic_om, feats, prompt, "dymshape")
    text_d = decode(logits_d, tokens)
    print(f"\n[dynamic] logits={logits_d.shape}  min={logits_d.min():.3f}  max={logits_d.max():.3f}")
    print(f"[dynamic] text: {text_d}")

    # Compare
    diff = np.abs(logits_s - logits_d).max()
    print(f"\nmax_abs_diff(static, dynamic): {diff:.6f}")


if __name__ == "__main__":
    main()
