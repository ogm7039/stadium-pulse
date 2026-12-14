"use strict";

// The WiFi setup page a phone opens after joining the box's setup network.

const $ = (id) => document.getElementById(id);
const OTHER = "\u0000other";  // the "Other network…" choice

let chosen = null;      // ssid, or OTHER
let networks = [];
let sent = false;

function bars(signal) {
  if (signal == null) return "";
  return signal >= 70 ? "▂▄▆█" : signal >= 45 ? "▂▄▆" : signal >= 20 ? "▂▄" : "▂";
}

function choice(ssid, label, meta) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "network" + (chosen === ssid ? " selected" : "");
  const name = document.createElement("span");
  name.textContent = label;
  const info = document.createElement("span");
  info.className = "meta";
  info.textContent = meta;
  button.append(name, info);
  button.addEventListener("click", () => { chosen = ssid; render(); });
  return button;
}

function selectedNetwork() {
  return networks.find((n) => n.ssid === chosen) || null;
}

function render() {
  const box = $("networks");
  box.replaceChildren(
    ...networks.map((n) => choice(n.ssid, n.ssid, `${n.secure ? "🔒 " : ""}${bars(n.signal)}`)),
    choice(OTHER, "Other network…", ""),
  );
  const other = chosen === OTHER;
  const net = selectedNetwork();
  const needsPassword = other || (net && net.secure);
  $("ssid-label").hidden = !other;
  $("password-label").hidden = !needsPassword;
  $("show-label").hidden = !needsPassword;
  $("connect").disabled = !chosen;
}

function show(section) {
  for (const id of ["pick", "joining", "not-setup"]) $(id).hidden = id !== section;
}

async function refresh() {
  if (sent) return;
  let status;
  try {
    const res = await fetch("/api/wifi?setup=true");
    status = await res.json();
    if (!res.ok) throw new Error(status.detail || res.statusText);
  } catch (e) {
    return;  // the setup network is probably going down; nothing to do
  }
  if (status.mode !== "setup") {
    show("not-setup");
    $("not-setup-detail").textContent = status.mode === "online"
      ? `It's connected to ${status.ssid || "WiFi"}.`
      : "It starts the setup network by itself when it can't find a WiFi it knows.";
    return;
  }
  show("pick");
  $("setup-ssid").textContent = status.setup_ssid;
  $("error").hidden = !status.error;
  $("error").textContent = status.error || "";
  const before = JSON.stringify(networks);
  networks = status.networks;
  if (JSON.stringify(networks) !== before) render();
}

$("show-password").addEventListener("change", (e) => {
  $("password").type = e.target.checked ? "text" : "password";
});

$("join-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const ssid = chosen === OTHER ? $("ssid").value.trim() : chosen;
  const password = $("password-label").hidden ? "" : $("password").value;
  if (!ssid) { $("ssid").focus(); return; }
  if (password && (password.length < 8 || password.length > 63)) {
    $("error").textContent = "WiFi passwords are 8 to 63 characters long.";
    $("error").hidden = false;
    return;
  }
  $("connect").disabled = true;
  try {
    const res = await fetch("/api/wifi/join", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ssid, password }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(typeof data.detail === "string" ? data.detail : "That didn't work. Check the name and password.");
    }
    sent = true;
    $("joining-ssid").textContent = ssid;
    show("joining");
  } catch (err) {
    $("error").textContent = err.message;
    $("error").hidden = false;
    $("connect").disabled = false;
  }
});

render();
refresh();
setInterval(refresh, 3000);
