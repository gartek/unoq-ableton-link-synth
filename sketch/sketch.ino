// sketch/sketch.ino
// UNO Q — Web Synth LED Matrix Visualizer
// Runs the built-in 13×8 LED matrix animation on the MCU and syncs animation
// speed/state with the Web UI via Arduino_RouterBridge (no external Modulino
// hardware required).

#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>
#include "Animation.h"

static Arduino_LED_Matrix matrix;
static unsigned long      matrixLastFrame = 0;
static uint32_t           matrixCurFrame  = 0;
static const int          NUM_ANIM_FRAMES = (int)(sizeof(animation) / sizeof(animation[0]));

static volatile bool      gPlaying = false;
static volatile int       gTempo   = 120;

void set_led_state(bool playing, int bpm) {
  gPlaying = playing;
  if (bpm >= 40 && bpm <= 220) {
    gTempo = bpm;
  }
}

void setup() {
  Bridge.begin();
  Bridge.provide("set_led_state", set_led_state);

  matrix.begin();
  matrix.loadFrame(animation[0]);
  matrixLastFrame = millis();
}

void loop() {
  const unsigned long now = millis();
  // When playing, sync frame duration to BPM (16th-note groove feel);
  // when paused, gently slow down to an idle breathing scroll.
  unsigned long frameMs = gPlaying
    ? (unsigned long)(15000UL / (unsigned long)gTempo)
    : 320UL;

  if (now - matrixLastFrame >= frameMs) {
    matrixLastFrame = now;
    matrixCurFrame  = (matrixCurFrame + 1) % NUM_ANIM_FRAMES;
    matrix.loadFrame(animation[matrixCurFrame]);
  }
}
