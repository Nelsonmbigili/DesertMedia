## FANOOS: Project Production

### Introduction

FANOOS is an interactive light and sound installation for the desert, it involves three handheld lanterns that call participants to seach for one another in the desert and spend time together in a calming state supported by the smoth ligting and sounds.

The lanterns sense each other wirelessly using **ESP-NOW**, a direct radio protocol between ESP32 boards that needs no Wi-Fi router or internet. That matters as our installations happens in the Abu Dhabi desert.

Because the main interaction is wireless and invisible, we also built a simple **controller**. It shows what is happening between the lanterns: whether they sense each other and what state each one is in, and how much battery each has left. We later added controls for **volume** and **brightness**, so the installation can be adjusted on site to adjust based on evironment and video recording porposes.

---

### System Overview

The system has four devices: three lanterns and one controller. Each lantern broadcasts a short message several times a second. From the signal strength (RSSI) of the other lanterns' messages, it works out which of them are near. From that, each lantern is in one of three states:

- **Alone:** no lantern nearby
- **Pair:** one other lantern nearby
- **All:** all three lanterns together

Each lantern keeps its own colour. Between the states,the blinking pace and the sound the lanterns plays change. A slow beep sound is played when a lantern is alone, indicating a state of searching, and fast paced beep in a pair mode, indicating the search is almost complete. When all three meet, the lanterns turn white and the experience settles into calm. Each state also has its own sound loop that coexist well to create a combined calm state. The controller listens to all of these messages and displays them but is not involved in the interaction. It can be used to broadcast commands back to the lanterns for brightness, volume, a manual state and blackout for testing.

---

### Hardware

**Each lantern contains:**
- Adafruit **ESP32-S3 Reverse TFT Feather**: the radio and lighting logic
- **Prop-Maker FeatherWing**: drives the light
- Adafruit **RP2040 Prop-Maker Feather**: plays audio
- **RGBW NeoPixel strip** (23 pixels): side light with a moving animation
- **3W RGB LED**: downward light that projects on the ground
- Speaker, LiPo battery and on/off switch
- Laser-cut hexagonal body in 3 mm white acrylic, with a different flower cut pattern on each lantern
- 3D-printed inner shroud that gives each of the six panels its own light chamber

**The three lanterns:**
Each lantern is laser cut with its own geometric pattern imitating flowers, designed by our team. Each also has its own colour. The pattern and the colour together give each lantern its own personality:

- **Lantern 1:** flowers and stars; a warm **amber** strip with an **azure** blinking light
- **Lantern 2:** sunburst; a **teal** strip with a **rose** blinking light
- **Lantern 3:** eight-petal flower; a **violet** strip with a **lime** blinking light

The laser-cut SVG files and the light shrout 3D model can be found here: *[GitHub link]*

**The controller contains:**
- ESP32-S3 Reverse TFT Feather (its built-in screen and three buttons)
- Three 10 kΩ potentiometers: 3W LED brightness, strip brightness and volume
- One latching mode button
- LiPo battery, on/off switch and a 3D-printed enclosure 

### Lantern schematic

![FANOOS lantern schematic](../assets/fanoos_lantern_schematic.png)

### Controller schematic

![FANOOS lantern schematic](../assets/fanoos_controller_schematic.png)


---

### Software

All boards run CircuitPython, with three programs. On each lantern, the ESP32-S3 senses the other lanterns, chooses the state, and runs the strip animation and the LED blinking. The lantern's RP2040 receives that state over serial and crossfades between looping sounds. The controller's ESP32-S3 displays states, distances and battery levels, and sends brightness and volume commands. The sound tells the story of a search: a slow beep when a lantern is alone, and the same beep faster in a pair, as the search nears completion. When all three meet, the beeping gives way to three calm themes, one per lantern, which together form a single piece. We designed the beeps in Chrome Music Lab and exported them as seamless loops.  Code and related files can be found here: [GitHub link]

---

### ESP-NOW Protocol

ESP-NOW was the core of the project. It lets ESP32 boards send small packets directly to each other, with very low delay . All devices broadcast on channel 6. Each lantern sends a status message every 0.2 s 
```
(L, id, state, blink-phase, rssi1, rssi2, rssi3, battery%, mV)
```

and the controller replies with commands 
```
(C, led%, strip%, volume%, auto, manual-state, blackout)
```

Proximity comes from the signal strength (RSSI) of each received packet: a stronger signal means a closer lantern. Raw RSSI is noisy, so we smooth it over time, count a lantern as near above about −50 dBm, and add 4 dB of offset. A lantern that is silent for 3 seconds is dropped. Because each lantern reports how strongly it hears the others, the controller can show a live map of the whole installation, and lanterns in a group share their blink phase so they pulse together.

---

### Power Management

- Each lantern runs on **one LiPo battery** shared by both boards through a BAT-to-BAT wire.
- One switch turns both boards off together by pulling their EN pins to ground.
- Each lantern reads its own battery level from the onboard fuel gauge (MAX17048) and sends it to the controller.
- The 3W LED and the strip at full brightness together drew enough current to make the board brown out and reset. We capped the 3W LED at 70% and added `safemode.py`, which restarts the board automatically after a brownout.


---

## Problems and Reflections
