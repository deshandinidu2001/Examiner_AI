# Voice tutor latency and accuracy

Install the optional `.[voice]` dependencies in the API environment and put a
multilingual faster-whisper CTranslate2 model at `models/whisper`. Set
`VOICE_ENABLED=true` and restart the API. `VOICE_WHISPER_MODEL` can point to another
local model directory. The stock web build connects to the loopback API on port
8000. For hosting, set `NEXT_PUBLIC_VOICE_WS_URL` at web build time and allow the
web origin in `API_CORS_ORIGINS`. The microphone requires HTTPS or localhost.
[Silero VAD](https://github.com/snakers4/silero-vad) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper)

The browser streams 16 kHz mono PCM via WebSocket. Silero stops each utterance
after about 576 ms of silence, then faster-whisper sends the transcript. Ollama
streams structured output to the API. The API checks the citations and groundedness
before releasing text chunks. A new utterance cancels delivery and browser
speech synthesis for the previous answer. A native inference call already in
progress can finish in its worker thread. Its result is discarded when interrupted.

Browser speech synthesis implements the `VoiceOutput` interface. It only selects
an installed voice matching the interface language. Sinhala voice availability
depends on the browser and OS. The text and citations remain visible if the
device lacks a Sinhala voice.

| Stage | Measurement | p50 | p95 |
| --- | --- | --- | --- |
| Capture and VAD | `voice.utterance`, speech start to end | TBD | TBD |
| STT | `voice.stt`, final utterance transcription | TBD | TBD |
| Study answer | `voice.answer`, retrieval and groundedness included | TBD | TBD |
| First text | `voice.first_delta`, end of speech to first answer chunk | TBD | TBD |
| Browser TTS queue | `examiner.voice.tts_queue`, enqueue to playback start | TBD | TBD |

Use `scripts/report_latency.py` on API logs and inspect browser Performance
entries for TTS queue timings. Record device, model, language and run count with
each measurement. The offline fixture exercises routing and text delivery.

Put labelled clips and an UTF-8 CSV with columns `clip,language,reference` under
ignored `data/voice/`. Run `python -m scripts.voice_wer data/voice/manifest.csv`.
The report gives clip and reference word counts and aggregate word error rate
after NFC, case folding and punctuation removal. Sinhala and English WER
remain TBD until the supplied clips are available. Keep audio and transcripts local.
