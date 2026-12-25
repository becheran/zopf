#include <Arduino.h>
#include <Servo.h>

// ---------------------------------------------------------------------------
// Zopf: wags a hair tail with an MG90S servo, running on 4x AAA NiMH.
//
// After switching on, the tail waits until the push button is pressed.
// Push button: start, then next mode (Chill -> Sport -> Freestyle). One LED per mode.
// Power on/off is the switch on the battery holder.
//
// The servo pulls the most current (and heats the batteries) when it
// accelerates the tail hard or gets blocked. This sketch keeps the current low:
//  * smooth start/stop (no jerks at the end points) -> low peak current
//  * servo is switched off during pauses            -> ~0 mA while resting
// The PTC fuse in the battery wire is the hardware backup (see README).
// ---------------------------------------------------------------------------

Servo myServo;

const int SERVO_PIN = 6;
const int BUTTON_PIN = 2;             // push button to GND, uses the internal pull-up
const int LED_PINS[] = {5, 4, 3};     // Chill, Sport, Freestyle (left to right)

enum Mode { WAITING = -1, CHILL, SPORT, FREESTYLE, MODE_COUNT };

// --- Settings: change these to tune the movement ---------------------------
struct Movement {
  int left, right;                    // degrees; keep well away from the end stops (0/180)
  unsigned long moveMs;               // time for one sweep; smaller = faster = more current
  unsigned long pauseMs;              // pause at each end (servo off)
};
const Movement CHILL_MOVE = {60, 120, 900, 400};
const Movement SPORT_MOVE = {30, 150, 340, 100};

// Freestyle picks random values, but never turns faster than Sport.
const int FREE_MIN_SWING = 15;        // degrees from the middle
const int FREE_MAX_SWING = 60;
const unsigned long FREE_MAX_PAUSE_MS = 600;
// ----------------------------------------------------------------------------

const int CENTER = 90;
const unsigned long FRAME_MS = 20;    // servo gets a new pulse every 20 ms anyway
const unsigned long DEBOUNCE_MS = 30;

int currentPos = CENTER;
int mode = WAITING;                   // the first press goes on to Chill

void showMode() {
  for (int i = 0; i < MODE_COUNT; i++) digitalWrite(LED_PINS[i], i == mode ? HIGH : LOW);
}

// Call often. Switches to the next mode once per press.
// Returns true at the moment the mode changes.
bool checkButton() {
  static bool pressed = false;
  static bool lastReading = false;
  static unsigned long lastChange = 0;

  bool reading = digitalRead(BUTTON_PIN) == LOW;
  if (reading != lastReading) {
    lastReading = reading;
    lastChange = millis();
  }
  if (reading == pressed || millis() - lastChange < DEBOUNCE_MS) return false;
  pressed = reading;
  if (!pressed) return false;
  mode = (mode + 1) % MODE_COUNT;
  showMode();
  return true;
}

// Like delay(), but keeps watching the button. Ends early if the mode changes.
void waitMs(unsigned long ms) {
  const unsigned long t0 = millis();
  while (millis() - t0 < ms) {
    if (checkButton()) return;
    delay(1);
  }
}

void servoOn() {
  myServo.write(currentPos);  // set the position first, so attaching doesn't make it jump
  myServo.attach(SERVO_PIN);
}

void servoOff() {
  myServo.detach();           // no signal -> motor is idle and draws almost nothing
}

// Smoothly move from currentPos to target (ease in / ease out).
// A button press changes the LED at once; the sweep still ends smoothly.
void moveTo(int target, unsigned long moveMs) {
  const int start = currentPos;
  const unsigned long t0 = millis();
  for (;;) {
    unsigned long elapsed = millis() - t0;
    if (elapsed >= moveMs) break;
    float t = (float)elapsed / moveMs;           // 0..1
    float eased = (1.0f - cos(PI * t)) * 0.5f;   // slow at both ends, fastest in the middle
    myServo.write(start + (int)lround((target - start) * eased));
    checkButton();
    delay(FRAME_MS);
  }
  myServo.write(target);
  currentPos = target;
}

void restWithServoOff(unsigned long ms) {
  // Let the servo reach its target before cutting the signal.
  const unsigned long t0 = millis();
  while (millis() - t0 < 100) {
    checkButton();
    delay(1);
  }
  servoOff();
  waitMs(ms);
  servoOn();
}

// For mounting the servo arm: hold the button while switching on. The servo
// stays in the middle and all LEDs are on until the button is pressed again.
void assemblyMode() {
  for (int pin : LED_PINS) digitalWrite(pin, HIGH);
  servoOn();
  const int steps[] = {HIGH, LOW, HIGH};  // released, pressed, released
  for (int level : steps) {
    while (digitalRead(BUTTON_PIN) != level) delay(5);
    delay(DEBOUNCE_MS);
  }
}

void setup() {
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  for (int pin : LED_PINS) pinMode(pin, OUTPUT);
  randomSeed(analogRead(A0) ^ micros());  // A0 is not connected: its noise is the seed

  // LEDs run through twice = the sketch is running
  for (int i = 0; i < 2 * MODE_COUNT; i++) {
    digitalWrite(LED_PINS[i % MODE_COUNT], HIGH);
    delay(90);
    digitalWrite(LED_PINS[i % MODE_COUNT], LOW);
  }
  if (digitalRead(BUTTON_PIN) == LOW) assemblyMode();
  servoOff();
  showMode();      // waiting: all LEDs off
  while (!checkButton()) delay(1);

  servoOn();       // starts in the middle
  delay(500);
}

void loop() {
  static bool toRight = true;
  int target;
  unsigned long moveMs, pauseMs;

  if (mode == FREESTYLE) {
    int swing = random(FREE_MIN_SWING, FREE_MAX_SWING + 1);
    target = toRight ? CENTER + swing : CENTER - swing;
    // Same time per degree as Sport, or up to 2.5 times slower
    unsigned long fastest = SPORT_MOVE.moveMs * abs(target - currentPos) / (SPORT_MOVE.right - SPORT_MOVE.left);
    moveMs = max(fastest * random(100, 251) / 100, 120UL);
    pauseMs = random(0, FREE_MAX_PAUSE_MS + 1);
  } else {
    const Movement &m = mode == CHILL ? CHILL_MOVE : SPORT_MOVE;
    target = toRight ? m.right : m.left;
    moveMs = m.moveMs;
    pauseMs = m.pauseMs;
  }

  moveTo(target, moveMs);
  restWithServoOff(pauseMs);
  toRight = !toRight;
}
