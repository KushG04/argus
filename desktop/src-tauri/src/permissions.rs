// Only explicit control activation may request access. Settings reads are passive.
use serde_json::{json, Value};
use std::ffi::c_void;
use std::time::{Duration, Instant};

type Ref = *const c_void;

#[link(name = "ApplicationServices", kind = "framework")]
extern "C" {
    fn AXIsProcessTrusted() -> bool;
    fn AXIsProcessTrustedWithOptions(options: Ref) -> bool;
    static kAXTrustedCheckOptionPrompt: Ref;
}
#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    fn CGPreflightListenEventAccess() -> bool;
    fn CGRequestListenEventAccess() -> bool;
}
#[link(name = "CoreFoundation", kind = "framework")]
extern "C" {
    static kCFBooleanTrue: Ref;
    fn CFDictionaryCreate(
        allocator: Ref,
        keys: *const Ref,
        values: *const Ref,
        count: isize,
        key_callbacks: Ref,
        value_callbacks: Ref,
    ) -> Ref;
    fn CFRelease(value: Ref);
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Access {
    accessibility: bool,
    monitoring: bool,
}

fn read() -> Access {
    // Both preflight functions take no arguments and show no dialogs.
    unsafe {
        Access {
            accessibility: AXIsProcessTrusted(),
            monitoring: CGPreflightListenEventAccess(),
        }
    }
}

impl Access {
    fn granted(self) -> bool {
        self.accessibility && self.monitoring
    }
}

// Only cache for displaying status. Every activation checks macOS again.
#[derive(Default)]
pub struct Permissions {
    snapshot: Option<(Instant, Access)>,
    pending: bool,
}

impl Permissions {
    fn publish(&mut self, access: Access) {
        self.snapshot = Some((Instant::now(), access));
        if access.granted() {
            self.pending = false;
        }
    }

    pub fn status(&mut self) -> Value {
        let access = match self.snapshot {
            Some((stamp, access)) if stamp.elapsed() < Duration::from_secs(2) => access,
            _ => {
                let access = read();
                self.publish(access);
                access
            }
        };
        json!({"Accessibility": access.accessibility, "ListenEvent": access.monitoring,
            "pending": self.pending})
    }

    pub fn clear_notice(&mut self) {
        self.pending = false;
    }

    pub fn activate(&mut self) -> bool {
        self.check(
            || {
                let first = read();
                if first.granted() {
                    return first;
                }
                // Confirm a negative preflight before issuing a system prompt.
                std::thread::sleep(Duration::from_millis(80));
                read()
            },
            request_missing,
        )
    }

    fn check(&mut self, mut probe: impl FnMut() -> Access, prompt: impl FnOnce(Access)) -> bool {
        let access = probe();
        if access.granted() {
            self.publish(access);
            return true;
        }
        prompt(access);
        self.pending = true;
        // A prompt can complete asynchronously. Refresh the display, but
        // never start dispatch from a permission dialog or a background poll.
        self.publish(probe());
        false
    }
}

fn request_missing(access: Access) {
    if !access.accessibility {
        unsafe {
            // Keys and values are system constants with process lifetime. Only the
            // temporary dictionary is owned by Argus.
            let null = std::ptr::null();
            let options = CFDictionaryCreate(
                null,
                &kAXTrustedCheckOptionPrompt,
                &kCFBooleanTrue,
                1,
                null,
                null,
            );
            if !options.is_null() {
                AXIsProcessTrustedWithOptions(options);
                CFRelease(options);
            }
        }
    }
    if !access.monitoring {
        unsafe {
            CGRequestListenEventAccess();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const BOTH: Access = Access {
        accessibility: true,
        monitoring: true,
    };

    #[test]
    fn activation_rechecks_despite_cached_grants() {
        for accessibility in [false, true] {
            for monitoring in [false, true] {
                let current = Access {
                    accessibility,
                    monitoring,
                };
                let mut state = Permissions::default();
                state.publish(BOTH);
                let mut prompt = None;
                assert_eq!(
                    state.check(|| current, |a| prompt = Some(a)),
                    current.granted()
                );
                assert_eq!(prompt, (!current.granted()).then_some(current));
                let status = state.status();
                assert_eq!(status["Accessibility"], accessibility);
                assert_eq!(status["ListenEvent"], monitoring);
                assert_eq!(status["pending"], !current.granted());
            }
        }
    }

    #[test]
    fn approval_clears_warning_but_requires_fresh_activation() {
        let mut state = Permissions::default();
        let missing = Access {
            accessibility: false,
            monitoring: false,
        };
        let mut reads = [missing, BOTH].into_iter();
        assert!(!state.check(|| reads.next().unwrap(), |_| {}));
        assert_eq!(state.status()["pending"], false);
        assert!(state.check(|| BOTH, |_| panic!("unexpected prompt")));
    }
}
