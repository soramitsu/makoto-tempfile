//! Publish the same deterministic temporary-file transaction with Rust tempfile 3.27.0.
use std::{
    env,
    io::{self, Write},
    path::Path,
    process::ExitCode,
};

fn publish(staging: &Path, destination: &Path, size: usize) -> io::Result<()> {
    if size > 32 * 1024 * 1024 {
        return Err(io::Error::other("workspace exceeded"));
    }
    let mut file = tempfile::Builder::new()
        .prefix(staging.file_name().unwrap())
        .rand_bytes(0)
        .tempfile_in(staging.parent().unwrap())?;
    let pattern: Vec<u8> = (0..size).map(|i| (i ^ (i >> 8)) as u8).collect();
    file.write_all(&pattern)?;
    file.as_file().sync_all()?;
    file.into_temp_path().persist_noclobber(destination)?;
    Ok(())
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).collect();
    assert_eq!(args.len(), 3);
    let n = args[2].to_str().unwrap().parse().unwrap();
    if publish(Path::new(&args[0]), Path::new(&args[1]), n).is_ok() {
        ExitCode::SUCCESS
    } else {
        ExitCode::FAILURE
    }
}
