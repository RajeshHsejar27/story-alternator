// Exercise the reader through its actual renderer in a disposable browser profile.
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
const profile = mkdtempSync(path.join(os.tmpdir(), "story-smoke-"));
const desktop = process.argv[2];
const { createServer } = await import("node:net");
async function freePort() {
  const server = createServer();
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const port = server.address().port;
  await new Promise((r) => server.close(r));
  return port;
}
const port = await freePort(),
  servicePort = await freePort();
const env = {
  ...process.env,
  STORY_LIBRARY: path.join(profile, "library"),
  STORY_PORT: String(servicePort),
  XDG_CONFIG_HOME: profile,
};
const children = [];
function run(bin, args) {
  const p = spawn(bin, args, { env, stdio: ["ignore", "pipe", "pipe"] });
  children.push(p);
  p.stderr.on("data", (s) => {
    if (/error|failed|traceback/i.test(s)) process.stderr.write(s);
  });
  return p;
}
const close = () => children.forEach((p) => p.kill());
process.on("exit", close);
try {
  if (!desktop)
    run(process.env.STORY_TEST_PYTHON || ".venv/bin/python", [
      "backend-standalone/reader_service.py",
    ]);
  if (!desktop) {
    for (let i = 0; i < 100; i++) {
      try {
        if (
          (await fetch("http://127.0.0.1:" + servicePort + "/api/v1/health")).ok
        )
          break;
      } catch {}
      await sleep(100);
    }
  }
  run(desktop || "google-chrome", [
    ...(!desktop ? ["--headless=new"] : []),
    "--user-data-dir=" + profile,
    "--remote-debugging-port=" + port,
    ...(!desktop ? ["http://127.0.0.1:" + servicePort + "/home"] : []),
  ]);
  let tab;
  for (let i = 0; i < 200 && !tab; i++) {
    try {
      tab = (
        await (await fetch("http://127.0.0.1:" + port + "/json/list")).json()
      ).find((t) => t.type === "page" && t.url.endsWith("/home"));
    } catch {}
    if (!tab) await sleep(100);
  }
  if (!tab) throw Error("Reader window did not open");
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 1;
  function send(method, params) {
    return new Promise((resolve, reject) => {
      const key = id++;
      const done = (e) => {
        const m = JSON.parse(e.data);
        if (m.id !== key) return;
        ws.removeEventListener("message", done);
        if (m.error) reject(Error(m.error.message));
        else resolve(m.result);
      };
      ws.addEventListener("message", done);
      ws.send(JSON.stringify({ id: key, method, params }));
    });
  }
  async function evaluate(expression) {
    const r = await send("Runtime.evaluate", {
      expression,
      returnByValue: true,
    });
    if (r.exceptionDetails)
      throw Error(r.exceptionDetails.exception?.description);
    return r.result.value;
  }
  async function wait(expression) {
    for (let i = 0; i < 120; i++) {
      if (await evaluate(expression)) return;
      await sleep(100);
    }
    throw Error(
      "Timed out: " +
        expression +
        "\n" +
        (await evaluate("document.body.innerText")),
    );
  }
  const shown = (s) =>
    wait(
      "document.body?.innerText.toLowerCase().includes(" +
        JSON.stringify(s.toLowerCase()) +
        ")",
    );
  const click = async (s) => {
    const target =
      '[...document.querySelectorAll("button,a")].find(e=>e.textContent.trim()===' +
      JSON.stringify(s) +
      ")";
    await wait(target + "!==undefined");
    await evaluate(target + ".click()");
  };
  async function input(selector, value) {
    await evaluate(
      `(()=>{const e=document.querySelector(${JSON.stringify(selector)});Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value').set.call(e,${JSON.stringify(value)});e.dispatchEvent(new Event('input',{bubbles:true}))})()`,
    );
  }
  await shown("Reading desk");
  await click("Free library");
  await click("Read story");
  await shown("Once upon a time there were four little");
  await click("Fork here");
  await input("form input", "Peter chooses the orchard");
  await input(
    "textarea",
    "Peter left the garden gate shut.\n\nHe shared an apple with Flopsy.",
  );
  await click("Preview branch");
  await click("Accept branch");
  await shown("Passage 1 of 2");
  await evaluate(
    `document.querySelector('[aria-label="Next passage"]').click()`,
  );
  await shown("He shared an apple with Flopsy.");
  await click("Saved alterations");
  await shown("Peter chooses the orchard");
  await wait('document.querySelector("a.alteration") !== null');
  await evaluate('document.querySelector("a.alteration").click()');
  await shown("He shared an apple with Flopsy.");
  await click("Home");
  await shown("Continue an alteration");
  await wait('document.querySelector("a.alteration") !== null');
  await evaluate('document.querySelector("a.alteration").click()');
  await shown("He shared an apple with Flopsy.");
  await click("My library");
  await shown("Your library");
  await wait('document.querySelectorAll(".volume").length>0');
  await evaluate('document.querySelector(".volume").click()');
  await shown("Story graph");
  await click("Story graph");
  await shown("Story summary");
  await shown("Storyline");
  await click("Explore alternatives");
  await shown("Story Alternator");
  await shown("Choose a turning point");
  await click("My library");
  await click("Import book");
  await click("Paste text");
  await input(
    "textarea",
    "Chapter One\n\nMira saw a blue door.\n\nBeyond it lay a secret.",
  );
  await input("input[name=title]", "The Blue Door");
  await click("Import into library");
  await shown("Passage 1 of 3");
  await evaluate(
    `document.querySelector('[aria-label="Next passage"]').click()`,
  );
  await shown("Mira saw a blue door.");
  await evaluate("history.back()");
  await shown("Passage 1 of 3");
  await evaluate("history.forward()");
  await shown("Passage 2 of 3");
  await click("Story so far");
  await shown("Extractive recap");
  await click("Fork here");
  await input("form input", "Open the door");
  await input("textarea", "Mira stepped into the rain.");
  await click("Preview branch");
  await click("Accept branch");
  await shown("Mira stepped into the rain.");
  await click("Path map");
  await shown("Fork at passage 2");
  await send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await wait("document.documentElement.scrollWidth<=window.innerWidth");
  await click("Settings");
  await click("night");
  await click("My library");
  await shown("1 branch");
  await evaluate("location.reload()");
  await shown("The Blue Door");
  console.log((desktop ? "Packaged Electron" : "Web") + " journey passed");
  ws.close();
} finally {
  close();
}
