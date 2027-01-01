"""Benchmark and verify Faster-Whisper latency & recognition across fr, ar, and ary.

Usage examples:
  python scripts/evaluate_whisper.py --audio fr=sample_fr.wav ar=sample_ar.wav ary=sample_ary.wav
  python scripts/evaluate_whisper.py --dir ./whisper_samples --model small
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from app.config import ROOT, Settings
from app.models import Language
from app.transcribe import FasterWhisperTranscriber, TranscribeError

DEFAULT_REFERENCES: dict[Language, tuple[str, ...]] = {
    'fr': (
        'Un adulte saigne abondamment du bras',
        'Il ne respire plus',
        'La personne s etouffe',
    ),
    'ar': (
        'شخص بالغ ينزف بشدة من الذراع',
        'المصاب لا يتنفس',
        'الشخص يختنق ولا يستطيع الكلام',
    ),
    'ary': (
        'واحد السيد كينزف بزاف من يدو',
        'ما كيتنفسش وما كيجاوبش',
        'كيختنق وما قادرش يهضر',
    ),
}


def parse_audio_args(items: list[str]) -> list[tuple[Language, Path]]:
    pairs: list[tuple[Language, Path]] = []
    for item in items:
        if '=' not in item:
            raise ValueError(f'Expected lang=path, got {item}')
        lang, raw_path = item.split('=', 1)
        if lang not in ('fr', 'ar', 'ary'):
            raise ValueError(f'Unsupported language code: {lang}')
        pairs.append((lang, Path(raw_path)))  # type: ignore[arg-type]
    return pairs


def discover_dir_samples(sample_dir: Path) -> list[tuple[Language, Path]]:
    pairs: list[tuple[Language, Path]] = []
    for lang in ('fr', 'ar', 'ary'):
        for path in sorted(sample_dir.glob(f'{lang}_*.*')):
            pairs.append((lang, path))  # type: ignore[arg-type]
        direct = sorted(sample_dir.glob(f'{lang}.*'))
        for path in direct:
            pairs.append((lang, path))  # type: ignore[arg-type]
    return pairs


async def evaluate(
    samples: list[tuple[Language, Path]],
    *,
    model: str,
    device: str,
    compute_type: str,
    model_dir: str,
) -> int:
    settings = Settings(
        transcriber='faster_whisper',
        whisper_model=model,
        whisper_device=device,
        whisper_compute_type=compute_type,
        whisper_model_dir=model_dir,
    )
    transcriber = FasterWhisperTranscriber(settings)

    t0 = time.perf_counter()
    await transcriber.warm_up()
    load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    print(json.dumps({'event': 'model_loaded', 'model': model, 'compute_type': compute_type, 'load_ms': load_ms}))

    failures = 0
    for lang, path in samples:
        started = time.perf_counter()
        try:
            with path.open('rb') as stream:
                audio = stream.read(settings.whisper_max_audio_bytes + 1)
            if len(audio) > settings.whisper_max_audio_bytes:
                raise TranscribeError('audio_too_large')
            out = await transcriber.transcribe(audio, lang)
            if not out.text.strip():
                raise TranscribeError('empty_audio')
            if len(out.text.strip()) > 500:
                raise TranscribeError('transcript_too_long')
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            rtf = (
                round(latency_ms / out.audio_duration_ms, 3)
                if out.audio_duration_ms and out.audio_duration_ms > 0
                else None
            )
            print(
                json.dumps(
                    {
                        'language': lang,
                        'file': path.name,
                        'latency_ms': latency_ms,
                        'audio_duration_ms': out.audio_duration_ms,
                        'rtf': rtf,
                        'text': out.text,
                    },
                    ensure_ascii=False,
                )
            )
        except TranscribeError as exc:
            failures += 1
            print(json.dumps({'language': lang, 'file': path.name, 'error': exc.code}))

    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description='Benchmark Faster-Whisper on fr/ar/ary audio.')
    parser.add_argument('--audio', nargs='*', default=[], help='Samples formatted as lang=path')
    parser.add_argument('--dir', type=Path, default=None, help='Directory with fr_* / ar_* / ary_* files')
    parser.add_argument('--prepare', action='store_true', help='Download and load the model only')
    parser.add_argument('--model', default=os.getenv('WHISPER_MODEL', 'small'))
    parser.add_argument('--device', default=os.getenv('WHISPER_DEVICE', 'cpu'))
    parser.add_argument('--compute-type', default=os.getenv('WHISPER_COMPUTE_TYPE', 'int8'))
    parser.add_argument('--model-dir', default=os.getenv(
        'WHISPER_MODEL_DIR', str(ROOT / 'data' / 'whisper')
    ))
    args = parser.parse_args()

    samples = parse_audio_args(args.audio)
    if args.dir is not None:
        samples.extend(discover_dir_samples(args.dir))
    if not samples and not args.prepare:
        print('No audio samples provided. Expected phrases for recording:')
        print(json.dumps(DEFAULT_REFERENCES, ensure_ascii=False, indent=2))
        return 0
    return asyncio.run(
        evaluate(
            samples,
            model=args.model,
            device=args.device,
            compute_type=args.compute_type,
            model_dir=args.model_dir,
        )
    )


if __name__ == '__main__':
    raise SystemExit(main())
