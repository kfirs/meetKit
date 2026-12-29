---
license: cc-by-4.0
language:
  - he
  - en
pipeline_tag: text-to-speech
library_name: piper
tags:
  - piper
  - vits
  - onnx
  - hebrew
  - tts
---

# Piper Hebrew — noa (medium)

A [Piper](https://github.com/OHF-Voice/piper1-gpl) voice for Hebrew: **noa**, a natural female voice, plus an English
speaker (**ljspeech**) in the same model. Fast, CPU-friendly, standard Piper ONNX.

Type plain Hebrew — phonemes follow [renikud](https://renikud.github.io) (stressed IPA).

## Files

| File | |
|---|---|
| `he_IL-noa-medium.onnx` | Piper voice (ONNX, 22.05 kHz) |
| `he_IL-noa-medium.onnx.json` | Piper config (`phoneme_type: hebrew`, speakers) |
| `noa-ljspeech-step20322.pt` | PyTorch checkpoint (generator + discriminator) for further fine-tuning |

## Speakers

| Speaker | Id | Language |
|---|---|---|
| `noa` | 0 (default) | Hebrew |
| `ljspeech` | 1 | English |

## Usage

```sh
echo "הוא צפה בסרט וראה חיה שצפה במים." \
  | uvx --from piper-tts piper -m he_IL-noa-medium.onnx -f noa.wav
```

`phoneme_type` is `hebrew`: Piper converts plain Hebrew to stressed IPA with
[renikud](https://renikud.github.io), the phoneme convention this model is trained on.

## Training

- **Architecture** — Piper VITS, medium.
- **Init** — `en_US-ljspeech-medium` (trained from scratch on public-domain LJSpeech), converted to multi-speaker
  with the speaker conditioning zero-initialized.
- **Data**
  - **noa** — 24 h of Hebrew speech generated with [Chatterbox](https://github.com/resemble-ai/chatterbox),
    Knesset sentences, Whisper-filtered.
  - **ljspeech** — [LJSpeech](https://keithito.com/LJ-Speech-Dataset/) (public domain), ~24 h.
- **Steps** — 20,322 (best held-out mel L1 0.405).
- **Code** — [piper-tts-finetune](https://github.com/thewh1teagle/piper-tts-finetune).

## License

CC BY 4.0.
