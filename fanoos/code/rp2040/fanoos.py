# FANOOS lantern - RP2040 code: plays the sound for each state (alone, pair, all).

import math
import os
import time
import array
import board
import busio
import digitalio
import audiobusio
import audiocore
import audiomixer
import neopixel_write

print("FANOOS audio v11")

MAX_VOLUME = 1.0
START_VOLUME = 100
SAMPLE_RATE = 22050
FADE_TIME = 0.8
STARTUP_BEEP = True
BEEP_TIME = 0.4
BEEP_VOLUME = 0.5
BEEP_PITCH = 880
MISSING_FILE_TONE = False

TONES = {"alone": 294, "pair": 370, "all": 440}
MODE_NAMES = ("alone", "pair", "all", "off")

external_power = digitalio.DigitalInOut(board.EXTERNAL_POWER)
external_power.direction = digitalio.Direction.OUTPUT
external_power.value = True
time.sleep(0.2)

audio = audiobusio.I2SOut(board.I2S_BIT_CLOCK, board.I2S_WORD_SELECT, board.I2S_DATA)
mixer = audiomixer.Mixer(voice_count=2, sample_rate=SAMPLE_RATE, channel_count=1,
                         bits_per_sample=16, samples_signed=True)
audio.play(mixer)
volume = START_VOLUME
mixer.voice[0].level = 0.0
mixer.voice[1].level = 0.0
active = -1
sounding = None
files = [None, None]

uart = busio.UART(board.TX, board.RX, baudrate=9600, timeout=0)

status_pin = digitalio.DigitalInOut(board.NEOPIXEL)
status_pin.direction = digitalio.Direction.OUTPUT
BLUE = bytearray([0, 0, 40])
GREEN = bytearray([40, 0, 0])
RED = bytearray([0, 40, 0])
DARK = bytearray([0, 0, 0])
status_color = BLUE
_blink_on = False
_blink_at = 0


def blink_status():
    global _blink_on, _blink_at
    now = time.monotonic()
    if now - _blink_at >= 0.4:
        _blink_at = now
        _blink_on = not _blink_on
        neopixel_write.neopixel_write(status_pin, status_color if _blink_on else DARK)


def make_tone(freq):
    length = max(2, SAMPLE_RATE // freq)
    wave = array.array("h", [0] * length)
    for i in range(length):
        wave[i] = int(math.sin(2 * math.pi * i / length) * 12000)
    return audiocore.RawSample(wave, sample_rate=SAMPLE_RATE)


def stop_voice(i):
    mixer.voice[i].stop()
    if files[i]:
        files[i].close()
        files[i] = None


def open_sound(mode):
    path = "/sounds/" + mode + ".wav"
    try:
        os.stat(path)
        f = open(path, "rb")
        try:
            return audiocore.WaveFile(f), f
        except Exception as err:
            f.close()
            print("WAV not usable (needs mono 16-bit", SAMPLE_RATE, "Hz):", path, err)
    except OSError:
        print("No file", path)
    if MISSING_FILE_TONE and TONES.get(mode):
        return make_tone(TONES[mode]), None
    return None, None


def play_mode(mode):
    global active, sounding
    if mode == "off":
        active = -1
        sounding = None
        print("Silent")
        return
    if mode == sounding:
        return
    sample, f = open_sound(mode)
    if sample is None:
        print("Keeping the current sound")
        return
    new = 1 if active == 0 else 0
    stop_voice(new)
    files[new] = f
    mixer.voice[new].level = 0.0
    try:
        mixer.voice[new].play(sample, loop=True)
    except Exception as err:
        print("Could not play", mode, err)
        stop_voice(new)
        return
    active = new
    sounding = mode
    print("Playing", mode)


_fade_at = time.monotonic()

def update_levels():
    global _fade_at
    now = time.monotonic()
    step = 1.0 if FADE_TIME <= 0 else (now - _fade_at) / FADE_TIME
    _fade_at = now
    full = MAX_VOLUME * volume / 100
    for i in (0, 1):
        v = mixer.voice[i]
        target = full if i == active else 0.0
        if v.level < target:
            v.level = min(target, v.level + step * MAX_VOLUME)
        elif v.level > target:
            v.level = max(target, v.level - step * MAX_VOLUME)
        if i != active and v.level <= 0.0 and v.playing:
            stop_voice(i)


neopixel_write.neopixel_write(status_pin, bytearray([40, 40, 40]))
if STARTUP_BEEP:
    mixer.voice[0].level = BEEP_VOLUME
    mixer.voice[0].play(make_tone(BEEP_PITCH), loop=True)
    print("Start-up beep")
    time.sleep(BEEP_TIME)
    mixer.voice[0].stop()
    mixer.voice[0].level = 0.0
time.sleep(0.3)

KNOWN = set(MODE_NAMES)


def clean(data):
    return bytes([b for b in data if b == 10 or 32 <= b < 127])


def handle(line):
    global current, volume, status_color
    i = line.rfind(b"M:")
    j = line.rfind(b"V:")
    if i >= 0 and i > j:
        mode = line[i + 2:].decode().strip()
        if mode in KNOWN and mode != current:
            current = mode
            print("got mode:", mode)
            play_mode(mode)
    elif j >= 0:
        try:
            v = int(line[j + 2:].decode().strip())
        except ValueError:
            return
        if 0 <= v <= 100 and v != volume:
            volume = v
            print("volume:", volume)
    else:
        return
    status_color = GREEN if (active >= 0 and volume > 0) else RED


current = None
buffer = b""

while True:
    try:
        data = uart.read(64)
        if data:
            buffer += clean(data)
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                handle(line)
            if len(buffer) > 120:
                buffer = buffer[-40:]
        update_levels()
        blink_status()
    except Exception as err:
        print("loop error:", err)
        buffer = b""
    time.sleep(0.01)