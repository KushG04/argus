use serde_json::{json, Value};

pub fn migrate(mut config: Value) -> Value {
    if config.is_object() && config.get("profiles").is_none() {
        let base = json!({"kind":"one-euro","alpha":0.4,"beta":5,"sensitivity":1.5,
            "hand":"Either","bounds":[0.12,0.12,0.88,0.88],"pinch":0.27,"release":0.43});
        config["profiles"] = json!([base, base, base]);
        config["selected"] = json!(0);
    }
    if config.is_object() && !config["menuBarOnly"].is_boolean() {
        config["menuBarOnly"] = json!(false);
    }
    config
}

pub fn validate(config: &Value) -> Result<&Value, String> {
    let profiles = config["profiles"]
        .as_array()
        .filter(|a| a.len() == 3)
        .ok_or("Expected three profiles")?;
    let index = config["selected"].as_u64().ok_or("Invalid profile index")?;
    for p in profiles {
        let obj = p.as_object().ok_or("Invalid motion profile")?;
        if obj.keys().any(|k| {
            !matches!(
                k.as_str(),
                "kind"
                    | "hand"
                    | "alpha"
                    | "beta"
                    | "sensitivity"
                    | "bounds"
                    | "pinch"
                    | "release"
                    | "neutral"
            )
        }) || !matches!(
            p["kind"].as_str(),
            Some("raw" | "ema" | "kalman" | "one-euro")
        ) || !matches!(p["hand"].as_str(), Some("Either" | "Left" | "Right"))
        {
            return Err("Invalid motion option".into());
        }
        for (key, min, max) in [
            ("sensitivity", 0.5, 3.),
            ("alpha", 0.1, 1.),
            ("beta", 0., 20.),
            ("pinch", 0.05, 0.45),
            ("release", 0.15, 0.7),
        ] {
            if !p[key].as_f64().is_some_and(|x| (min..=max).contains(&x)) {
                return Err(format!("Invalid {key}"));
            }
        }
        if p["pinch"].as_f64() >= p["release"].as_f64() {
            return Err("Release must exceed pinch".into());
        }
        for (key, len) in [("bounds", 4), ("neutral", 2)] {
            if key == "neutral" && p.get(key).is_none() {
                continue;
            }
            let values = p[key]
                .as_array()
                .filter(|a| a.len() == len)
                .ok_or("Invalid calibration")?;
            if values
                .iter()
                .any(|v| !v.as_f64().is_some_and(|x| (0.0..=1.0).contains(&x)))
            {
                return Err("Invalid coordinate".into());
            }
            if key == "bounds"
                && (0..2)
                    .any(|i| values[i + 2].as_f64().unwrap() - values[i].as_f64().unwrap() < 0.2)
            {
                return Err("Region too small".into());
            }
        }
    }
    profiles
        .get(index as usize)
        .ok_or_else(|| "Invalid profile index".into())
}

#[test]
fn migration_and_validation() {
    let mut c = migrate(json!({"camera":2,"shortcuts":"alternate"}));
    assert_eq!(c["menuBarOnly"], false);
    c["menuBarOnly"] = json!(true);
    assert_eq!(migrate(c.clone()), c);
    assert_eq!(c["camera"], 2);
    assert_eq!(c["shortcuts"], "alternate");
    assert_eq!(validate(&c).unwrap()["kind"], "one-euro");
    c["profiles"][2]["bounds"] = json!([0.7, 0.1, 0.6, 0.9]);
    assert!(validate(&c).is_err());
    c["profiles"][2] = c["profiles"][0].clone();
    c["selected"] = json!(3);
    assert!(validate(&c).is_err());
}
