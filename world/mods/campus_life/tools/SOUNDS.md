# Campus life soundscape

Three original, synthesized assets; no microphone recording, panorama audio,
sample libraries, or existing game sound assets. Compressed total 84,665 bytes.
To regenerate from this directory's parent with Python 3 and FFmpeg with
libvorbis (tested FFmpeg 7.1.6), run:

    python3 tools/build_soundscape.py sounds
    lua tools/test_soundscape.lua

The 24 s wind/leaf loop joins at a periodic source boundary. The encoder's
random Ogg serial is normalized and the corresponding checksums rebuilt, so
two runs with the same toolchain produced byte-identical, decodable output.
The loop is per connected player and active only within the authored corridor
predicate and under predicted daylight exposure (a cover check even at night).
A fade on exit and short reentry holdoff avoid duplicating the loop at boundaries.
It uses ordinary engine sound settings, not a separate app volume. The short,
invented bird phrases are optional positional cues for the nature module; no
free-running bird audio is added by the wind module.
