#!/usr/bin/env python3
"""VAD + multi-tier dymdims NPU inference harness.

Pipeline:
  audio -> SileroVAD (CPU) -> speech segments -> tier selection -> SenseVoice NPU -> text

Tiers (LFR frames -> audio duration):
  32  -> ~2s   (commands)
  63  -> ~4s   (short sentences)
  93  -> ~5.5s (normal sentences)
  154 -> ~9s   (long sentences)
"""

import sys
import time
import numpy as np
import soundfile as sf
import kaldi_native_fbank as knf
import onnxruntime as ort
from ais_bench.infer.interface import InferSession

TIERS = [32, 63, 93, 154]  # LFR frames
SAMPLE_RATE = 16000
VAD_CHUNK = 512  # silero vad window size


def load_audio(path):
    data, sr = sf.read(path, always_2d=True, dtype="float32")
    samples = np.ascontiguousarray(data[:, 0])
    if sr != SAMPLE_RATE:
        import librosa
        samples = librosa.resample(samples, orig_sr=sr, target_sr=SAMPLE_RATE)
    return samples


def compute_feat(samples, target_frames):
    opts = knf.FbankOptions()
    opts.frame_opts.dither = 0
    opts.frame_opts.snip_edges = False
    opts.frame_opts.window_type = "hamming"
    opts.frame_opts.samp_freq = SAMPLE_RATE
    opts.mel_opts.num_bins = 80
    fbank = knf.OnlineFbank(opts)
    fbank.accept_waveform(SAMPLE_RATE, (samples * 32768).tolist())
    fbank.input_finished()
    feats = np.stack([fbank.get_frame(i) for i in range(fbank.num_frames_ready)])
    T = (feats.shape[0] - 7) // 6 + 1
    feats = np.lib.stride_tricks.as_strided(feats, shape=(T, 560), strides=(6*80*4, 4))
    feats = np.copy(feats)
    # pad or truncate to target_frames
    if feats.shape[0] < target_frames:
        feats = np.pad(feats, ((0, target_frames - feats.shape[0]), (0, 0)))
    else:
        feats = feats[:target_frames]
    return feats


def select_tier(samples):
    """Select smallest tier that fits the audio."""
    raw_frames = int(len(samples) / SAMPLE_RATE * 100)  # ~100 frames/sec
    lfr_frames = (raw_frames - 7) // 6 + 1
    for t in TIERS:
        if lfr_frames <= t:
            return t
    return TIERS[-1]


def decode(logits, tokens):
    idx = logits.argmax(axis=-1)
    prev, ids = -1, []
    for i in idx:
        if i != prev: ids.append(i)
        prev = i
    ids = [i for i in ids if i != 0]
    return "".join(tokens[i] for i in ids).replace("▁", " ")


def load_tokens(path):
    tokens = {}
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            tokens[i] = line.strip().split()[0]
    return tokens


class VadNpuInfer:
    def __init__(self, om_path, vad_path, tokens_path):
        self.sess = InferSession(device_id=0, model_path=om_path, debug=False)
        self.tokens = load_tokens(tokens_path)
        self.prompt = np.array([0, 1, 2, 14], dtype=np.int32)  # lang_auto, with_itn

        # SileroVAD
        self.vad = ort.InferenceSession(vad_path, providers=["CPUExecutionProvider"])
        self.vad_h = np.zeros((2, 1, 64), dtype=np.float32)
        self.vad_c = np.zeros((2, 1, 64), dtype=np.float32)

    def vad_chunk(self, chunk):
        prob, self.vad_h, self.vad_c = self.vad.run(
            None,
            {"x": chunk[None], "h": self.vad_h, "c": self.vad_c}
        )
        return float(prob[0][0])

    def infer_segment(self, samples):
        tier = select_tier(samples)
        feats = compute_feat(samples, tier)
        t0 = time.perf_counter()
        logits = np.array(self.sess.infer(
            [feats[None], self.prompt],
            mode="dymdims",
            custom_sizes=100000000
        )[0][0])
        elapsed = time.perf_counter() - t0
        text = decode(logits, self.tokens)
        duration = len(samples) / SAMPLE_RATE
        return text, elapsed, duration, tier

    def process_file(self, wav_path, vad_threshold=0.5, min_silence=0.5):
        samples = load_audio(wav_path)
        speech_buf = []
        in_speech = False
        silence_frames = 0
        silence_limit = int(min_silence * SAMPLE_RATE / VAD_CHUNK)
        results = []

        for i in range(0, len(samples), VAD_CHUNK):
            chunk = samples[i:i+VAD_CHUNK]
            if len(chunk) < VAD_CHUNK:
                chunk = np.pad(chunk, (0, VAD_CHUNK - len(chunk)))
            prob = self.vad_chunk(chunk.astype(np.float32))

            if prob > vad_threshold:
                in_speech = True
                silence_frames = 0
                speech_buf.extend(chunk.tolist())
            elif in_speech:
                speech_buf.extend(chunk.tolist())
                silence_frames += 1
                if silence_frames >= silence_limit:
                    seg = np.array(speech_buf, dtype=np.float32)
                    text, elapsed, dur, tier = self.infer_segment(seg)
                    results.append({
                        "text": text, "elapsed": elapsed,
                        "duration": dur, "tier": tier,
                        "rtf": elapsed / dur if dur > 0 else 0
                    })
                    speech_buf = []
                    in_speech = False
                    silence_frames = 0

        # flush remaining
        if speech_buf:
            seg = np.array(speech_buf, dtype=np.float32)
            text, elapsed, dur, tier = self.infer_segment(seg)
            results.append({
                "text": text, "elapsed": elapsed,
                "duration": dur, "tier": tier,
                "rtf": elapsed / dur if dur > 0 else 0
            })

        return results


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--om",     required=True, help="dymdims om model path")
    parser.add_argument("--vad",    required=True, help="silero_vad.onnx path")
    parser.add_argument("--tokens", required=True, help="tokens.txt path")
    parser.add_argument("--wav",    required=True, help="input wav file")
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args()

    infer = VadNpuInfer(args.om, args.vad, args.tokens)
    results = infer.process_file(args.wav, vad_threshold=args.threshold)

    for i, r in enumerate(results):
        print(f"[seg {i}] tier={r['tier']}f  dur={r['duration']:.2f}s  "
              f"elapsed={r['elapsed']*1000:.1f}ms  RTF={r['rtf']:.3f}")
        print(f"         text: {r['text']}")


if __name__ == "__main__":
    main()
