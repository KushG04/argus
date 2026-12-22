fn main() {
    println!("cargo:rerun-if-changed=src/login.m");
    cc::Build::new()
        .file("src/login.m")
        .flag("-fobjc-arc")
        .compile("argus_login");
    println!("cargo:rustc-link-lib=framework=ServiceManagement");
    tauri_build::build()
}
