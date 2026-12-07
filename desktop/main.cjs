const {
  app,
  BrowserWindow,
  dialog,
  session,
  protocol,
  shell,
} = require("electron");
const { spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const { createInterface } = require("node:readline");
const path = require("node:path");
const fs = require("node:fs");

protocol.registerSchemesAsPrivileged([
  {
    scheme: "story",
    privileges: {
      standard: true,
      secure: true,
      supportFetchAPI: true,
      stream: true,
    },
  },
]);
let service,
  windowRef,
  quitting = false;
async function start() {
  const bundled = path.join(process.resourcesPath, "service");
  const packaged = fs.existsSync(bundled);
  const root = path.resolve(__dirname, "..");
  const token = randomBytes(32).toString("hex");
  const python = packaged
    ? path.join(bundled, "python/bin/python3")
    : path.join(root, ".venv/bin/python");
  const entry = packaged
    ? path.join(bundled, "backend/reader_service.py")
    : path.join(root, "backend-standalone/reader_service.py");
  const env = {
    ...process.env,
    STORY_PORT: "0",
    STORY_DESKTOP_TOKEN: token,
    STORY_LIBRARY_DEFAULT: path.join(app.getPath("userData"), "library"),
    STORY_LOCATION_CONFIG: path.join(app.getPath("userData"), "location.json"),
    STORY_STATIC: packaged
      ? path.join(bundled, "web")
      : path.join(root, "frontend-react/dist"),
    PYTHONNOUSERSITE: "1",
  };
  delete env.PYTHONPATH;
  if (packaged) env.PYTHONHOME = path.join(bundled, "python");
  service = spawn(python, [entry], { env, stdio: ["pipe", "pipe", "inherit"] });
  const port = await new Promise((resolve, reject) => {
    const timeout = setTimeout(
      () => reject(Error("The library service did not start.")),
      20000,
    );
    const lines = createInterface({ input: service.stdout });
    lines.on("line", (line) => {
      const m = /^STORY_PORT=(\d+)$/.exec(line);
      if (m) {
        clearTimeout(timeout);
        resolve(Number(m[1]));
      }
    });
    service.once("error", (err) => {
      clearTimeout(timeout);
      reject(err);
    });
    service.once("exit", () => {
      clearTimeout(timeout);
      reject(Error("The library service stopped."));
    });
  });
  const origin = "http://127.0.0.1:" + port;
  let ready = false;
  for (let i = 0; i < 100; i++) {
    try {
      const res = await fetch(origin + "/api/v1/health", {
        headers: { "x-story-token": token },
        signal: AbortSignal.timeout(500),
      });
      if (res.ok && (await res.json()).ready) {
        ready = true;
        break;
      }
    } catch {}
    if (service.exitCode !== null) break;
    await new Promise((r) => setTimeout(r, 100));
  }
  if (!ready)
    throw Error(
      "Could not open the desktop library. Check the data directory and available storage.",
    );
  const ses = session.defaultSession;
  // A stable renderer origin preserves preferences and unsent choices across relaunches.
  const local = (url) => {
    const u = new URL(url);
    return u.protocol === "story:" && u.host === "library";
  };
  ses.protocol.handle("story", async (req) => {
    if (!local(req.url)) return new Response(null, { status: 403 });
    const u = new URL(req.url);
    const headers = new Headers(req.headers);
    headers.delete("origin");
    headers.delete("host");
    headers.set("x-story-token", token);
    if (u.pathname === "/api/v1/storage/choose" && req.method === "POST") {
      const selected = await dialog.showOpenDialog(windowRef, {
        title: "Choose an empty folder or an existing library",
        properties: ["openDirectory", "createDirectory"],
      });
      if (selected.canceled)
        return fetch(origin + "/api/v1/storage", {
          headers: { "x-story-token": token },
        });
      return fetch(origin + u.pathname, {
        method: "POST",
        headers: { "x-story-token": token, "content-type": "application/json" },
        body: JSON.stringify({ directory: selected.filePaths[0] }),
      });
    }
    return fetch(origin + u.pathname + u.search, {
      method: req.method,
      headers,
      body: req.body,
      duplex: "half",
      redirect: "error",
    });
  });
  ses.webRequest.onBeforeRequest((details, done) =>
    done({ cancel: !local(details.url) }),
  );
  ses.setPermissionRequestHandler((_w, _p, cb) => cb(false));
  windowRef = new BrowserWindow({
    width: 1220,
    height: 820,
    minWidth: 390,
    title: "Story Alternator",
    autoHideMenuBar: true,
    webPreferences: {
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  windowRef.webContents.setWindowOpenHandler(({ url }) => {
    if (
      ["14838", "14407", "11757"].some(
        (id) => url === "https://www.gutenberg.org/ebooks/" + id,
      )
    ) {
      void shell.openExternal(url);
    }
    return { action: "deny" };
  });
  windowRef.webContents.on("will-navigate", (event, url) => {
    if (!local(url)) event.preventDefault();
  });
  ses.on("will-download", (event, item, contents) => {
    if (contents !== windowRef.webContents || !local(item.getURL())) {
      event.preventDefault();
      return;
    }
    item.setSaveDialogOptions({
      title: "Save reading path",
      defaultPath: item.getFilename(),
      filters: [
        {
          name: "Book file",
          extensions: [path.extname(item.getFilename()).slice(1)],
        },
      ],
    });
  });
  service.once("exit", () => {
    if (!quitting) {
      dialog.showErrorBox(
        "Library service stopped",
        "Reopen Story Alternator to recover your library.",
      );
      app.quit();
    }
  });
  await windowRef.loadURL("story://library/home");
}
if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => {
    if (windowRef) {
      windowRef.restore();
      windowRef.focus();
    }
  });
  app
    .whenReady()
    .then(start)
    .catch((err) => {
      dialog.showErrorBox("Unable to open Story Alternator", err.message);
      app.quit();
    });
  app.on("window-all-closed", () => app.quit());
  app.on("before-quit", () => {
    quitting = true;
    service?.stdin?.end();
  });
}
