"""Word-aligned narration takes (Cartesia SSE): complete audio plus word timings, or nothing."""
from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import wave
import unicodedata
from pathlib import Path


def normalized(word: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFC', word.casefold()) if c.isalnum() or unicodedata.category(c).startswith('M'))


def align_words(text: str, timestamps: dict, seconds: float) -> list[dict]:
    """Map provider token boundaries back to the approved spelling/punctuation."""
    supplied = timestamps.get('words', [])
    starts, ends = timestamps.get('start', []), timestamps.get('end', [])
    expected = text.split()
    if not supplied or len(supplied) != len(starts) or len(starts) != len(ends):
        raise ValueError('Narration is missing complete word timestamps.')
    if ''.join(map(normalized, supplied)) != ''.join(map(normalized, expected)):
        raise ValueError('Narration timestamps do not cover the approved script exactly.')
    spans, offset, previous = [], 0, -1.0
    for word, begin, end in zip(supplied, starts, ends):
        begin, end = float(begin), float(end)
        if not all(map(math.isfinite, [begin, end])) or not 0 <= begin <= end <= seconds + 0.1 or begin < previous:
            raise ValueError('Narration word timestamps are invalid or out of order.')
        width = len(normalized(word))
        if width:
            spans.append((offset, offset + width, begin, end))
            offset += width
        previous = begin
    aligned, offset = [], 0
    for word in expected:
        width = len(normalized(word))
        if not width:
            # A bare "&" or dash is voiced as part of the line; it lands with the next spoken word.
            following = next((s for s in spans if s[0] >= offset), spans[-1] if spans else None)
            if following:
                aligned.append({'word': word, 'start': following[2], 'end': following[2]})
                continue
        hits = [s for s in spans if s[0] < offset + width and s[1] > offset]
        if not hits:
            raise ValueError('Narration contains an unaligned token.')
        aligned.append({'word': word, 'start': hits[0][2], 'end': hits[-1][3]})
        offset += width
    return aligned


def save_sse_take(response_text: str, text: str, path: Path) -> None:
    """Buffer one complete SSE response; save only complete PCM + matching timestamps."""
    pcm = bytearray()
    timestamps = {'words': [], 'start': [], 'end': []}
    done = False
    for event in re.split(r'\r?\n\r?\n', response_text.strip()):
        data = '\n'.join(line[5:].lstrip() for line in event.splitlines() if line.startswith('data:'))
        if not data:
            continue
        message = json.loads(data)
        kind = message.get('type')
        if kind == 'error' or message.get('status_code', 200) >= 400:
            raise ValueError('Narration provider returned an incomplete take.')
        if kind == 'chunk':
            pcm.extend(base64.b64decode(message['data'], validate=True))
        elif kind == 'timestamps':
            timing = message.get('word_timestamps', {})
            for key in timestamps:
                timestamps[key].extend(timing.get(key, []))
        elif kind == 'done':
            done = True
    if not done:
        raise ValueError('Narration audio stream is incomplete.')
    save_pcm_take(bytes(pcm), timestamps, text, path, 'cartesia_word_timestamps')


def save_elevenlabs_take(data: dict, text: str, path: Path) -> None:
    """One ElevenLabs `with-timestamps` response (pcm_44100): the audio and its character timings, grouped into words."""
    try:
        pcm = base64.b64decode(data["audio_base64"], validate=True)
        align = data.get("alignment") or {}
        chars, starts, ends = align["characters"], align["character_start_times_seconds"], align["character_end_times_seconds"]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Narration provider returned an incomplete take.") from exc
    timestamps = {"words": [], "start": [], "end": []}
    word, first, last = "", None, None
    for ch, a, b in zip(chars, starts, ends):
        if ch.isspace():
            if word:
                timestamps["words"].append(word); timestamps["start"].append(first); timestamps["end"].append(last)
            word, first, last = "", None, None
            continue
        word += ch
        first = a if first is None else first
        last = b
    if word:
        timestamps["words"].append(word); timestamps["start"].append(first); timestamps["end"].append(last)
    save_pcm_take(pcm, timestamps, text, path, "elevenlabs_word_timestamps")


TIMING_SOURCES = ("cartesia_word_timestamps", "elevenlabs_word_timestamps")


def save_pcm_take(pcm: bytes, timestamps: dict, text: str, path: Path, source: str, rate: int = 44100) -> None:
    """Save a complete mono 16-bit take and its word timings; nothing partial reaches the film."""
    if len(pcm) < rate * 2 * 0.3 or len(pcm) % 2:
        raise ValueError('Narration audio stream is incomplete.')
    words = align_words(text, timestamps, len(pcm) / (rate * 2))
    temporary = path.with_suffix('.pending.wav')
    with wave.open(str(temporary), 'wb') as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(rate)
        wav.writeframes(pcm)
    metadata = {'source': source, 'transcript': text, 'words': words,
                'audio_sha256': hashlib.sha256(temporary.read_bytes()).hexdigest()}
    temporary.replace(path)
    sidecar = path.with_suffix('.timing.json')
    pending = sidecar.with_suffix('.pending.json')
    pending.write_text(json.dumps(metadata, indent=2))
    pending.replace(sidecar)


def load_timing(path: Path, text: str) -> tuple[list[dict], float]:
    metadata = json.loads(path.with_suffix('.timing.json').read_text())
    if metadata.get('source') not in TIMING_SOURCES or metadata.get('transcript') != text or metadata.get('audio_sha256') != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError('Cached narration timing belongs to a different audio take.')
    with wave.open(str(path), 'rb') as wav:
        seconds = wav.getnframes() / wav.getframerate()
    timing = metadata['words']
    validated = align_words(text, {'words': [w['word'] for w in timing], 'start': [w['start'] for w in timing], 'end': [w['end'] for w in timing]}, seconds)
    return validated, seconds


def shift_words(words: list[dict], offset: float) -> list[dict]:
    return [{**word, "start": word["start"] + offset, "end": word["end"] + offset} for word in words]
