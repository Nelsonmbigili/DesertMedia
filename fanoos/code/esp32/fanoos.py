# FANOOS lantern - ESP32 code: lights, distance sensing and radio. Set LANTERN_ID to 1, 2 or 3.

import time
import board
import busio
import digitalio
import pwmio
import neopixel
import wifi
import espnow


LANTERN_ID = 1

STRIP_BRIGHTNESS = 100
LED_BRIGHTNESS = 100
VOLUME = 50

LED3W_MAX = 0.7

STRIP_LEVEL = {"alone": 1.0, "pair": 1.0, "all": 1.0}
LED_LEVEL = {"alone": 1.0, "pair": 1.0, "all": 1.0}
VOLUME_LEVEL = {"alone": 1.0, "pair": 1.0, "all": 1.0}

STRIP_COLORS = {
    1: {"alone": (150, 45, 0, 0),  "pair": (255, 110, 0, 0),  "all": (255, 150, 30, 90)},
    2: {"alone": (0, 90, 70, 0),   "pair": (0, 220, 160, 0),  "all": (60, 255, 200, 90)},
    3: {"alone": (80, 0, 110, 0),  "pair": (190, 20, 255, 0), "all": (220, 110, 255, 90)},
}

LED_COLORS = {
    1: {"alone": (150, 45, 0),  "pair": (255, 110, 0),  "all": (255, 218, 70)},
    2: {"alone": (0, 90, 70),   "pair": (0, 220, 160),  "all": (150, 255, 240)},
    3: {"alone": (80, 0, 110),  "pair": (190, 20, 255), "all": (255, 178, 255)},
}

FILL_TIME = 1.2
EMPTY_TIME = 1.2
REVERSE = False

BLINK_PERIOD = {"alone": 0.8, "pair": 1.6, "all": 3.0}

NEAR_RSSI = -50
HYSTERESIS = 4
SMOOTHING = 0.3
PEER_TIMEOUT = 3.0

NUM_PIXELS = 23
PIXEL_ORDER = neopixel.GRBW
CHANNEL = 6

POWER_PIN = board.D10
NEOPIXEL_PIN = board.D5
RED_PIN = board.D11
GREEN_PIN = board.D12
BLUE_PIN = board.D13


MODES = ["alone", "pair", "all"]
COLORS = STRIP_COLORS[LANTERN_ID]
LED_RGB = LED_COLORS[LANTERN_ID]
W_AS_RGB = (1.0, 0.75, 0.45)

print("FANOOS lantern", LANTERN_ID)


power = digitalio.DigitalInOut(POWER_PIN)
power.direction = digitalio.Direction.OUTPUT
power.value = True
time.sleep(0.2)

pixels = neopixel.NeoPixel(NEOPIXEL_PIN, NUM_PIXELS, brightness=STRIP_BRIGHTNESS / 100,
                           auto_write=False, pixel_order=PIXEL_ORDER)
HAS_WHITE = len(PIXEL_ORDER) == 4

led_r = pwmio.PWMOut(RED_PIN, frequency=20000, duty_cycle=0)
led_g = pwmio.PWMOut(GREEN_PIN, frequency=20000, duty_cycle=0)
led_b = pwmio.PWMOut(BLUE_PIN, frequency=20000, duty_cycle=0)

uart = busio.UART(board.TX, board.RX, baudrate=9600, timeout=0)


wifi.radio.start_ap(" ", "", channel=CHANNEL, max_connections=0)
wifi.radio.stop_ap()
radio = espnow.ESPNow()
everyone = espnow.Peer(mac=b"\xff\xff\xff\xff\xff\xff", channel=CHANNEL)
radio.peers.append(everyone)


peers = {}
for pid in (1, 2, 3):
    if pid != LANTERN_ID:
        peers[pid] = {"rssi": -100.0, "seen": -100.0, "zone": "far", "phase": 0.0}

led_bright = LED_BRIGHTNESS / 100
strip_bright = STRIP_BRIGHTNESS / 100
volume = VOLUME
auto_mode = True
manual_index = 0
blackout = False
controller_seen = -100.0

mode = "alone"
phase = 0.0
chase = 0.0
leader = LANTERN_ID


battery_pct = -1
battery_mv = 0


def read_battery():
    global battery_pct, battery_mv
    try:
        i2c = board.I2C()
        tries = 0
        while not i2c.try_lock():
            tries += 1
            if tries > 200:
                return
        try:
            buf = bytearray(2)
            i2c.writeto_then_readfrom(0x36, b"\x04", buf)
            pct = buf[0] + buf[1] / 256
            i2c.writeto_then_readfrom(0x36, b"\x02", buf)
            battery_mv = int(((buf[0] << 8) | buf[1]) * 78.125 / 1000)
            battery_pct = int(min(100, max(0, pct)) + 0.5)
        finally:
            i2c.unlock()
    except Exception:
        battery_pct = -1
        battery_mv = 0


def read_radio(now):
    global led_bright, strip_bright, volume, auto_mode, manual_index, blackout
    global controller_seen, phase
    for _ in range(12):
        try:
            packet = radio.read()
        except Exception:
            return
        if not packet:
            return
        try:
            parts = bytes(packet.msg).decode().split(",")
            if parts[0] == "L":
                pid = int(parts[1])
                if pid not in peers:
                    continue
                p = peers[pid]
                if now - p["seen"] > PEER_TIMEOUT:
                    p["rssi"] = float(packet.rssi)
                else:
                    p["rssi"] += SMOOTHING * (packet.rssi - p["rssi"])
                p["seen"] = now
                p["phase"] = int(parts[3]) / 100
                if pid == leader and mode in ("pair", "all"):
                    phase = p["phase"]
            elif parts[0] == "C":
                led_bright = min(100, max(0, int(parts[1]))) / 100
                strip_bright = min(100, max(0, int(parts[2]))) / 100
                volume = min(100, max(0, int(parts[3])))
                auto_mode = parts[4] == "1"
                manual_index = int(parts[5]) % len(MODES)
                blackout = parts[6] == "1"
                controller_seen = now
        except (ValueError, IndexError, UnicodeError):
            pass


def send_status():
    rs = []
    for pid in (1, 2, 3):
        rs.append("0" if pid == LANTERN_ID else str(int(peers[pid]["rssi"])))
    mode_number = MODES.index(mode) if mode in MODES else 9
    msg = "L,%d,%d,%d,%s,%d,%d" % (LANTERN_ID, mode_number, int(phase * 99), ",".join(rs),
                                   battery_pct, battery_mv)
    try:
        radio.send(msg, everyone)
    except Exception:
        pass


def update_zones(now):
    for p in peers.values():
        if now - p["seen"] > PEER_TIMEOUT:
            p["rssi"] = -100.0
            p["zone"] = "far"
        elif p["zone"] == "near":
            if p["rssi"] < NEAR_RSSI - HYSTERESIS:
                p["zone"] = "far"
        elif p["rssi"] > NEAR_RSSI:
            p["zone"] = "near"


def choose_mode():
    global leader
    near = [pid for pid in peers if peers[pid]["zone"] == "near"]
    leader = min([LANTERN_ID] + near)
    if blackout:
        return "off"
    if not auto_mode:
        return MODES[manual_index]
    return MODES[min(len(near), 2)]


def pixel_color(c, level):
    r, g, b, w = c
    if HAS_WHITE:
        return (int(r * level), int(g * level), int(b * level), int(w * level))
    return (int(min(255, r + w * W_AS_RGB[0]) * level), int(min(255, g + w * W_AS_RGB[1]) * level),
            int(min(255, b + w * W_AS_RGB[2]) * level))


def set_led(rgb, on, level=1.0):
    if not on:
        led_r.duty_cycle = 0
        led_g.duty_cycle = 0
        led_b.duty_cycle = 0
        return
    k = 65535 * LED3W_MAX * led_bright * min(1.0, level) / 255
    led_r.duty_cycle = int(rgb[0] * k)
    led_g.duty_cycle = int(rgb[1] * k)
    led_b.duty_cycle = int(rgb[2] * k)


_last_strip_bright = -1

def draw():
    global _last_strip_bright
    color = COLORS[mode]
    strip_level = min(1.0, STRIP_LEVEL[mode])
    if strip_bright != _last_strip_bright:
        pixels.brightness = strip_bright
        _last_strip_bright = strip_bright
    t = chase * (FILL_TIME + EMPTY_TIME)
    if t < FILL_TIME:
        edge = NUM_PIXELS * t / FILL_TIME
        filling = True
    else:
        edge = NUM_PIXELS * (t - FILL_TIME) / EMPTY_TIME
        filling = False
    for i in range(NUM_PIXELS):
        level = min(1.0, max(0.0, edge - i))
        if not filling:
            level = 1.0 - level
        pixels[(NUM_PIXELS - 1 - i) if REVERSE else i] = pixel_color(color, level * strip_level)
    pixels.show()
    set_led(LED_RGB[mode], phase < 0.5, LED_LEVEL[mode])


def lights_off():
    set_led((0, 0, 0), False)
    pixels.fill((0, 0, 0, 0) if HAS_WHITE else (0, 0, 0))
    pixels.show()


def tell_audio():
    try:
        uart.write(("M:" + mode + "\n").encode())
        v = 0 if mode == "off" else int(min(100, volume * VOLUME_LEVEL[mode]))
        uart.write(("V:%d\n" % v).encode())
    except Exception:
        pass


for name in MODES:
    pixels.fill(pixel_color(COLORS[name], 0.5))
    pixels.show()
    set_led(LED_RGB[name], True)
    time.sleep(0.4)
lights_off()

last = time.monotonic()
next_status = 0.0
next_audio = 0.0
next_print = 0.0
next_battery = 0.0

while True:
    now = time.monotonic()
    dt = now - last
    last = now

    read_radio(now)
    update_zones(now)
    new_mode = choose_mode()
    if new_mode != mode:
        mode = new_mode
        next_audio = 0.0
        print("Mode:", mode)

    if mode == "off":
        lights_off()
    else:
        phase = (phase + dt / BLINK_PERIOD[mode]) % 1.0
        chase = (chase + dt / (FILL_TIME + EMPTY_TIME)) % 1.0
        draw()

    if now >= next_status:
        send_status()
        next_status = now + 0.2
    if now >= next_audio:
        tell_audio()
        next_audio = now + 1.0
    if now >= next_battery:
        read_battery()
        next_battery = now + 10.0
    if now >= next_print:
        next_print = now + 1.0
        others = "  ".join("L%d %d %s" % (pid, int(peers[pid]["rssi"]), peers[pid]["zone"])
                           for pid in sorted(peers))
        ctl = "ctl ok" if now - controller_seen < 3 else "no ctl"
        batt = ("batt %d%% %.2fV" % (battery_pct, battery_mv / 1000)) if battery_pct >= 0 else "batt ?"
        print("%s | %s | %s | %s" % (mode, others, ctl, batt))

    time.sleep(0.02)