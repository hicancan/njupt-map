#!/usr/bin/env python3
"""Original mono ambience; all samples come from deterministic synthesis."""
from array import array
import argparse
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import wave
import zlib

RATE = 22050
TAU = math.tau


def noise(rng, n, hz, cyclic=True):
    k = max(2, round(n * hz / RATE))
    nodes = [rng.uniform(-1, 1) for _ in range(k + (not cyclic))]
    for i in range(n):
        p, u = divmod(i * k, n)
        t = u / n
        t = t * t * (3 - 2 * t)
        yield nodes[p] + (nodes[(p + 1) % len(nodes)] - nodes[p]) * t


def breeze():
    """Periodic coherent-air and finer leaf textures; no abrupt splice."""
    rng = random.Random(740892)
    n = 24 * RATE
    texture = [
        noise(rng, n, hz)
        for hz in (57, 191, 420, 970, 1900)
    ]
    gust, rustle = noise(rng, n, 0.15), noise(rng, n, 0.62)
    for (a, b, c, d, e), g, r in zip(zip(*texture), gust, rustle):
        air = (0.028*a + 0.049*b + 0.047*c + 0.019*d + 0.006*e)
        yield air * (0.77 + 0.30*g) + (0.014*d + 0.009*e) * (r + 1) ** 2


def chirp(pulses, seed):
    """A quiet invented small-bird phrase, not sampled from an animal or recording."""
    n = RATE
    result = [0.0] * n
    rng = random.Random(seed)
    for onset, duration, start, end, amplitude in pulses:
        count, first = round(duration * RATE), round(onset * RATE)
        phase = rng.uniform(0, TAU)
        for j in range(count):
            u = j / max(1, count - 1)
            instant_hz = start + (end - start) * u + 220 * math.sin(math.pi * u)
            phase += TAU * instant_hz / RATE
            env = math.sin(math.pi * u) ** 2
            result[first + j] += amplitude * env * (
                math.sin(phase) + 0.16 * math.sin(2*phase) + 0.035 * math.sin(3*phase)
            )
    return result


def normalize_ogg(dest):
    """Canonicalize libavformat's random logical-stream serial and page CRCs."""
    raw = bytearray(dest.read_bytes())
    # Ogg uses a nonreflected CRC with initial value zero.
    table = []
    for i in range(256):
        state = i << 24
        for _ in range(8):
            state = ((state << 1) ^ (0x04C11DB7 if state & 0x80000000 else 0)) & 0xFFFFFFFF
        table.append(state)
    serial = zlib.crc32(dest.name.encode()).to_bytes(4, 'little')
    offset = 0
    while offset < len(raw):
        assert raw[offset:offset+5] == b'OggS\0'
        count = raw[offset+26]
        end = offset + 27 + count + sum(raw[offset+27:offset+27+count])
        assert end <= len(raw)
        raw[offset+14:offset+18] = serial
        raw[offset+22:offset+26] = b'\0' * 4
        crc = 0
        for byte in raw[offset:end]:
            crc = ((crc << 8) & 0xFFFFFFFF) ^ table[(crc >> 24) ^ byte]
        raw[offset+22:offset+26] = crc.to_bytes(4, 'little')
        offset = end
    dest.write_bytes(raw)

def encode(dest, values, quality):
    values = tuple(values)
    peak = max(map(abs, values))
    rms = math.sqrt(sum(v*v for v in values)/len(values))
    assert peak < 0.5 and len(values) > 0
    samples = array('h', (round(32767 * v) for v in values))
    if sys.byteorder != 'little':
        samples.byteswap()
    with tempfile.TemporaryDirectory() as stage:
        wav = Path(stage) / 'source.wav'
        with wave.open(str(wav), 'wb') as file:
            file.setparams((1, 2, RATE, len(samples), 'NONE', 'not compressed'))
            file.writeframes(samples.tobytes())
        subprocess.run([
            'ffmpeg', '-v', 'error', '-nostdin', '-y', '-fflags', '+bitexact',
            '-i', str(wav), '-map_metadata', '-1', '-c:a', 'libvorbis',
            '-flags:a', '+bitexact', '-q:a', str(quality), str(dest)
        ], check=True)
    normalize_ogg(dest)
    print(f'{dest.name}: {len(values)/RATE:.2f}s {dest.stat().st_size} B '
          f'peak {20*math.log10(peak):.1f} dBFS RMS {20*math.log10(rms):.1f} dBFS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    opt = parser.parse_args()
    opt.destination.mkdir(parents=True, exist_ok=True)
    assets = {
        'campus_life_breeze.ogg': (breeze(), 1.7),
        'campus_life_bird_a.ogg': (chirp([
            (0.09, .12, 2520, 3330, .12), (.27, .16, 3200, 2480, .094),
        ], 117), 2.0),
        'campus_life_bird_b.ogg': (chirp([
            (0.10, .095, 2300, 2760, .090), (.22, .11, 2650, 3180, .077),
            (.39, .16, 3100, 2560, .048),
        ], 241), 2.0),
    }
    for name, (signal, quality) in assets.items():
        encode(opt.destination / name, signal, quality)


if __name__ == '__main__':
    main()
