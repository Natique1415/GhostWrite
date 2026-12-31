"""An original electric piano loop and synchronized UI sounds for the demo."""

import wave

import numpy as np

RATE = 48000


def soundtrack(path, duration, events):
    mix = np.zeros((round(RATE*duration), 2))
    rng = np.random.default_rng(1415)

    def place(at, sound, pan=0):
        start = int(at*RATE)
        section = mix[start:start+len(sound)]
        section += sound[:len(section), None] * np.sqrt([1-pan, 1+pan])

    def piano(at, note, gain, length, pan=0):
        t = np.arange(round(RATE*length))/RATE
        w = 2*np.pi*440 * 2**((note-69)/12)
        env = (1-np.exp(-t/.009))*np.exp(-3.2*t/length)*np.minimum(1, (length-t)/.18)
        phase = w*t + .42*np.sin(2.005*w*t)*np.exp(-8*t)
        tone = np.sin(phase) + .23*np.sin(.998*w*t) + .16*np.sin(2*w*t)*np.exp(-4*t)
        place(at, gain*tone*env, pan)

    # Dmaj9, F#m7, Bm9, Gmaj9. Leave space for typing in the second phrase.
    chords = [(38, 54, 61, 64, 69), (42, 57, 61, 64, 68),
              (35, 54, 57, 61, 62), (31, 55, 59, 62, 69)]
    melody = [(76, 73, 69), (71, 69, 68), (66, 69, 73), (71, 69, 66)]
    beat = (duration-2.65)/40
    for bar in range(11):
        index = bar % 4 if bar < 8 else (2, 3, 0)[bar-8]
        start = bar * 4*beat
        bass, *voicing = chords[index]
        piano(start, bass, .127, 3.05)
        for i, note in enumerate(voicing):
            piano(start+.038+i*.027, note, .052, 3.27, (i-1.5)*.32)
        if bar == 10:
            piano(start+.31, 74, .067, 2.72, .21)
            break
        piano(start+beat*2.54, bass+12, .055, 1.26)
        for i, note in enumerate(melody[index]):
            if (i+bar) % 5 == 0 or bar == 6:
                continue
            offset = (1.03, 1.77, 3.03)[i] if bar % 2 else (.57, 1.53, 3.52)[i]
            piano(start+beat*offset, note, .048, 1.64, .32*(-1)**i)
        if bar < 9:
            for i in (0, 2.56):
                t = np.arange(12000)/RATE
                place(start+i*beat, .082*np.sin(2*np.pi*(52*t-1.4*np.exp(-38*t)))*np.exp(-24*t))
    for delay, level in ((.107, .09), (.218, .072), (.344, .05)):
        n = int(delay*RATE)
        mix[n:] += level * mix[:-n, ::-1]

    for at, kind in events:
        if kind == "open":
            t = np.arange(15360)/RATE
            sweep = np.convolve(rng.normal(size=len(t)), np.ones(56)/56, "same")
            place(at-.13, sweep*.115*np.sin(np.pi*t/.32)**3)
        else:
            gain = {"click": .129, "tap": .042, "key": .09}[kind] * rng.uniform(.78, 1.12)
            for offset, factor in [(0, 1), (rng.uniform(.03, .055), .33)]:
                t = np.arange(3900)/RATE
                freq = rng.uniform(775, 1110) * (1.63 if kind == "click" else .65)
                noise = np.convolve(rng.normal(size=len(t)), np.ones(5)/5, "same")
                body = .63*np.sin(2*np.pi*freq*t) + .38*np.sin(2*np.pi*freq*.41*t)
                place(at+offset, (noise+body)*np.exp(-t*131)*gain*factor, rng.uniform(-.19, .19))

    mix[-RATE:] *= np.linspace(1, 0, RATE)[:, None]
    mix *= .79/np.max(np.abs(mix))
    with wave.open(str(path), "wb") as out:
        out.setparams((2, 2, RATE, 0, "NONE", ""))
        out.writeframes((mix*32767).astype("<i2").tobytes())
