const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname,
  "../custom_components/xiaomi_direct_pilot/www/xiaomi-direct-camera.js"), "utf8");

function element() {
  return {
    attributes: {}, dataset: {}, children: [], events: {},
    setAttribute(name, value) { this.attributes[name] = value; },
    append(...children) { this.children.push(...children); },
    insertBefore(child) { this.children.unshift(child); },
    replaceChildren(...children) { this.children = children; },
    addEventListener(name, callback) { this.events[name] = callback; },
  };
}

async function setUpCard(media, config = {}, createCardElement = () => element()) {
  const controls = new Map();
  const video = { volume: 0.5, muted: true, addEventListener() {}, removeEventListener() {} };
  const icon = {};
  const player = {
    video,
    hasAudio: false,
    shadowRoot: { querySelector: () => icon },
    setConfig(config) { this.config = config; },
    ondisconnect() { this.closedBeforeRemoval = !this.removed; },
    remove() { this.removed = true; },
  };
  let Card;
  vm.runInNewContext(source, {
    performance,
    window: { customCards: [], loadCardHelpers: async () => ({ createCardElement }) },
    HTMLElement: class {
      attachShadow() {
        return { querySelector(selector) {
          const control = element();
          controls.set(selector, control);
          if (selector === ".settings") control.hidden = true;
          return control;
        } };
      }
    },
    customElements: {
      define(_name, constructor) { Card = constructor; },
      whenDefined: async () => {},
      get: () => Card,
    },
    document: { createElement: tag => tag === "webrtc-camera" ? player : element() },
  });
  const card = new Card();
  card.setConfig({ entity: "camera.test_direct", media, muted: true, style: "video { object-fit: contain; }", ...config });
  await card._cameraReady;
  return { card, player, icon, slider: controls.get("input"), status: controls.get(".status"),
    privacy: controls.get(".privacy"), controls };
}

test("audio card keeps the native mute control before MSE detects an audio track", async () => {
  const { player, icon, slider } = await setUpCard("video,audio");
  assert.match(player.config.style, /video \{ object-fit: contain; \}/);
  assert.match(player.config.style, /\.ui \.volume \{ display: block !important; \}/);
  assert.equal(icon.icon, "mdi:volume-mute");
  assert.equal(slider.disabled, false);
});

test("video-only card retains native volume visibility", async () => {
  const { player, slider } = await setUpCard("video");
  assert.doesNotMatch(player.config.style, /\.volume/);
  assert.equal(slider.disabled, true);
});

test("privacy removes buffered video and restores the viewer when the camera wakes", async () => {
  const { card, player, privacy } = await setUpCard("video,audio");
  const state = { state: "idle", attributes: { privacy_active: true } };
  const hass = { states: { "camera.test_direct": state } };
  card.hass = hass;
  assert.equal(privacy.hidden, false);
  assert.equal(player.closedBeforeRemoval, true);
  assert.equal(player.removed, true);
  assert.equal(card._camera, undefined);

  state.attributes.privacy_active = false;
  card.hass = hass;
  await Promise.resolve();
  assert.equal(privacy.hidden, true);
  assert.equal(card._camera, player);
});

test("the detection toolbar tracks sensor states and keeps camera settings accessible during privacy", async () => {
  const rows = [{ entity: "switch.test_privacy", name: "Režim soukromí" }];
  let settingsCard;
  const { card, player, controls } = await setUpCard("video,audio", {
    detection_indicators: [{ entity: "binary_sensor.test_motion", name: "Pohyb", icon: "mdi:motion-sensor" }],
    settings_entities: rows,
  }, config => {
    assert.equal(config.type, "entities");
    assert.equal(config.entities, rows);
    assert.equal(config.show_header_toggle, false);
    settingsCard = element();
    return settingsCard;
  });
  const gear = controls.get(".gear");
  const indicator = controls.get(".indicators").children[0];
  const panel = controls.get(".settings");
  assert.equal(controls.get(".toolbar").hidden, false);
  assert.equal(panel.hidden, true);
  assert.equal(player.config.settings_entities, undefined);
  assert.equal(player.config.detection_indicators, undefined);
  assert.equal(indicator.dataset.state, "unavailable");

  const state = { state: "streaming", attributes: {} };
  const hass = { states: { "camera.test_direct": state, "binary_sensor.test_motion": { state: "on" } } };
  card.hass = hass;
  assert.equal(indicator.dataset.state, "on");
  assert.equal(indicator.attributes["aria-label"], "Pohyb – zjištěno");
  gear.events.click();
  await card._settingsLoading;
  assert.equal(gear.attributes["aria-expanded"], "true");
  assert.equal(settingsCard.hass, hass);
  assert.equal(card._camera, player);

  state.attributes.privacy_active = true;
  hass.states["binary_sensor.test_motion"].state = "unavailable";
  card.hass = hass;
  assert.equal(indicator.dataset.state, "unavailable");
  assert.equal(controls.get(".toolbar").hidden, false);
  assert.equal(panel.hidden, false);
  assert.equal(card._camera, undefined);
  gear.events.click();
  assert.equal(panel.hidden, true);
  assert.equal(gear.attributes["aria-expanded"], "false");
});

test("talkback shows detected sound only after HA accepts audio and keeps that state on a HA update", async () => {
  const { card, status } = await setUpCard("video,audio");
  let acceptAudio;
  const hass = {
    states: { "camera.test_direct": { state: "streaming", attributes: { talkback_enabled: true } } },
    callWS: () => new Promise(resolve => { acceptAudio = resolve; }),
  };
  card.hass = hass;
  card._pressed = true;
  card._sessionId = "test-audio";
  card._setTalkbackStatus("Čekám na zvuk…");
  card._encodedFrames.push("AA==", "AA==");
  card._sendFrames(2);
  await Promise.resolve();
  card.hass = hass;
  assert.equal(status.textContent, "Čekám na zvuk…");

  card._lastVoiceAt = performance.now();
  acceptAudio();
  await card._sendQueue;
  card.hass = hass;
  assert.equal(status.textContent, "Mluvíš — zvuk přichází do Home Assistantu");
});

test("HA acknowledgment after release still counts the already detected speech", async () => {
  const { card } = await setUpCard("video,audio");
  card._hass = { callWS: async () => {} };
  card._pressed = true;
  card._sessionId = "test-audio";
  card._lastVoiceAt = performance.now();
  card._encodedFrames.push("AA==", "AA==");
  card._sendFrames(2);
  card._pressed = false;
  await card._sendQueue;
  assert.equal(card._voiceSent, true);
  assert.equal(card._sentFrames, 2);
});
