# FANOOS controller - reads the dials and buttons, shows lantern status, sends settings to the lanterns.

import time
import struct
import board
import microcontroller
import analogio
import digitalio
import displayio
import terminalio
import vectorio
import wifi
import espnow
from adafruit_display_text import label

CHANNEL = 6

LED_DIAL_PIN = board.A1
STRIP_DIAL_PIN = board.A2
VOLUME_DIAL_PIN = board.A3
MODE_BUTTON_PIN = board.D5

DIAL_MIN = 1500
DIAL_MAX = 60000
RESET_CALIBRATION = False

LANTERN_TIMEOUT = 3.0
LOW_BATTERY = 15

SCREEN_ROTATION = 180

PRINT_STATE = True
PRINT_MESSAGES = True

NEAR_RSSI = -50
MID_RSSI = -65

MODES = ["alone", "pair", "all"]

print("FANOOS controller")


dials = [analogio.AnalogIn(LED_DIAL_PIN), analogio.AnalogIn(STRIP_DIAL_PIN),
         analogio.AnalogIn(VOLUME_DIAL_PIN)]
dial_smooth = [None, None, None]
dial_raw = [0, 0, 0]
dial_last = [None, None, None]
dial_hold = [None, None, None]

DROP_FROM = 90
DROP_SIZE = 25

CAL_TAG = b"FN1"
cal = [[DIAL_MIN, DIAL_MAX] for _ in range(3)]


def load_calibration():
    try:
        if RESET_CALIBRATION:
            microcontroller.nvm[0:3] = b"\x00\x00\x00"
            print("Saved calibration erased")
            return
        data = bytes(microcontroller.nvm[0:15])
        tag, a0, a1, b0, b1, c0, c1 = struct.unpack("<3s6H", data)
        if tag == CAL_TAG:
            for i, (lo, hi) in enumerate(((a0, a1), (b0, b1), (c0, c1))):
                if hi - lo > 2000:
                    cal[i] = [lo, hi]
            print("Loaded dial calibration:", cal)
        else:
            print("No saved calibration; using DIAL_MIN / DIAL_MAX")
    except Exception as err:
        print("Could not read calibration:", err)


def save_calibration():
    try:
        microcontroller.nvm[0:15] = struct.pack("<3s6H", CAL_TAG, cal[0][0], cal[0][1],
                                                cal[1][0], cal[1][1], cal[2][0], cal[2][1])
        return True
    except Exception as err:
        print("Could not save calibration:", err)
        return False


load_calibration()


def read_raw(i):
    try:
        dial_raw[i] = dials[i].value
    except Exception:
        pass
    return dial_raw[i]


def read_dial(i):
    raw = read_raw(i)
    pct = (raw - cal[i][0]) * 100 / (cal[i][1] - cal[i][0])
    pct = min(100.0, max(0.0, pct))
    last = dial_last[i]
    if dial_hold[i] is not None:
        held, landing = dial_hold[i]
        if pct >= held - 15 or abs(pct - landing) > 15:
            dial_hold[i] = None
        else:
            pct = held
    elif last is not None and last >= DROP_FROM and last - pct > DROP_SIZE:
        dial_hold[i] = (last, pct)
        pct = last
    dial_last[i] = pct
    if dial_smooth[i] is None:
        dial_smooth[i] = pct
    else:
        dial_smooth[i] += 0.3 * (pct - dial_smooth[i])
    return int(dial_smooth[i] + 0.5)


def make_input(pin):
    d = digitalio.DigitalInOut(pin)
    d.direction = digitalio.Direction.INPUT
    d.pull = digitalio.Pull.UP
    return d


class Button:
    def __init__(self, pin):
        self.io = make_input(pin)
        self.down = False
        self.changed = 0.0

    def pressed(self, now):
        state = not self.io.value
        if state != self.down and now - self.changed > 0.05:
            self.down = state
            self.changed = now
            return state
        return False


class BoardButton:
    def __init__(self, pin, pressed_level):
        self.io = digitalio.DigitalInOut(pin)
        self.io.direction = digitalio.Direction.INPUT
        self.io.pull = digitalio.Pull.UP if pressed_level is False else digitalio.Pull.DOWN
        self.level = pressed_level
        self.down = False
        self.changed = 0.0

    def pressed(self, now):
        state = self.io.value == self.level
        if state != self.down and now - self.changed > 0.05:
            self.down = state
            self.changed = now
            return state
        return False


page_button = BoardButton(board.D0, False)
auto_button = BoardButton(board.D1, True)
blackout_button = BoardButton(board.D2, True)

class LatchButton:
    def __init__(self, pin):
        self.io = make_input(pin)
        self.state = self.io.value
        self.changed = 0.0

    def stepped(self, now):
        v = self.io.value
        if v != self.state and now - self.changed > 0.08:
            self.state = v
            self.changed = now
            return True
        return False


mode_button = LatchButton(MODE_BUTTON_PIN)


display = board.DISPLAY
display.rotation = SCREEN_ROTATION

WHITE, BLACK, GREY = 0xFFFFFF, 0x000000, 0x555555
LANTERN_COLORS = {1: 0xFFA020, 2: 0x20E0B0, 3: 0xC878FF}
ZONE_COLORS = {"near": 0xFFE9B0, "mid": 0xFFC400, "far": 0x7FB2FF}

screen = displayio.Group()


def solid(color, x, y, w, h):
    pal = displayio.Palette(1)
    pal[0] = color
    r = vectorio.Rectangle(pixel_shader=pal, width=w, height=h, x=x, y=y)
    screen.append(r)
    return r, pal


def big_text(x, y, color=WHITE, scale=2):
    t = label.Label(terminalio.FONT, text=" ", color=color, scale=scale, x=x, y=y)
    screen.append(t)
    return t


header_bar, header_pal = solid(0x1E6B3C, 0, 0, 240, 26)
header = big_text(6, 12)
rows = [big_text(6, 40 + 26 * i) for i in range(3)]

bars = []
for i, name in enumerate(("LED", "STRIP", "VOL")):
    x = 4 + 80 * i
    caption = big_text(x, 113, color=0xCCCCCC, scale=1)
    solid(0x333333, x, 122, 72, 9)
    fill, _ = solid(0xFFB040, x, 122, 72, 9)
    bars.append((name, caption, fill))

display.root_group = screen

page = 0
PAGES = 3
RED = 0xFF4040


def put(lbl, txt, color=None):
    if lbl.text != txt:
        lbl.text = txt
    if color is not None and lbl.color != color:
        lbl.color = color


def zone_of(rssi):
    return "near" if rssi > NEAR_RSSI else ("mid" if rssi > MID_RSSI else "far")


wifi.radio.start_ap(" ", "", channel=CHANNEL, max_connections=0)
wifi.radio.stop_ap()
radio = espnow.ESPNow()
everyone = espnow.Peer(mac=b"\xff\xff\xff\xff\xff\xff", channel=CHANNEL)
radio.peers.append(everyone)


lanterns = {}
for lid in (1, 2, 3):
    lanterns[lid] = {"seen": -100.0, "mode": 0, "rssi": -100.0, "others": [0, 0, 0],
                     "batt": -1, "mv": 0}

step = 0
manual_index = 0
blackout = False


def read_radio(now):
    for _ in range(12):
        try:
            packet = radio.read()
        except Exception:
            return
        if not packet:
            return
        try:
            raw = bytes(packet.msg).decode()
            received[0] += 1
            if PRINT_MESSAGES:
                print("  RX  rssi %4d   %s" % (packet.rssi, raw))
            parts = raw.split(",")
            if parts[0] != "L":
                continue
            lid = int(parts[1])
            if lid not in lanterns:
                continue
            ln = lanterns[lid]
            if now - ln["seen"] > LANTERN_TIMEOUT:
                ln["rssi"] = float(packet.rssi)
            else:
                ln["rssi"] += 0.3 * (packet.rssi - ln["rssi"])
            ln["seen"] = now
            ln["mode"] = int(parts[2])
            ln["others"] = [int(parts[4]), int(parts[5]), int(parts[6])]
            if len(parts) >= 9:
                ln["batt"] = int(parts[7])
                ln["mv"] = int(parts[8])
        except (ValueError, IndexError, UnicodeError):
            pass


received = [0]
last_sent = [""]


def send_settings(led, strip, vol, auto):
    msg = "C,%d,%d,%d,%d,%d,%d" % (led, strip, vol, 1 if auto else 0, manual_index,
                                   1 if blackout else 0)
    last_sent[0] = msg
    try:
        radio.send(msg, everyone)
    except Exception as err:
        print("  send failed:", err)


def print_state(now, led, strip, vol, auto):
    if blackout:
        what = "BLACKOUT"
    elif auto:
        what = "AUTO"
    else:
        what = "MANUAL " + MODES[manual_index]
    heard = [("L%d" % lid) for lid in (1, 2, 3) if now - lanterns[lid]["seen"] <= LANTERN_TIMEOUT]
    batts = "  ".join("L%d %s" % (lid, ("%d%%" % lanterns[lid]["batt"]) if lanterns[lid]["batt"] >= 0 else "?")
                      for lid in (1, 2, 3))
    print("STATE %-15s | LED %3d%%  STRIP %3d%%  VOL %3d%% | page %d | sending: %s" %
          (what, led, strip, vol, page + 1, last_sent[0]))
    print("      dials raw: %5d %5d %5d   calibrated range: %s" %
          (dial_raw[0], dial_raw[1], dial_raw[2], cal))
    for i, name in enumerate(("LED", "STRIP", "VOLUME")):
        if dial_hold[i] is not None:
            print("      %s dial: reading fell to %d%% at the end stop - holding %d%%" %
                  (name, dial_hold[i][1], dial_hold[i][0]))
    print("      battery: " + batts)
    if received[0]:
        print("      %d messages in the last second, from: %s" % (received[0], " ".join(heard) or "unknown sender"))
    else:
        print("      no messages received in the last second")
    received[0] = 0


def draw_screen(now, led, strip, vol, auto):
    if blackout:
        put(header, "BLACKOUT")
        header_pal[0] = 0x9C1F1F
    elif auto:
        put(header, ("AUTO", "AUTO  distance", "AUTO  battery")[page])
        header_pal[0] = 0x1E6B3C
    else:
        put(header, "MANUAL " + MODES[manual_index])
        header_pal[0] = 0x8A4B00

    alive = {lid: now - lanterns[lid]["seen"] <= LANTERN_TIMEOUT for lid in (1, 2, 3)}
    if page == 0:
        for i, lid in enumerate((1, 2, 3)):
            ln = lanterns[lid]
            batt = ("%3d%%" % ln["batt"]) if ln["batt"] >= 0 else "  ?%"
            low = 0 <= ln["batt"] <= LOW_BATTERY
            if not alive[lid]:
                put(rows[i], "L%d no signal" % lid, GREY)
            elif 0 <= ln["mode"] < len(MODES):
                put(rows[i], "L%d %-8s %s" % (lid, MODES[ln["mode"]], batt),
                    RED if low else LANTERN_COLORS[lid])
            else:
                put(rows[i], "L%d off      %s" % (lid, batt), RED if low else GREY)
    elif page == 2:
        for i, lid in enumerate((1, 2, 3)):
            ln = lanterns[lid]
            if not alive[lid]:
                put(rows[i], "L%d no signal" % lid, GREY)
            elif ln["batt"] < 0:
                put(rows[i], "L%d batt ?   %4d" % (lid, int(ln["rssi"])), GREY)
            else:
                put(rows[i], "L%d %3d%% %.2fV %4d" % (lid, ln["batt"], ln["mv"] / 1000, int(ln["rssi"])),
                    RED if ln["batt"] <= LOW_BATTERY else WHITE)
    else:
        for i, (a, b) in enumerate(((1, 2), (1, 3), (2, 3))):
            if not (alive[a] and alive[b]):
                put(rows[i], "L%d-L%d  --" % (a, b), GREY)
                continue
            r = (lanterns[a]["others"][b - 1] + lanterns[b]["others"][a - 1]) // 2
            z = zone_of(r)
            put(rows[i], "L%d-L%d %4d %s" % (a, b, r, z), ZONE_COLORS[z])

    for (name, caption, fill), value in zip(bars, (led, strip, vol)):
        put(caption, "%s %d%%" % (name, value))
        w = (72 * value) // 100
        fill.hidden = w < 1
        if w >= 1 and fill.width != w:
            fill.width = w


def calibrate():
    lo = [65535, 65535, 65535]
    hi = [0, 0, 0]
    put(header, "CALIBRATE DIALS")
    header_pal[0] = 0x5A2D82
    put(rows[0], "Turn all 3 dials", WHITE)
    put(rows[1], "fully both ways", WHITE)
    put(rows[2], "D0 save  D2 cancel", 0xFFC400)
    for _, _, fill in bars:
        fill.hidden = True
    print("CALIBRATION: turn each dial end to end. D0 = save, D2 = cancel.")
    while not page_button.io.value:
        time.sleep(0.02)
    page_button.down = False
    next_show = 0.0
    while True:
        now = time.monotonic()
        for i in range(3):
            v = read_raw(i)
            lo[i] = min(lo[i], v)
            hi[i] = max(hi[i], v)
        if now >= next_show:
            next_show = now + 0.3
            for i, (name, caption, fill) in enumerate(bars):
                put(caption, "%d-%d" % (lo[i], hi[i]))
            print("  raw now %5d %5d %5d   lowest %s   highest %s" %
                  (dial_raw[0], dial_raw[1], dial_raw[2], lo, hi))
        if page_button.pressed(now):
            done = []
            for i in range(3):
                span = hi[i] - lo[i]
                if span > 5000:
                    margin = span // 50
                    cal[i] = [lo[i] + margin, hi[i] - margin]
                    done.append(bars[i][0])
            saved = save_calibration()
            print("Calibrated:", done or "nothing (dials were not turned)", "| saved:", saved, "|", cal)
            break
        if blackout_button.pressed(now):
            print("Calibration cancelled")
            break
        time.sleep(0.02)
    for i in range(3):
        dial_smooth[i] = None
        dial_last[i] = None
        dial_hold[i] = None
    for lbl in rows:
        put(lbl, " ")


next_send = 0.0
next_draw = 0.0
next_print = 0.0

while True:
    now = time.monotonic()
    read_radio(now)

    led = read_dial(0)
    strip = read_dial(1)
    vol = read_dial(2)

    if mode_button.stepped(now):
        step = (step + 1) % (len(MODES) + 1)
        next_send = 0.0
        next_draw = 0.0
    if auto_button.pressed(now):
        step = 0
        next_send = 0.0
        next_draw = 0.0
    auto = step == 0
    if not auto:
        manual_index = step - 1
    if blackout_button.pressed(now):
        blackout = not blackout
        next_send = 0.0
        next_draw = 0.0
    if page_button.pressed(now):
        page = (page + 1) % PAGES
        next_draw = 0.0
    if page_button.down and now - page_button.changed > 2.0:
        page = (page - 1) % PAGES
        calibrate()
        next_draw = 0.0
        next_send = 0.0
        continue

    if now >= next_send:
        send_settings(led, strip, vol, auto)
        next_send = now + 0.25
    if now >= next_draw:
        next_draw = now + 0.3
        draw_screen(now, led, strip, vol, auto)
    if PRINT_STATE and now >= next_print:
        next_print = now + 1.0
        print_state(now, led, strip, vol, auto)

    time.sleep(0.02)