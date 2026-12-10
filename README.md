# Lapin snap

This recipe builds the terminal game from upstream commit
`a6b34c93b065b2606bb7a0b1034083d96e15a741` (Cargo version 1.0.7) on core24.
It uses the Ubuntu Rust toolchain and upstream Cargo.lock with `--locked`.
The snap uses upstream Cargo version `1.0.7`; the full source commit stays pinned
in the recipe. This keeps version ordering compatible with release automation.
Grade remains `devel`.

The `home` interface lets players read their own level/campaign files and write
packed campaigns. No network interface is requested.

Build with `snapcraft`, install the resulting artifact with
`sudo snap install --dangerous ./lapin_*.snap`, then run:

```sh
python3 scripts/installed-test.py -- snap run lapin
```

The test uses temporary non-hidden files under the user's home and a fresh
application data directory. It verifies help, campaign creation, packing external
levels, MessagePack/JSON round-tripping after removing the external levels, and
PTY interaction: opening help, moving the rabbit onto grass, winning, and quitting.
It also launches the embedded campaign. Terminal transcripts and results are
retained in `test-results/`. These checks do not claim complete gameplay coverage.
CI builds, reviews and installs a strict snap in a disposable GitHub runner before
running the same tests. It never publishes or changes Store channels.
