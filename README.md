# Named temporary files for Makoto

This Kamotsu library implements the named, publish-once staging operation used by the Iroha observer. It follows Rust tempfile 3.27.0’s deterministic named creation and no-clobber persistence semantics. A caller with a private, single-writer directory can reuse a known staging filename to recover after a crash.

`named_temp::publish_new` takes the staging path, destination path, and initialized prefix of a byte buffer. It creates a mode-0600 file exclusively, writes the prefix with partial-write handling, syncs and closes the file, links it into place without replacing an existing destination, and removes its staging name. The caller supplies distinct, non-aliasing staging and destination names inside its controlled directory and syncs the containing directory before acknowledging the publication.

- `Published::Complete` means the file contents were synced and the installed file has its final name.
- `Published::Refused` means the call did not install the destination. The caller can recover its own staging name under its directory lock if cleanup was interrupted.
- `Published::CleanupPending` means the destination was installed and its staging name still requires cleanup.

Add `tempfile = { path = "../tempfile" }` to the consuming package’s dependencies and enable the `io` capability. The library has no package dependencies. Its Rust correspondence is `Builder::new().prefix(name).rand_bytes(0).tempfile_in(dir)`, a synced write, and `TempPath::persist_noclobber`. An identical supplied staging and destination path is refused before creating a file, so a publication cannot expose the staging name as its intended final path.

## Conformance

Run `kamotsu test --native` in this package. Run `python3 conformance/compare.py --kamotsu /path/to/kamotsu --rust-deps /path/to/iroha/target/debug/deps` with an existing Rust build containing tempfile 3.27.0. The conformance program checks file contents, file mode, ownership of pre-existing staging names and competing publications. Its largest case uses a 32 MiB buffer.
