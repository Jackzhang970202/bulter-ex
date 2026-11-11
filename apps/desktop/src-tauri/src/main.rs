use std::process::Command;

fn main() {
    tauri::Builder::default()
        .setup(|_app| {
            // The packaged sidecar may be named run.py or knowlens-server.exe.
            let candidates = ["run.py", "knowlens-server.exe"];
            for name in candidates {
                if Command::new(name).spawn().is_ok() {
                    break;
                }
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running KnowLens desktop");
}
