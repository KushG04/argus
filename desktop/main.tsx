import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { Channel, invoke } from "@tauri-apps/api/core";
import {
  Scan,
  Settings2,
  ShieldCheck,
  Video,
  MousePointer2,
  Power,
  Pause,
  ExternalLink,
  SlidersHorizontal,
  Keyboard,
  Activity,
  Hand,
  Clock3,
  ChevronRight,
} from "lucide-react";
import icon from "./icon.svg";
import "./style.css";
import { Motion, filters, type Profile } from "./Motion";
type Config = {
  selected: number;
  profiles: Profile[];
  shortcuts: string;
  menuBarOnly: boolean;
  camera: number;
  fps: number;
  mode: string;
};
type Snapshot = {
  login: "off" | "enabled" | "approval" | "missing" | "unsupported";
  keys: string[];
  permissions: Record<string, boolean>;
  settings: Config;
  frame: {
    state: string;
    image?: string;
    guide?: {
      prompt: string;
      step: number;
      progress: number;
      result: Partial<Profile> | null;
    };
    cursor?: number[];
    event?: string;
    error?: string;
    fps?: number;
    latency?: number;
    p95?: number;
    hands?: { label: string; pose: string }[];
  };
};
const paths = [
  "95,204 65,169 42,150 24,127 13,105",
  "95,204 76,102 68,68 63,40 60,19",
  "95,204 108,94 108,57 108,27 108,6",
  "95,204 139,104 145,68 149,44 153,24",
  "95,204 165,121 178,98 187,80 194,65",
];
function Standby() {
  return (
    <svg width="146" height="148" viewBox="0 0 210 220" aria-hidden="true">
      <g fill="none" stroke="#3c928a" strokeWidth="2">
        <path d="M42 150L76 102 108 94 139 104 165 121" />
        {paths.map((path) => (
          <polyline key={path} points={path} />
        ))}
      </g>
      {paths
        .flatMap((p) => p.split(" "))
        .map((s, i) => {
          let [x, y] = s.split(",");
          return <circle key={i} cx={x} cy={y} r="4" fill="#79e8cd" />;
        })}
    </svg>
  );
}
const sections = [
  ["General", SlidersHorizontal],
  ["Camera & cursor", Video],
  ["Motion & calibration", Hand],
  ["Permissions", ShieldCheck],
] as const;
type Section = (typeof sections)[number][0];

function App() {
  const [data, set] = useState<Snapshot>(),
    [prefs, tab] = useState(false),
    [section, selectSection] = useState<Section>("General"),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    let cancelled = false,
      fetching = false,
      pending = false;
    let timer = 0;
    async function refresh() {
      if (cancelled || document.hidden) return;
      if (fetching) {
        pending = true;
        return;
      }
      fetching = true;
      window.clearTimeout(timer);
      try {
        const snapshot = await invoke<Snapshot>("status");
        if (!cancelled) set(snapshot);
      } catch (e) {
        if (!cancelled) fail(String(e));
      } finally {
        fetching = false;
        if (!cancelled) {
          // Fallback for process exit, tray changes and permissions when idle.
          timer = window.setTimeout(refresh, pending ? 0 : 500);
          pending = false;
        }
      }
    }
    const frames = new Channel<null>();
    frames.onmessage = () => {
      if (!prefs) void refresh();
    };
    void invoke("watch_frames", { frames })
      .then(refresh)
      .catch((e) => fail(String(e)));
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [prefs]);
  async function call(name: string, args: Record<string, unknown>) {
    wait(true);
    fail("");
    try {
      await invoke(name, args);
      set(await invoke<Snapshot>("status"));
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  if (!data)
    return (
      <main className={prefs ? "" : "tracking"}>
        {error || "Connecting to Argus…"}
      </main>
    );
  const { frame: f, settings: c, keys, permissions } = data,
    off = ["off", "error"].includes(f.state),
    active = ["active", "arming"].includes(f.state),
    safe = keys.length === 2;
  const missing = [
    !permissions.Accessibility && "Accessibility",
    !permissions.ListenEvent && "Input Monitoring",
  ]
    .filter(Boolean)
    .join(" and ");
  const profile = c.profiles[c.selected],
    guide = f.guide;
  const change = (patch: Partial<Profile>) => ({
    ...c,
    profiles: c.profiles.map((p, i) =>
      i === c.selected ? { ...p, ...patch } : p,
    ),
  });
  async function save() {
    if (!guide?.result) return;
    wait(true);
    fail("");
    try {
      await invoke("control", { action: "stop" });
      await invoke("configure", { value: change(guide.result) });
      set(await invoke<Snapshot>("status"));
      selectSection("Motion & calibration");
      tab(true);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const update = (patch: Partial<Config>) =>
    call("configure", { value: { ...c, ...patch } });
  const loginRegistered = data.login === "enabled" || data.login === "approval";
  const menuBar = c.menuBarOnly || loginRegistered;
  const alternate = c.shortcuts === "alternate";
  const shortcutChanged =
    safe && alternate !== keys.includes("Command+Option+G");
  const action = (action: string) => call("control", { action });
  return (
    <>
      <header>
        <b>
          <img width="38" src={icon} />
          ARGUS
        </b>
        <nav>
          <button className={!prefs ? "chosen" : ""} onClick={() => tab(false)}>
            <Scan />
            Tracking
          </button>
          <button className={prefs ? "chosen" : ""} onClick={() => tab(true)}>
            <Settings2 />
            Settings
          </button>
        </nav>
        <small>
          <ShieldCheck />
          On device
        </small>
      </header>
      <main className={prefs ? "" : "tracking"}>
        <section className="title">
          <h1>
            {prefs
              ? "Settings"
              : guide
                ? "Calibrate profile " + (c.selected + 1)
                : "Hand tracking"}
          </h1>
          <span className={"badge " + (off ? "" : "on")}>
            ● &nbsp;{f.state === "off" ? "Camera off" : f.state}
          </span>
        </section>
        {(error || f.error || !safe) && (
          <aside role="alert">
            {error ||
              f.error ||
              "Global shortcut unavailable. Resolve the shortcut conflict and reopen Argus to enable mouse control."}
          </aside>
        )}
        {permissions.pending && missing && (
          <aside role="alert">
            Argus needs {missing} for mouse control. After a rebuild, macOS may
            still list an older copy.{" "}
            <button
              className="inline-link"
              onClick={() => {
                selectSection("Permissions");
                tab(true);
              }}
            >
              Review permissions
            </button>
          </aside>
        )}
        {prefs ? (
          <div className="preferences">
            <nav aria-label="Settings sections">
              {sections.map(([name, Icon]) => (
                <button
                  key={name}
                  aria-current={section === name ? "page" : undefined}
                  onClick={() => selectSection(name)}
                >
                  <Icon />
                  {name}
                </button>
              ))}
              <p>Settings save automatically on this Mac.</p>
            </nav>
            <div className="settings-body">
              {!off && section !== "Permissions" && (
                <div className="settings-notice">
                  <span>
                    Stop the camera to change tracking, profiles or shortcuts.
                  </span>
                  <button disabled={busy} onClick={() => action("stop")}>
                    Stop camera
                  </button>
                </div>
              )}
              {section === "General" && (
                <>
                  <article>
                    <h2>App behavior</h2>
                    <label className="option">
                      <span>
                        Launch at login
                        <span className="hint">
                          {data.login === "unsupported"
                            ? "Requires macOS 13 or later."
                            : "Open Argus in the menu bar when you sign in to this Mac. The camera stays off until you start tracking."}
                        </span>
                      </span>
                      <input
                        type="checkbox"
                        role="switch"
                        aria-label="Launch at login"
                        checked={loginRegistered}
                        disabled={busy || data.login === "unsupported"}
                        onChange={(e) =>
                          call("set_login", { enable: e.target.checked })
                        }
                      />
                    </label>
                    {data.login === "approval" && (
                      <p role="status" className="login-notice">
                        Allow Argus in macOS Login Items to finish setup.
                      </p>
                    )}
                    {data.login === "missing" && (
                      <p role="status" className="login-notice">
                        macOS could not find this login item. Check the current
                        Argus.app in Login Items.
                      </p>
                    )}
                    {data.login !== "unsupported" && (
                      <button
                        className="inline-link"
                        onClick={() => call("open_login_items", {})}
                      >
                        Open Login Items <ExternalLink />
                      </button>
                    )}
                    <label className="option">
                      <span>
                        Menu bar mode
                        <span className="hint">
                          {loginRegistered
                            ? "Launch at login keeps menu bar mode on. Turn off Launch at login to change this preference."
                            : "Start in the menu bar and hide the Dock icon when you close the window."}
                        </span>
                      </span>
                      <input
                        type="checkbox"
                        role="switch"
                        aria-label="Menu bar mode"
                        checked={menuBar}
                        disabled={busy || loginRegistered}
                        onChange={(e) =>
                          update({ menuBarOnly: e.target.checked })
                        }
                      />
                    </label>
                    <p className="tip">
                      With the window closed in menu bar mode, the control
                      shortcut starts tracking or stops the camera. Choose Open
                      Argus from the menu bar to return.
                    </p>
                    <button
                      className="inline-link"
                      disabled={busy}
                      onClick={() => call("restore_menu_icon", {})}
                    >
                      Restore menu bar icon
                    </button>
                    <p className="tip">
                      If the icon is still hidden, check System Settings → Menu
                      Bar → Allow in the Menu Bar.
                    </p>
                  </article>
                  <article>
                    <h2>Keyboard shortcuts</h2>
                    <label>
                      Shortcut set
                      <select
                        disabled={!off || busy}
                        value={c.shortcuts}
                        onChange={(e) => update({ shortcuts: e.target.value })}
                      >
                        <option value="standard">Standard</option>
                        <option value="alternate">Alternate</option>
                      </select>
                    </label>
                    <div className="line">
                      Toggle mouse control{" "}
                      <kbd>{alternate ? "⌘ ⌥ G" : "⌘ ⇧ G"}</kbd>
                    </div>
                    <div className="line">
                      Emergency stop{" "}
                      <kbd>{alternate ? "⌘ ⌥ K" : "⌘ ⇧ Esc"}</kbd>
                    </div>
                    <p className="tip">
                      {shortcutChanged
                        ? "Quit and reopen Argus to activate the selected shortcuts."
                        : "Shortcut changes take effect after you quit and reopen Argus."}
                    </p>
                  </article>
                </>
              )}
              {section === "Camera & cursor" && (
                <>
                  <article>
                    <h2>Camera</h2>
                    <p>These settings apply to all three motion profiles.</p>
                    <label>
                      Camera index
                      <select
                        disabled={!off || busy}
                        value={c.camera}
                        onChange={(e) =>
                          update({ camera: Number(e.target.value) })
                        }
                      >
                        {Array.from({ length: 10 }, (_, i) => (
                          <option key={i} value={i}>
                            Camera {i}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Target frame rate
                      <select
                        disabled={!off || busy}
                        value={c.fps}
                        onChange={(e) =>
                          update({ fps: Number(e.target.value) })
                        }
                      >
                        {[15, 30, 60].map((fps) => (
                          <option key={fps} value={fps}>
                            {fps} FPS
                          </option>
                        ))}
                      </select>
                    </label>
                  </article>
                  <article>
                    <h2>Cursor</h2>
                    <label>
                      Movement mode
                      <select
                        disabled={!off || busy}
                        value={c.mode}
                        onChange={(e) => update({ mode: e.target.value })}
                      >
                        <option value="absolute">Absolute</option>
                        <option value="relative">Relative</option>
                      </select>
                    </label>
                    <p className="tip">
                      {c.mode === "absolute"
                        ? "Your fingertip position maps directly to the display using your calibrated region."
                        : "The pointer moves from its current position as your hand moves."}
                    </p>
                  </article>
                </>
              )}
              {section === "Motion & calibration" && (
                <Motion
                  index={c.selected}
                  profile={profile}
                  disabled={!off || busy}
                  select={(selected) => update({ selected })}
                  update={(patch) =>
                    call("configure", { value: change(patch) })
                  }
                  begin={() => {
                    tab(false);
                    action("calibrate");
                  }}
                />
              )}
              {section === "Permissions" && (
                <article>
                  <h2>macOS permissions</h2>
                  <p>
                    Select a permission to open Privacy &amp; Security in System
                    Settings.
                  </p>
                  {[
                    ["Camera", "Camera", "Capture video for hand tracking."],
                    [
                      "Accessibility",
                      "Accessibility",
                      "Send pointer, keyboard and media commands.",
                    ],
                    [
                      "Input Monitoring",
                      "ListenEvent",
                      "Detect Escape while control is active.",
                    ],
                  ].map(([label, kind, hint]) => (
                    <button
                      className="permission-row"
                      key={kind}
                      onClick={() => call("permission", { kind })}
                    >
                      <span>
                        {label}
                        <span className="hint">{hint}</span>
                      </span>
                      {kind in permissions && (
                        <small className={permissions[kind] ? "" : "missing"}>
                          {permissions[kind] ? "Granted" : "Not granted"}
                        </small>
                      )}
                      <ExternalLink />
                    </button>
                  ))}
                  {missing && (
                    <div className="access-help">
                      <strong>Already enabled in macOS?</strong>
                      <p>
                        Reveal the running copy of Argus. If macOS lists an old
                        copy, remove the stale entry and add this app under{" "}
                        {missing}. Quit and reopen Argus, then enable control
                        again.
                      </p>
                      <button
                        className="inline-link"
                        onClick={() => call("reveal_app", {})}
                      >
                        Show Argus.app in Finder <ExternalLink />
                      </button>
                    </div>
                  )}
                  <p className="tip">
                    Access refreshes automatically. Granting access never starts
                    mouse control.
                  </p>
                </article>
              )}
            </div>
          </div>
        ) : (
          <div className="grid">
            <div className="panel">
              <div className="feed">
                <div className="meta">
                  CAM {String(c.camera).padStart(2, "0")} &nbsp; / &nbsp;
                  MIRRORED
                </div>
                {f.image ? (
                  <img
                    className={guide ? "video calibration" : "video"}
                    alt="Local mirrored hand tracking"
                    src={"data:image/jpeg;base64," + f.image}
                  />
                ) : (
                  <>
                    <Standby />
                    <h2>{off ? "Ready to track" : "Starting camera…"}</h2>
                    <p>
                      {off
                        ? "Start the camera to see your hands here."
                        : "Loading the local hand model"}
                    </p>
                  </>
                )}
                {f.cursor && (
                  <div
                    className="cursor"
                    style={{
                      left: f.cursor[0] * 100 + "%",
                      top: f.cursor[1] * 100 + "%",
                    }}
                  />
                )}
                {f.hands?.length ? (
                  <div className="poses">
                    {f.hands
                      .map((h) => h.label + " · " + h.pose)
                      .join("   /   ")}
                  </div>
                ) : null}
              </div>
              <footer>
                <span>
                  <Hand />
                  Hands <strong>{f.hands?.length ?? "—"}</strong>
                </span>
                <span>
                  <Activity />
                  FPS <strong>{f.fps || "—"}</strong>
                </span>
                <span>
                  <Clock3 />
                  Latency{" "}
                  <strong title="Capture to detection, current and 95th percentile over up to 90 frames">
                    {f.latency ?? "—"} ms · p95 {f.p95 ?? "—"} ms
                  </strong>
                </span>
              </footer>
            </div>
            <div className="rail">
              <article>
                {f.state === "preview" && (
                  <p aria-live="polite">
                    {missing
                      ? "Access needed · " + missing
                      : "Accessibility and Input Monitoring granted"}
                  </p>
                )}
                {guide ? (
                  <>
                    <h2>
                      {guide.result
                        ? "Calibration complete"
                        : "Step " + (guide.step + 1) + " of 5"}
                    </h2>
                    <p aria-live="polite">{guide.prompt}</p>
                    <progress max={5} value={guide.step + guide.progress} />
                    <p>
                      Use one hand ({profile.hand.toLowerCase()}).{" "}
                      {guide.step === 3
                        ? "Return to pointing between taps."
                        : "Hold each position steady for 0.75 seconds."}{" "}
                      Control is disabled.
                    </p>
                    {guide.result && (
                      <button
                        className="primary"
                        disabled={busy}
                        onClick={save}
                      >
                        Save profile {c.selected + 1}
                      </button>
                    )}
                    <button
                      className="secondary"
                      onClick={() => action("stop")}
                    >
                      Cancel calibration
                    </button>
                  </>
                ) : (
                  <>
                    <h2>Session controls</h2>
                    <p>
                      {active
                        ? "Your gestures can move the system cursor."
                        : "Preview tracks hands without moving your cursor."}
                    </p>
                    <button
                      className="primary"
                      disabled={
                        busy ||
                        f.state === "starting" ||
                        (!off && !safe && !active)
                      }
                      onClick={() =>
                        action(off ? "start" : active ? "pause" : "activate")
                      }
                    >
                      {off ? <Video /> : active ? <Pause /> : <MousePointer2 />}
                      {off
                        ? "Start camera"
                        : active
                          ? "Pause control"
                          : "Enable mouse control"}
                    </button>
                    {!off && (
                      <button
                        className="secondary"
                        onClick={() => action("stop")}
                      >
                        <Power />
                        Stop camera
                      </button>
                    )}
                    <button
                      className="line"
                      onClick={() => {
                        selectSection("Motion & calibration");
                        tab(true);
                      }}
                    >
                      {filters[profile.kind]} · Profile {c.selected + 1} ·{" "}
                      {c.mode} <ChevronRight />
                    </button>
                    {off && (
                      <button
                        className="line"
                        disabled={busy}
                        onClick={() => action("calibrate")}
                      >
                        Calibrate motion <Scan />
                      </button>
                    )}
                    {f.state === "preview" && (
                      <p>
                        Simulated action · {f.event || "Point to test movement"}
                      </p>
                    )}
                  </>
                )}
              </article>
              <article>
                <h2>
                  <Keyboard />
                  Global shortcuts
                </h2>
                <div className="line">
                  Toggle mouse control{" "}
                  <kbd>
                    {keys.find((k) => k.endsWith("G"))?.includes("Option")
                      ? "⌘ ⌥ G"
                      : keys.includes("Command+Shift+G")
                        ? "⌘ ⇧ G"
                        : "Unavailable"}
                  </kbd>
                </div>
                <div className="line">
                  Emergency stop{" "}
                  <kbd>
                    {keys.includes("Command+Option+K")
                      ? "⌘ ⌥ K"
                      : keys.includes("Command+Shift+Escape")
                        ? "⌘ ⇧ Esc"
                        : "Unavailable"}
                  </kbd>
                </div>
              </article>
            </div>
          </div>
        )}
        {!prefs && (
          <p className="note">
            {menuBar
              ? "Menu bar mode is on. Closing this window keeps the current session running."
              : "Closing the window keeps Argus running."}{" "}
            Use the menu bar icon to reopen or quit.
          </p>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
