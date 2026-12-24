# zopf

Zopf Maschine Esther

An Arduino Nano moves a hair tail (Zopf) back and forth with an MG90S servo, powered by 4x AAA NiMH cells.

## Bill of materials (BOM)

| Qty | Part | Notes |
| --- | ---- | ----- |
| 1 | Arduino Nano (ATmega328P) | Clone or original |
| 1 | MG90S micro servo (metal gear) | Stall current roughly 0.7-1.2 A |
| 4 | AAA NiMH rechargeable cells (1.2 V) | ~4.8 V total. **Use NiMH only**: 4x alkaline = 6 V, which is too much for the Nano's 5V pin. AA NiMH cells work better (less heat, longer runtime) if they fit |
| 1 | 4x AAA battery holder, closed, with OFF-ON switch | 65 x 68 x 19 mm |
| 1 | Push button 6x6 mm, 5 mm tall | Changes the mode |
| 3 | LED 3 mm | One per mode |
| 3 | Resistor 1 kOhm | For the LEDs |
| 1 | Perfboard, 65 x 25 mm (25 x 9 holes) | See [Board](#board) |
| 1 | PTC resettable fuse, 0.5 A hold / 1 A trip | e.g. Bourns MF-R050 or Littelfuse RXEF050. Protects the batteries if the servo is blocked |
| 1 | Electrolytic capacitor 470 uF, >= 10 V, 8 mm wide | Smooths the servo's current spikes |
| 2 pairs | JST-SM connectors, 2.5 mm pitch, 3-pin | [Amazon B08GR76H3D](https://www.amazon.de/dp/B08GR76H3D) |
| 1 m | 3-core cable, 22 AWG (3x 0.3 mm²) | [Amazon B0CWLTLHFJ](https://www.amazon.de/dp/B0CWLTLHFJ), sold as a 7.62 m roll |
| - | Solder, heat shrink | |
| 2 | M3x8 screws | Comb |
| 5 | M2x8 screws | 3 servo cover, 2 main lid |
| 2 | M2x6 screws | Servo to cover (longer ones can touch the servo arm) |
| - | 20 mm elastic band | Optional, extra hold for the servo housing |
| 6 | 3D-printed parts | See [Housings](#housings) |

## Wiring

Servo sweep on an Arduino Nano, powered by 4x AAA NiMH cells (~4.8 V) connected to the Nano's **5V pin** (not VIN).

![Wiring diagram](docs/wiring.svg)

| Part | Connects to |
| ---- | ----------- |
| Battery + | PTC fuse, then Nano 5V and servo red. The on/off switch is inside the battery holder |
| Battery - | Nano GND, servo brown |
| Servo signal (orange) | Nano D6 |
| Capacitor (470 uF, >=10 V) | + leg (long) to 5V, - leg (short, stripe) to GND, on the board next to the connector |
| Push button | Nano D2 and GND |
| LEDs 1, 2, 3 | Nano D5, D4, D3, each through 1 kOhm to the long leg; short leg to GND |

Switch the battery holder OFF before connecting USB to upload.

### Board

![Board layout](docs/board_layout.svg)

## Modes

Switch on at the battery holder. The push button goes to the next mode, and the LED shows which one is active.

| LED | Mode | Movement |
| --- | ---- | -------- |
| 1 | Chill | Slow, small swing (start mode) |
| 2 | Sport | Fast, wide swing |
| 3 | Freestyle | Random width, speed and pauses, never faster than Sport |

The settings are at the top of [main.cpp](src/main.cpp).

## Housings

![Exploded view of both housings](hardware/preview.png)

| File in `hardware/stl` | What it is |
| ---- | ---------- |
| `fit_test.stl` | Small test piece. **Print this first** to check the connector and the screws |
| `servo_box.stl`, `servo_cover.stl` | Servo housing with connector; slots for an elastic band |
| `comb.stl` | Hair comb, screwed to the back of the servo box (replaceable) |
| `main_box.stl`, `main_lid.stl` | Housing for battery holder, board and connector |
| `button_cap.stl` | Sits between the push button and the lid |

- **Before printing:** measure the parts marked `MEASURE` in [housings.py](hardware/housings.py) (servo hole distance, push button height, gap under the Nano) and correct the values if needed. The command to rebuild all files is at the top of that script.
- **Printing:** the STL files are in mm and already lie the right way up. Black PETG (matte hides the layers best), 0.2 mm layers, 4 walls, no supports.
- **Connectors:** the plug half (SMP, with the two side clips) snaps into the wall from the inside of each housing. The cable gets the other half (SMR) on both ends. Wire 5V, GND and signal in the same order on both sides.
- **Servo:** sized for the TIANKONGRC MG90S (23 x 12 x 28 mm). Screw it to the inside of the cover, shaft and lead at the connector end. Cut the lead to about 3 cm and crimp it straight into the connector. Put the arm on last.
- **Battery holder:** put it in with the switch facing down; you reach it through the opening in the bottom. The wires must come out towards the board.
- **Board and lid:** lay the board on its rails with the USB socket at the opening, put the button cap on the push button, hook the lid in at the battery end and close it with two screws. The LEDs go through the three holes.
- **USB:** upload sketches through the opening in the side.

### Scenes for pictures and video

![Action scene with the swinging tail](hardware/render_action.png)

![Mode button and LEDs](hardware/render_controls.png)

![Open view of the product](hardware/render_open.png)

[zopf_scene.blend](hardware/zopf_scene.blend) is built by [scene.py](hardware/scene.py) and has two scenes (switch at the top right in Blender):

- **Zopf Action:** the servo swings the tail, with the slogan and neon lines. The arm moves with the timing from `src/main.cpp`; the bend of the tail is stylised. It loops every 27 frames (25 fps).
- **Zopf Studio:** the product on a table. Frames 25 to 100 open both housings. To control this yourself, change the custom property `explode` (0 closed, 1 open) on `Servo unit` and `Main unit`.

Good to know:

- Only objects named `PRINT ...` are printed parts. The tail and its clip are stand-ins, the clip is not designed yet.
- Slogan and neon colour are `SLOGAN` and `ACCENT` at the top of `scene.py`.
- The cable does not follow when you move the units; change the positions in `scene.py` and rebuild.

## Why the batteries got hot, and how this is prevented

A servo pushes with **full power** whenever it is not yet at its target angle. If the tail is heavy, swings hard, or gets blocked, the MG90S pulls its stall current (around 1 A). The small AAA cells heat up quickly at that current, and so does the servo motor.

Protection, in layers:

1. **Mechanics:** mount the tail close to the servo shaft and keep it light. Make sure it can swing freely over the whole range and never hits anything. This matters most.
2. **PTC fuse (hardware backup):** if the servo stays blocked anyway, the fuse heats up after a few seconds and cuts the current. It resets itself: switch off, wait about a minute, free the tail, switch on.

If the batteries still get warm, make the movement slower (increase `moveMs`), make the range smaller, or switch to AA NiMH cells. If the pack gets hot even **without** the tail mounted, check the wiring for a short circuit and check that the capacitor isn't in backwards.
