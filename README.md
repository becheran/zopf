# zopf

Zopf Maschine Esther

An Arduino Nano moves a hair tail (Zopf) back and forth with an MG90S servo, powered by 4x AAA NiMH cells.

## Bill of materials (BOM)

| Qty | Part | Notes |
| --- | ---- | ----- |
| 1 | Arduino Nano (ATmega328P) | Clone or original |
| 1 | MG90S micro servo (metal gear) | Stall current roughly 0.7-1.2 A |
| 4 | AAA NiMH rechargeable cells (1.2 V) | ~4.8 V total. **Use NiMH only**: 4x alkaline = 6 V, which is too much for the Nano's 5V pin. AA NiMH cells work better (less heat, longer runtime) if they fit |
| 1 | 4x AAA battery holder, closed | 65 x 68 x 19 mm. If it has its own switch, leave that ON |
| 1 | Slide switch, 3 pins, about 10 x 3.5 x 10 mm | On/off, in the wall of the main housing. Should be rated for 1 A or more, see [Housings](#housings) |
| 1 | Push button 6x6 mm, 5 mm tall | Starts the movement and changes the mode |
| 3 | LED 3 mm | One per mode |
| 3 | Resistor 1 kOhm | For the LEDs |
| 1 | Custom PCB, or perfboard 65 x 25 mm (25 x 9 holes) | See [Board](#board) |
| 1 | PTC resettable fuse, 0.5 A hold / 1 A trip | e.g. Bourns MF-R050 or Littelfuse RXEF050. Protects the batteries if the servo is blocked |
| 1 | Electrolytic capacitor 470 uF, >= 10 V, 8 mm wide | Smooths the servo's current spikes |
| 2 pairs | JST-SM connectors, 2.5 mm pitch, 3-pin | [Amazon B08GR76H3D](https://www.amazon.de/dp/B08GR76H3D) |
| 1 m | 3-core cable, 22 AWG (3x 0.3 mm²) | [Amazon B0CWLTLHFJ](https://www.amazon.de/dp/B0CWLTLHFJ), sold as a 7.62 m roll |
| - | Solder, heat shrink | |
| 2 | M3x8 screws | Comb |
| 5 | M2x8 screws | 3 servo cover, 2 main lid |
| 4 | M2x6 screws | 2 servo to cover, 2 ponytail ring to servo arm (longer ones can touch the moving parts) |
| 1 | Small hair elastic | Closes the ponytail ring |
| - | 20 mm elastic band | Optional, extra hold for the servo housing |
| 8 | 3D-printed parts | See [Housings](#housings) |

## Wiring

Servo sweep on an Arduino Nano, powered by 4x AAA NiMH cells (~4.8 V) connected to the Nano's **5V pin** (not VIN).

![Wiring diagram](docs/wiring.svg)

| Part | Connects to |
| ---- | ----------- |
| Battery + | Slide switch (middle pin); from one outer pin to the PTC fuse, then Nano 5V and servo red |
| Battery - | Nano GND, servo brown |
| Servo signal (orange) | Nano D6 |
| Capacitor (470 uF, >=10 V) | + leg (long) to 5V, - leg (short, stripe) to GND, on the board next to the connector |
| Push button | Nano D2 and GND |
| LEDs 1, 2, 3 | Nano D5, D4, D3, each through 1 kOhm to the long leg; short leg to GND |

Slide the switch to OFF before connecting USB to upload.

### Board

There are two ways to build the board. Both have the same size and fit the same housing.

#### Custom PCB

![Custom PCB](docs/pcb.png)

All connections are on the board, so you only solder in the parts and the seven wires. Designed with KiCad 10 in [hardware/pcb](hardware/pcb) ([schematic](docs/schematic.pdf)). Not built and tested yet.

- **Before ordering:** print [paper_test_1to1.pdf](hardware/pcb/production/paper_test_1to1.pdf) at 100% (the outline must be 65 mm wide) and lay the real parts on it.
- **Ordering:** upload `zopf.kicad_pcb` to AISLER, or [zopf-gerbers.zip](hardware/pcb/production/zopf-gerbers.zip) to other manufacturers. 2 layers, 1.6 mm thick, 35 um copper.
- **Order of soldering:** resistors, push button, Nano (directly with its pin strips, no socket), fuse, capacitor, LEDs in their stand, wires. Everything must sit flat on the board.
- **BAT:** battery + and -. **SWITCH:** middle pin and one outer pin of the slide switch. **5V GND SIG:** servo connector.
- **Fuse:** bend the legs so that it lies flat on the board, like the circle marked PTC.
- **LEDs:** use the printed `led_stand.stl`, it stays on the board. Drop the three LEDs into it with the long legs on the + side, put all six legs through the board, press the stand flat onto the board and solder. The stand sets the height and keeps the legs apart. Check first that each LED's rim sits flat in its recess.
- **Capacitor:** long leg into the hole marked +. At most 8 mm wide and 16 mm tall.
- **Colour:** order black solder mask if the board should look like in the pictures.
- **Underside:** cut all legs to 2 mm or less, there is only 2.5 mm of space below the board.

![Soldered board with LED stand](hardware/render_pcb.png)

#### Perfboard

![Board layout](docs/board_layout.svg)

## Modes

Switch on with the slide switch next to the LEDs. The LEDs run through twice, then go out: the tail waits, with the servo off. The first press of the push button starts Chill mode, and every further press goes to the next mode. The LED shows which one is active.

While it waits, no LED is on but the Nano still draws a little current, so use the slide switch to switch off.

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
| `tail_ring.stl` | Ring that moves the ponytail, screwed onto the plastic servo arm |
| `main_box.stl`, `main_lid.stl` | Housing for battery holder, board and connector |
| `led_stand.stl` | Holds the three LEDs on the board at the right height |
| `button_cap.stl` | Sits between the push button and the lid |

- **Before printing:** measure the parts marked `MEASURE` in [housings.py](hardware/housings.py) (servo hole distance, servo arm, slide switch, LED height, push button height, gap under the Nano) and correct the values if needed. The command to rebuild all files is at the top of that script.
- **Printing:** the STL files are in mm and already lie the right way up. Black PETG (matte hides the layers best), 0.2 mm layers, 4 walls, no supports.
- **Connectors:** the plug half (SMP, with the two side clips) snaps into the wall from the inside of each housing. The cable gets the other half (SMR) on both ends. Wire 5V, GND and signal in the same order on both sides.
- **Servo:** sized for the TIANKONGRC MG90S (23 x 12 x 28 mm). Screw it to the inside of the cover, shaft and lead at the connector end. Cut the lead to about 3 cm and crimp it straight into the connector. Put the arm on last.
- **Ponytail ring:** needs the long single servo arm that comes with the servo. Hold the push button while switching on, until all three LEDs stay on: the servo now stays in the middle (press the button again to leave; the next press starts the movement). Push the arm on so that it points at the connector, and tighten its screw. Lay the ring over the arm. Drill two holes of the arm to 1.6 mm and fix the ring with two M2x6 screws through the slot. Sand the inside of the ring smooth so that no hair gets caught.
- **Battery holder:** set its own switch to ON and put it in. The wires must come out towards the board. To change the cells, open the lid.
- **Slide switch:** solder short wires to it. It goes in after the board: push the lever through the slot from the inside until the switch sits in its recess. A fork on the lid then holds it, no glue needed. Many of these tiny switches are only rated for 0.3 A, while the servo can pull up to 1 A for a moment: check the type, because an overloaded switch wears out or gets hot.
- **Board:** snap the connector into the wall first. Hold the board tilted, slide its connector side under the connector, then lay it down flat between the ribs. It has 0.15 mm play in front and behind, so sand the edges if the board came out larger.
- **Lid:** put the button cap on the push button, hook the lid in at the battery end and lower it straight down. Cones under the three holes guide the LEDs into place, and posts hold the board down. Close it with two screws.
- **USB:** upload the sketch before you close the housing; there is no opening for the USB plug.

### How to wear it

![Servo housing under the ponytail](hardware/render_action_close.png)

1. Tie a high ponytail.
2. Push the comb into the hair **below** the hair tie, connector pointing down. The cable then runs freely down the neck, and the ponytail falls over the housing and hides it.
3. Open the elastic on the ring, lay the ponytail into the ring from the front, and hook the elastic back over both notches.
4. For more hold, put a 20 mm elastic band through the two slots.

Start in Chill mode and check that no loose hair can get caught at the servo arm.

### Scenes for pictures and video

![Action scene with the swinging tail](hardware/render_action.png)

![Mode button and LEDs](hardware/render_controls.png)

![Open view of the product](hardware/render_open.png)

[zopf_scene.blend](hardware/zopf_scene.blend) is built by [scene.py](hardware/scene.py) and has two scenes (switch at the top right in Blender):

- **Zopf Action:** a head seen from behind, with the servo housing under a high ponytail, and the slogan. It is a 9.6 s film at 25 fps: the button is pressed (frame 30), the tail starts (36) and the slogan comes in word by word (from 92), with a very slow camera drift. The arm moves like Sport mode in `src/main.cpp`. The ponytail is simulated in [hair.py](hardware/hair.py) with Blender's built-in Hair Dynamics (Blender 5.3 or newer, no add-on). The first build takes about 5 minutes longer for this; the result is kept in `hardware/ponytail_cache.npz`.
- **Zopf Studio:** the product on a table. Frames 25 to 100 open both housings. To control this yourself, change the custom property `explode` (0 closed, 1 open) on `Servo unit` and `Main unit`.

Good to know:

- Only objects named `PRINT ...` are printed parts. Head, hair and elastics are for the pictures.
- Slogan and neon colour are `SLOGAN` and `ACCENT` at the top of `scene.py`.
- The film timing is `PRESS`, `START`, `WORDS` and `FILM` in the same place. `ZOPF_QUICK=1 ZOPF_FILM=1-240 ZOPF_RENDER_DIR=<folder>` renders the film frames as PNG files.
- As on the real device, the tail waits for the button. The film goes straight to Sport mode; on the device the first press starts Chill.
- The cable does not follow when you move the units; change the positions in `scene.py` and rebuild.

## Why the batteries got hot, and how this is prevented

A servo pushes with **full power** whenever it is not yet at its target angle. If the tail is heavy, swings hard, or gets blocked, the MG90S pulls its stall current (around 1 A). The small AAA cells heat up quickly at that current, and so does the servo motor.

Protection, in layers:

1. **Mechanics:** mount the tail close to the servo shaft and keep it light. Make sure it can swing freely over the whole range and never hits anything. This matters most.
2. **PTC fuse (hardware backup):** if the servo stays blocked anyway, the fuse heats up after a few seconds and cuts the current. It resets itself: switch off, wait about a minute, free the tail, switch on.

If the batteries still get warm, make the movement slower (increase `moveMs`), make the range smaller, or switch to AA NiMH cells. If the pack gets hot even **without** the tail mounted, check the wiring for a short circuit and check that the capacitor isn't in backwards.
