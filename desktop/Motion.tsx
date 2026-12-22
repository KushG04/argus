export type Profile = {
  kind: string;
  hand: string;
  alpha: number;
  beta: number;
  sensitivity: number;
  bounds: number[];
  pinch: number;
  release: number;
  neutral?: number[];
};
export const filters: Record<string, string> = {
  "one-euro": "One Euro",
  ema: "EMA",
  kalman: "Kalman",
  raw: "Raw",
};
export function Motion({
  profile: p,
  index,
  disabled,
  select,
  update,
  begin,
}: {
  profile: Profile;
  index: number;
  disabled: boolean;
  select: (i: number) => void;
  update: (changes: Partial<Profile>) => void;
  begin: () => void;
}) {
  return (
    <article>
      <h2>Motion & calibration</h2>
      <p>Adjust movement and tap detection for the selected profile.</p>
      <fieldset disabled={disabled}>
        <label>
          Motion profile
          <select
            value={index}
            onChange={(e) => select(Number(e.target.value))}
          >
            {[0, 1, 2].map((i) => (
              <option key={i} value={i}>
                Profile {i + 1}
              </option>
            ))}
          </select>
        </label>
        <label>
          Control hand
          <select
            value={p.hand}
            onChange={(e) => update({ hand: e.target.value })}
          >
            {["Either", "Left", "Right"].map((h) => (
              <option key={h}>{h}</option>
            ))}
          </select>
        </label>
        <label>
          Smoothing
          <select
            value={p.kind}
            onChange={(e) => update({ kind: e.target.value })}
          >
            {Object.entries(filters).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Sensitivity
          <select
            value={p.sensitivity}
            onChange={(e) => update({ sensitivity: Number(e.target.value) })}
          >
            {[0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3].map((v) => (
              <option key={v} value={v}>
                {v}×
              </option>
            ))}
          </select>
        </label>
        {p.kind === "ema" && (
          <label>
            EMA weight
            <select
              value={p.alpha}
              onChange={(e) => update({ alpha: Number(e.target.value) })}
            >
              {[0.1, 0.2, 0.4, 0.6, 0.8, 1].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        )}
        {p.kind === "one-euro" && (
          <label>
            Speed response
            <select
              value={p.beta}
              onChange={(e) => update({ beta: Number(e.target.value) })}
            >
              {[1, 3, 5, 8, 12, 16].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        )}
        <h3>Calibration</h3>
        <p>
          {p.neutral ? "Calibrated" : "Default region"} ·{" "}
          {Math.round((p.bounds[2] - p.bounds[0]) * 100)}% ×{" "}
          {Math.round((p.bounds[3] - p.bounds[1]) * 100)}% of frame
          <br />
          Pinch {p.pinch.toFixed(2)} · Release {p.release.toFixed(2)}
        </p>
        <div className="profile-actions">
          <button className="primary" onClick={begin}>
            Calibrate profile {index + 1}
          </button>
          <button
            className="secondary"
            onClick={() =>
              update({
                bounds: [0.12, 0.12, 0.88, 0.88],
                neutral: undefined,
                pinch: 0.27,
                release: 0.43,
              })
            }
          >
            Reset region and pinch
          </button>
        </div>
      </fieldset>
    </article>
  );
}
