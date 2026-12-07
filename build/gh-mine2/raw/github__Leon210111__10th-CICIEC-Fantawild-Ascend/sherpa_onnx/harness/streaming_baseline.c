// harness/streaming_baseline.c
// CPU streaming zipformer transducer baseline using sherpa-onnx C API
// Build:
//   gcc streaming_baseline.c \
//     -I../demo/sherpa-onnx-lib/sherpa-onnx/c-api \
//     -L../demo/sherpa-onnx-lib/build/lib \
//     -L../demo/sherpa-onnx-lib/build/_deps/onnxruntime-src/lib \
//     -lsherpa-onnx-c-api -lonnxruntime \
//     -Wl,-rpath,'$ORIGIN/../demo/sherpa-onnx-lib/build/lib' \
//     -Wl,-rpath,'$ORIGIN/../demo/sherpa-onnx-lib/build/_deps/onnxruntime-src/lib' \
//     -o streaming_baseline
// Run:
//   ./streaming_baseline

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "sherpa-onnx/c-api/c-api.h"

#define MODEL_DIR "../sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23"
#define WAV_FILE  "../ascend-npu-sensevoicce/sherpa-onnx-scripts-sense-voice/ascend-npu/zh.wav"
#define CHUNK_SIZE 3200  // 0.2s at 16kHz

int main() {
    const SherpaOnnxWave *wave = SherpaOnnxReadWave(WAV_FILE);
    if (!wave) { fprintf(stderr, "Failed to read wav\n"); return 1; }

    SherpaOnnxOnlineTransducerModelConfig transducer;
    memset(&transducer, 0, sizeof(transducer));
    transducer.encoder = MODEL_DIR "/encoder-epoch-99-avg-1.int8.onnx";
    transducer.decoder = MODEL_DIR "/decoder-epoch-99-avg-1.int8.onnx";
    transducer.joiner  = MODEL_DIR "/joiner-epoch-99-avg-1.int8.onnx";

    SherpaOnnxOnlineModelConfig model_cfg;
    memset(&model_cfg, 0, sizeof(model_cfg));
    model_cfg.transducer  = transducer;
    model_cfg.tokens      = MODEL_DIR "/tokens.txt";
    model_cfg.num_threads = 2;
    model_cfg.provider    = "cpu";

    SherpaOnnxOnlineRecognizerConfig cfg;
    memset(&cfg, 0, sizeof(cfg));
    cfg.model_config     = model_cfg;
    cfg.decoding_method  = "greedy_search";
    cfg.enable_endpoint  = 1;

    const SherpaOnnxOnlineRecognizer *recognizer = SherpaOnnxCreateOnlineRecognizer(&cfg);
    if (!recognizer) { fprintf(stderr, "Failed to create recognizer\n"); return 1; }

    const SherpaOnnxOnlineStream *stream = SherpaOnnxCreateOnlineStream(recognizer);

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);

    int k = 0;
    while (k < wave->num_samples) {
        int end = k + CHUNK_SIZE < wave->num_samples ? k + CHUNK_SIZE : wave->num_samples;
        SherpaOnnxOnlineStreamAcceptWaveform(stream, wave->sample_rate, wave->samples + k, end - k);
        while (SherpaOnnxIsOnlineStreamReady(recognizer, stream))
            SherpaOnnxDecodeOnlineStream(recognizer, stream);
        if (SherpaOnnxOnlineStreamIsEndpoint(recognizer, stream))
            SherpaOnnxOnlineStreamReset(recognizer, stream);
        k = end;
    }

    float tail[4800] = {0};
    SherpaOnnxOnlineStreamAcceptWaveform(stream, wave->sample_rate, tail, 4800);
    SherpaOnnxOnlineStreamInputFinished(stream);
    while (SherpaOnnxIsOnlineStreamReady(recognizer, stream))
        SherpaOnnxDecodeOnlineStream(recognizer, stream);

    clock_gettime(CLOCK_MONOTONIC, &t1);

    const SherpaOnnxOnlineRecognizerResult *r = SherpaOnnxGetOnlineStreamResult(recognizer, stream);
    double elapsed = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
    double duration = (double)wave->num_samples / wave->sample_rate;

    printf("text: %s\n", r->text);
    printf("elapsed: %.3f s, audio: %.3f s, RTF: %.3f\n", elapsed, duration, elapsed / duration);

    SherpaOnnxDestroyOnlineRecognizerResult(r);
    SherpaOnnxDestroyOnlineStream(stream);
    SherpaOnnxDestroyOnlineRecognizer(recognizer);
    SherpaOnnxFreeWave(wave);
    return 0;
}
