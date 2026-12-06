import math
import struct
import wave
from io import BytesIO
from pathlib import Path


def play_transition_sound():
    """Play two descending bass hits for the title transition."""
    import pygame

    rate = 22050
    samples = [0.0] * round(rate * 0.57)
    hits = (
        (0.00, 0.23, 76, 0.48, 12),
        (0.15, 0.42, 52, 0.90, 6),
    )
    for start, duration, bass, gain, decay in hits:
        phase = 0.0
        first_sample = round(rate * start)
        length = min(round(rate * duration), len(samples) - first_sample)
        for index in range(length):
            time = index / rate
            phase += math.tau * (bass + 78 * math.exp(-time * 28)) / rate
            attack = min(1, time / 0.014)
            release = min(1, (duration - time) / 0.10)
            envelope = gain * attack * release * math.exp(-time * decay)
            tone = math.sin(phase) + 0.35 * math.sin(2 * phase) + 0.08 * math.sin(3 * phase)
            samples[first_sample + index] += envelope * tone

    audio = BytesIO()
    with wave.open(audio, 'wb') as stream:
        stream.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        stream.writeframes(b''.join(struct.pack('<h', round(18000 * sample)) for sample in samples))
    audio.seek(0)
    try:
        pygame.mixer.init()
        pygame.mixer.Sound(file=audio).play()
    except pygame.error:
        # The title can still advance if the audio device is unavailable.
        pass


def create_demo(path):
    """Generate an original 20-second, 120 BPM click track without downloads."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rate = 22050
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        samples = bytearray()
        for i in range(rate * 20):
            t = i / rate
            phase = t % 0.5
            frequency = 880 if int(t * 2) % 4 == 0 else 660
            value = int(10000 * math.exp(-phase * 60) * math.sin(2 * math.pi * frequency * t))
            samples.extend(struct.pack("<h", value))
        stream.writeframes(samples)


class AudioManager:
    def __init__(self, path):
        import pygame
        self.pygame = pygame
        pygame.mixer.init()
        pygame.mixer.music.load(str(path))

    def play(self):
        self.pygame.mixer.music.play()

    def busy(self):
        return self.pygame.mixer.music.get_busy()

    def stop(self):
        self.pygame.mixer.music.stop()

    def close(self):
        self.stop()
        self.pygame.mixer.quit()
