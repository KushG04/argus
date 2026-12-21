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
  camera: number;
  fps: number;
  mode: string;
};
type Snapshot = {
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
function App() {
  const [data, set] = useState<Snapshot>(),
    [prefs, tab] = useState(false),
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
  if (!data) return <main className={prefs ? "" : "tracking"}>{error || "Connecting to Argus…"}</main>;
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
      tab(true);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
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
            macOS hasn't confirmed {missing} for this copy of Argus. Check
            Settings, then enable control again.
          </aside>
        )}
        {prefs ? (
          <div className="grid settings">
            <Motion
              index={c.selected}
              profile={profile}
              disabled={!off || busy}
              select={(selected) =>
                call("configure", { value: { ...c, selected } })
              }
              update={(patch) => call("configure", { value: change(patch) })}
              begin={() => {
                tab(false);
                action("calibrate");
              }}
            />
            <div className="rail">
              <article>
                <h2>Tracking preferences</h2>
                <p>
                  {off
                    ? "Changes save automatically on this Mac."
                    : "Stop the camera to change settings."}
                </p>
                {(
                  [
                    ["camera", "Camera index", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]],
                    ["fps", "Target frame rate", [15, 30, 60]],
                    ["mode", "Cursor movement", ["absolute", "relative"]],
                    ["shortcuts", "Shortcut set", ["standard", "alternate"]],
                  ] as const
                ).map(([key, label, options]) => (
                  <label key={key}>
                    {label}
                    <select
                      disabled={!off || busy}
                      value={c[key]}
                      onChange={(e) =>
                        call("configure", {
                          value: {
                            ...c,
                            [key]:
                              key === "mode" || key === "shortcuts"
                                ? e.target.value
                                : Number(e.target.value),
                          },
                        })
                      }
                    >
                      {options.map((o) => (
                        <option key={o} value={o}>
                          {o}
                          {key === "fps" ? " FPS" : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
                <p>
                  Absolute maps your hand to the display. Relative moves from
                  the current cursor position. Shortcut changes apply after
                  relaunch. Standard uses ⌘ ⇧ G and ⌘ ⇧ Esc. Alternate uses ⌘ ⌥
                  G and ⌘ ⌥ K.
                </p>
                {!off && (
                  <button onClick={() => action("stop")}>Stop camera</button>
                )}
              </article>
              <article>
                <h2>macOS permissions</h2>
                <p>
                  Open System Settings to review access. Camera is needed for
                  tracking. Mouse control also uses Accessibility and Input
                  Monitoring.
                </p>
                {[
                  ["Camera", "Camera"],
                  ["Accessibility", "Accessibility"],
                  ["Input Monitoring", "ListenEvent"],
                ].map(([label, kind]) => (
                  <button
                    className="line"
                    key={kind}
                    onClick={() => call("permission", { kind })}
                  >
                    {label}
                    {kind in permissions && (
                      <small>
                        {permissions[kind] ? "Granted" : "Not granted"}
                      </small>
                    )}
                    <ExternalLink />
                  </button>
                ))}
                <p>
                  Access refreshes every two seconds. After granting access,
                  return to Tracking and enable control again.
                </p>
              </article>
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
                    <button className="line" onClick={() => tab(true)}>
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
        <p className="note">
          Closing the window keeps Argus running. Use the menu bar icon to
          reopen or quit.
        </p>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
