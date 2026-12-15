fn main() {
    // fonts are OFL (Nanum); copied next to the .slint at build time so the repo never stores them
    for f in ["NanumBarunGothic.ttf", "NanumBarunGothicBold.ttf", "NanumGothicCoding.ttf"] {
        let dst = std::path::Path::new("ui").join(f);
        if !dst.exists() { std::fs::copy(format!("/usr/share/fonts/truetype/nanum/{f}"), &dst).expect("Nanum fonts (apt install fonts-nanum)"); }
    }
    slint_build::compile_with_config("ui/main.slint", slint_build::CompilerConfiguration::new().with_style("fluent-light".into())).unwrap();
}
