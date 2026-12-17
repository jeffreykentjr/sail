//! `--help` for every command: `sail COMMAND --help`, `sail COMMAND -h` and
//! `sail help COMMAND` print the command's usage and exit 0, without running
//! it. Only arguments before a `--` count, so `-- --help` still reaches
//! Verus. `sail bench` (a contributor tool, not in `sail --help`) keeps
//! delegating to `sail-bench`, which has its own. Experimental commands and
//! options run as before; `sail --help` does not list them, and their own
//! help says they are experimental.

use std::io::Write;
use std::process::{Command, ExitCode};

/// `sail verify`'s own options. Everything else goes to `cargo verus verify`.
/// The experimental `--measure-fragility` and verdict-changing `--portfolio`
/// options (docs/divergences.md) still work but are not listed.
pub(crate) const VERIFY_OPTIONS: &str = "\
SAIL OPTIONS (before --):
    --output json                 print one sail-project-result document on stdout
                                  (complete per-target reports, reused targets included)
    --background                  submit a job and print its id (`sail jobs`)
    --backend kani                experimental hand-written Kani harness checks
                                  [--harness CRATE::PATH]... [--unwind N] [--jobs N]
                                  [--project DIR] [--cargo-home DIR]
                                  [--timeout-ms 1..86400000] [--output json]
    --engine stock|interactive    engine (interactive needs `sail engine status`)
    --incremental                 deprecated, does nothing: managed verification is
                                  the default
";

/// Commands that run but are not part of the supported command set:
/// `sail --help` omits them and their own help starts with
/// [`EXPERIMENTAL_NOTE`].
pub(crate) const EXPERIMENTAL: &[&str] = &["serve", "fragility", "cache shared", "cache kani-pack"];

/// The first paragraph of every experimental command's help.
pub(crate) const EXPERIMENTAL_NOTE: &str = "\
EXPERIMENTAL: not part of Sail's supported command set. It may change or be
removed in any release.

";

/// The team-cache subcommands of `sail cache` (ADR 0017, ADR 0025).
const CACHE_SHARED: &str = "\
Share signed cache entries through a directory or HTTP(S) store
(docs/trust.md, docs/http-shared-cache.md).

USAGE:
    sail cache [--cache DIR] keygen --out FILE
    sail cache [--cache DIR] trust add FILE.pub | trust list | trust remove ID
    sail cache [--cache DIR] publish --to STORE|URL --key FILE [--token-file FILE]
               [--filter command=NAME]... [--filter solver=SHA256] [--dry-run]
    sail cache serve --store DIR [--listen IP:PORT] [--behind-tls-proxy]
    sail cache connect URL --trust FILE.pub --token-file FILE [--ca-file FILE]
    sail cache disconnect
";

/// Help for the commands whose usage is fixed text.
const HELP: &[(&str, &str)] = &[
    (
        "runtime",
        "Execute versioned raw SMT transcripts through Sail's bundled pinned Z3.

USAGE:
    sail runtime capabilities [--cache DIR | --socket CACHE_SOCKET]
    sail runtime execute --file FILE|- [--cache DIR | --socket CACHE_SOCKET]
    sail runtime prepare-temporal [--file FILE|-] [--cache DIR]
    sail runtime recheck --previous FILE --file FILE|- [--cache DIR]
    sail runtime edit-session --file FILE|-
    sail runtime symbolic-check --module MODULE --config CFG --session DIR --time-limit SECONDS
                                [--strategy symbolic|occupancy|finite-induction|source-obligations]
                                [--type-invariant NAME] [--property-proof NAME] [--max-orbits N]
                                [--layout NAME --candidate NAME --property NAME [--fresh]]
    sail runtime witness-recheck --dive FILE --module MODULE --config CFG (--trace WORD | --donor-index INDEX --property PROPERTY) --time-limit SECONDS

symbolic-check uses the linked D.I.V.E. checker for finite safety and
source induction. The session can carry predicates and proof receipts across edits.

witness-recheck replays or repairs a saved temporal counterexample and falls back
to ordinary checking on the current specification within the same deadline.

edit-session takes ordered native check requests with one deadline. It emits
ordered evidence from one isolated worker. Holds and refuted checks exit 0,
incomplete execution exits 1, and invalid input or CLI setup exits 2.

Input and output are JSON (docs/runtime.md). Complete sat/unsat transcripts
exit 0; unknown or incomplete execution exits 1; admission or setup errors
exit 2. Ctrl-C cancels and reaps active solvers. No Rust proof is implied.
Without --socket execution is embedded. --socket connects to sail serve's
runtime endpoint without starting another backend; start sail serve first.
",
    ),
    (
        "repair-check",
        "\
Focus a repair on one function, then independently verify the full target
with the optional interactive engine (docs/proof-repair.md).

USAGE:
    sail repair-check --engine interactive --package P (--lib | --bin NAME)
                      --function CRATE::PATH [--background] [--output json]
                      [CARGO VERUS VERIFY ARGS] [-- VERUS ARGS]
    sail repair-check FILE.rs --engine interactive --function CRATE::PATH
                      [--background] [--output json] [-- VERUS ARGS]

Exits 0 when the repair is accepted, 1 when it is not, 2 on a setup or
service error (SAIL3120 when the engine is not installed).
",
    ),
    (
        "engine",
        "\
Inspect or install Sail's Verus: the runtime built from Sail's Verus fork
that every verification runs, which also contains the interactive engine
used by repair-check.

USAGE:
    sail engine status [--output json]
    sail engine install|status --backend kani [--output json]
    sail engine install [--from PATH] [--output json]

Experimental Kani setup supports native Linux x86-64 and macOS arm64 and
requires Python 3.11+.
It authenticates the original tool payloads without executing their installers.
Prepare dependencies with `cargo fetch --locked` before fresh offline checks.

`install` downloads the exact pinned runtime over HTTPS using Python 3,
checks its archive digest, provenance and every runtime file, and installs
it in Sail's cache. It never replaces a conflicting or corrupt install.
`--from PATH` imports an existing validated build instead. Install the
runtime's pinned Rust toolchain with rust-src before verification.
`status` checks every runtime file against its pin. Release archives bundle
Sail's Verus, so they need no runtime download. SAIL_VERUS_BUILD names an
explicit build to use instead.
",
    ),
    (
        "explain",
        "\
Show the exact failure evidence for one function from a retained job.

USAGE:
    sail explain JOB --package-id ID --target NAME --kind lib|bin
                 --function CRATE::PATH [--obligation ID] [--output json]
",
    ),
    (
        "baseline",
        "\
Save, list and read immutable verification baselines.

USAGE:
    sail baseline save NAME --job JOB [--output json]
    sail baseline list [--output json]
    sail baseline get NAME [--output json]
",
    ),
    (
        "compare",
        "\
Compare two completed jobs, or a job against a saved baseline.

USAGE:
    sail compare BEFORE_JOB AFTER_JOB [--output json]
    sail compare JOB --baseline NAME [--output json]
",
    ),
    (
        "watch",
        "\
Re-verify a workspace or standalone Verus file 300 ms after files
stop changing. Each edit cancels the previous run. Ctrl-C stops.

USAGE:
    sail watch [--output jsonl] [CARGO VERUS VERIFY ARGS] [-- VERUS ARGS]
    sail watch FILE.rs [--output jsonl] [-- VERUS ARGS]

Standalone watch is verify-only; use sail verify for compilation or explicit output files.
",
    ),
    (
        "jobs",
        "\
Inspect, follow or cancel local verification jobs.

USAGE:
    sail jobs list [--output json]
    sail jobs status|result|cancel ID [--output json]
    sail jobs logs ID [--follow]
    sail jobs events ID [--stream S --after N] [--output json | --follow --output jsonl]
",
    ),
    (
        "mcp",
        "\
Serve verification to agents over MCP on stdin and stdout (docs/mcp.md).
Takes no arguments; run it from the project directory, for example:

    claude mcp add --transport stdio sail -- sail mcp
",
    ),
    (
        "serve",
        "\
Run the Sail cache daemon in the foreground. `sail verify` starts one on
demand, so this is only needed to watch it or to choose its settings.

USAGE:
    sail serve [--socket PATH] [--cache DIR] [--memory-bytes N]
               [--idle-timeout SECS] [--shared DIR] [--shared-timeout-ms MS]
",
    ),
    (
        "status",
        "\
Show the daemon's and the cache's state.

USAGE:
    sail status [--socket PATH] [--json]

Exits 4 when no daemon is listening.
",
    ),
    (
        "fragility",
        "\
Measure how fragile this crate's proofs are across solver seeds and query
shuffles. Opt-in; changes no verdict.

USAGE:
    sail fragility [--seeds N] [--shuffles K] [--jobs J] [--near-limit F] [--top K]
                   [--timeout-secs S] [--json | --output json] [--keep-traces DIR]
                   [--traces DIR] [--focus] [CARGO VERUS VERIFY ARGS] [-- VERUS ARGS]
",
    ),
];

fn text(command: &str) -> Option<String> {
    match command {
        "verify" => Some(format!(
            "Verify a Cargo crate with Sail's managed verification: the output, verdicts,
diagnostics and exit code of `cargo verus verify`, with Sail's solver cache in
front of Z3 and proof receipts that skip unchanged targets. Sail builds in its
own Cargo target under the Sail cache; your `target/` is never touched.

USAGE:
    sail verify [SAIL OPTIONS] [CARGO VERUS VERIFY ARGS] [-- VERUS ARGS]
    sail verify FILE.rs [SAIL OPTIONS] [-- VERUS ARGS]

{VERIFY_OPTIONS}
An explicit first positional FILE.rs verifies that file directly, without a Cargo
project. `sail watch FILE.rs` uses the same standalone workflow.

For Cargo projects, all other arguments go to `cargo verus verify`, run with Sail's own Verus
(built from Sail's Verus fork and shipped with Sail); its help follows when
that Verus is installed (`sail engine status` checks it).
"
        )),
        "cache" => Some(crate::ops::CACHE_USAGE.to_owned()),
        "cache shared" => Some(CACHE_SHARED.to_owned()),
        "new" => Some(crate::new::USAGE.to_owned()),
        "report" => Some(crate::ci_report::USAGE.to_owned()),
        "health" => Some(crate::health::USAGE.to_owned()),
        "cache kani-pack" => Some(crate::kani_cache::USAGE.to_owned()),
        "cache projects" => Some(crate::projects_cli::USAGE.to_owned()),
        _ => HELP
            .iter()
            .find(|(name, _)| *name == command)
            .map(|(_, text)| (*text).to_owned()),
    }
}

/// The help topic for a command line (`args[0]` is the command): the command,
/// or `cache projects` and the team-cache subcommands, which have help of
/// their own.
pub(crate) fn topic(args: &[String]) -> String {
    match args {
        [cache, subcommand, ..]
            if cache == "cache" && matches!(subcommand.as_str(), "projects" | "kani-pack") =>
        {
            format!("cache {subcommand}")
        }
        [cache, shared, ..]
            if cache == "cache"
                && matches!(
                    shared.as_str(),
                    "keygen" | "trust" | "publish" | "serve" | "connect" | "disconnect"
                ) =>
        {
            "cache shared".to_owned()
        }
        [command, ..] => command.clone(),
        [] => String::new(),
    }
}

/// Whether `args` (a command's arguments) ask for help before any `--`.
pub(crate) fn requested(args: &[String]) -> bool {
    args.iter()
        .take_while(|arg| arg.as_str() != "--")
        .any(|arg| arg == "--help" || arg == "-h")
}

/// Prints `command`'s help. `None` when `command` has no help of its own.
pub(crate) fn print(command: &str, out: &mut dyn Write) -> Option<ExitCode> {
    let body = text(command)?;
    if EXPERIMENTAL.contains(&command) {
        let _ = write!(out, "{EXPERIMENTAL_NOTE}");
    }
    let _ = write!(out, "{body}");
    if command == "verify"
        && let Ok(cargo_verus) = crate::verify::cargo_verus()
    {
        let _ = writeln!(out, "\n`cargo verus verify --help`:\n");
        let _ = out.flush();
        if let Ok(output) = Command::new(cargo_verus)
            .args(["verus", "verify", "--help"])
            .output()
        {
            let _ = out.write_all(&output.stdout);
        }
    }
    Some(ExitCode::SUCCESS)
}
