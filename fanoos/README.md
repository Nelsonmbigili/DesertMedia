# FANOOS: Project Production

## Introduction

FANOOS is an interactive light and sound installation designed for the Abu Dhabi desert. It consists of three handheld lanterns that encourage participants to find one another through light and sound. As they come together, the lanterns respond to their proximity, gradually shifting from individual searching patterns to a shared, calmer experience.

The installation uses ESP-NOW, a wireless communication protocol that allows the lanterns to communicate directly without requiring Wi-Fi or an internet connection. A separate controller allows us to monitor the installation and adjust settings such as brightness and volume while on site.

---

## System Overview

FANOOS consists of three lanterns and one controller. Each lantern communicates wirelessly with the others and uses the received signal strength (RSSI) to estimate their proximity.

Based on this information, the lanterns operate in three states:

- **Alone:** A lantern cannot detect the others.
- **Pair:** Two lanterns are within range of each other.
- **All:** All three lanterns are together.

Each state changes the lighting animations and sound. The individual lanterns retain their own colours and patterns, while their blinking speeds and audio respond to the current state. When all three meet, the lighting turns white and the sound transitions into a calmer combination of audio loops.

The controller provides a way to observe the system without being part of its main interaction. It displays the lanterns' states, proximity information and battery levels, while also allowing manual adjustments and testing controls.

---

## Hardware

The installation was built using Adafruit development boards, custom laser-cut acrylic bodies and 3D-printed components.

### Lanterns

Each lantern contains:

- Adafruit **ESP32-S3 Reverse TFT Feather** for wireless communication and lighting logic.
- **Prop-Maker FeatherWing** to drive the lighting.
- Adafruit **RP2040 Prop-Maker Feather** for audio playback.
- **RGBW NeoPixel strip** (23 pixels) for the side lighting.
- **3W RGB LED** for projecting light onto the ground.
- Speaker, LiPo battery and power switch.
- Laser-cut hexagonal body made from 3 mm white acrylic.
- 3D-printed inner shroud separating the six illuminated panels.

Each lantern has a different geometric pattern and colour combination, giving it an individual appearance:

- **Lantern 1:** Flower and star patterns, with an amber strip and azure blinking light.
- **Lantern 2:** Sunburst pattern, with a teal strip and rose blinking light.
- **Lantern 3:** Eight-petal flower, with a violet strip and lime blinking light.

The laser-cut SVG files and 3D models are available on [GitHub link].

### Controller

The controller contains:

- Adafruit ESP32-S3 Reverse TFT Feather, using its built-in display and three buttons.
- Three 10 kΩ potentiometers for adjusting LED brightness, strip brightness and volume.
- A latching mode button.
- LiPo battery, power switch and 3D-printed enclosure.

### Lantern schematic

![FANOOS lantern schematic](../assets/fanoos_lantern_schematic.png)

### Controller schematic

![FANOOS controller schematic](../assets/fanoos_controller_schematic.png)

---

## Software

All devices run CircuitPython. The software is divided across the ESP32-S3 and RP2040 boards.

The ESP32-S3 on each lantern handles wireless communication, proximity detection and lighting. It determines the current state and controls the LED and NeoPixel animations. The RP2040 handles audio playback, receiving state updates from the ESP32-S3 over serial and crossfading between sound loops.

The controller runs a separate program that receives lantern status messages, displays the installation's current state and sends adjustment commands.

The sound was designed as part of the interaction rather than as background audio. We created the beeps in Chrome Music Lab and exported them as seamless loops. The three calmer themes were designed to work together when the lanterns meet.

Source code and related files are available on [GitHub link].

---

## ESP-NOW Communication

ESP-NOW allows the four devices to communicate directly over radio. All devices operate on channel 6, with each lantern broadcasting a status packet every 0.2 seconds.

A typical lantern message contains:

```text
(L, id, state, blink-phase, rssi1, rssi2, rssi3, battery%, mV)
```

The controller sends commands in the following format:

```text
(C, led%, strip%, volume%, auto, manual-state, blackout)
```

The lanterns use RSSI measurements to estimate proximity. Since signal strength can fluctuate, readings are smoothed over time. A threshold of approximately −50 dBm, together with a 4 dB offset, is used to determine whether another lantern is nearby. Devices that stop broadcasting for three seconds are removed from the active list.

Each lantern also reports the signal strength of the others, allowing the controller to display their relationships. The messages include blink-phase information, which helps lanterns in the same group synchronise their lighting.

---

## Power Management

Each lantern uses a single LiPo battery shared between its ESP32-S3 and RP2040 boards. Both boards are connected to the same power source and switched off together through their EN pins.

Battery readings are obtained through the onboard MAX17048 fuel gauge and transmitted to the controller for monitoring.
