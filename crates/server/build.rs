fn main() {
    let opencv = pkg_config::Config::new()
        .probe("opencv4")
        .expect("Install libopencv-dev");
    cc::Build::new()
        .cpp(true)
        .std("c++17")
        .file("../../vision/bridge.cpp")
        .includes(opencv.include_paths)
        .compile("kart_vision");
    println!("cargo:rerun-if-changed=../../vision/bridge.cpp");
}
