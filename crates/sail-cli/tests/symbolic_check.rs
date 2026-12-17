//! Exercise the linked symbolic evaluator with no external checker on PATH.
#![cfg(unix)]

use serde_json::Value;
use std::fs;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::PathBuf;
use std::process::{Command, Output};

const STEPS: &str = r"---- MODULE M ----
VARIABLE x
TypeInvariant == x \in {0, 1, 2}
Init == x = 0
Next == x' = IF x = 0 THEN 1 ELSE 0
Safe == x # 2
====
";
const CONFIG: &str = "INIT Init\nNEXT Next\nINVARIANT TypeInvariant Safe\n";
const MACHINES: &str = r#"---- MODULE M ----
CONSTANT Ids
VARIABLE mode
TypeInvariant == mode \in [Ids -> {"off","on"}]
Init == mode = [i \in Ids |-> "off"]
Next == \E i \in Ids : mode' = [mode EXCEPT ![i] = "on"]
AllOff == \A i \in Ids : mode[i] = "off"
====
"#;
const POPULATION: &str = "CONSTANT Ids = {a,b}\nINIT Init\nNEXT Next\nINVARIANT TypeInvariant\n";
const SOURCE: &[&str] = &[
    "--strategy",
    "source-obligations",
    "--layout",
    "TypeInvariant",
    "--candidate",
    "Safe",
    "--property",
    "Safe",
];

type Test<T = ()> = Result<T, Box<dyn std::error::Error>>;

struct Session(PathBuf);

impl Session {
    fn new(name: &str, source: &str, config: &str) -> Test<Self> {
        let session =
            Self(std::env::temp_dir().join(format!("sail-symbolic-{name}-{}", std::process::id())));
        fs::create_dir(&session.0)?;
        fs::write(session.0.join("M.tla"), source)?;
        fs::write(session.0.join("M.cfg"), config)?;
        let key = session.0.join("proof.key");
        fs::write(&key, [7; 32])?;
        fs::set_permissions(key, fs::Permissions::from_mode(0o600))?;
        Ok(session)
    }

    fn invoke(&self, options: &[&str]) -> Test<Output> {
        Ok(Command::new(env!("CARGO_BIN_EXE_sail"))
            .current_dir(&self.0)
            .env_clear()
            .env("PATH", "")
            .env("HOME", &self.0)
            .env("DIVE_SYMBOLIC_PROOF_KEY", self.0.join("proof.key"))
            .args([
                "runtime",
                "symbolic-check",
                "--module",
                "M.tla",
                "--config",
                "M.cfg",
                "--session",
                "session",
                "--time-limit",
                "10",
            ])
            .args(options)
            .output()?)
    }

    fn check(&self, options: &[&str], status: i32) -> Test<Value> {
        let output = self.invoke(options)?;
        assert_eq!(output.status.code(), Some(status), "{output:?}");
        Ok(serde_json::from_slice(&output.stdout)?)
    }

    fn candidate(&self, name: &str) -> PathBuf {
        self.0.join("session").join(name)
    }

    fn no_staging_files(&self) -> Test {
        for entry in fs::read_dir(self.0.join("session"))? {
            assert!(
                !entry?.file_name().to_string_lossy().ends_with(".tmp"),
                "symbolic stage leaked"
            );
        }
        Ok(())
    }
}

impl Drop for Session {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn only_a_complete_search_publishes_and_a_receiver_proves_again() -> Test {
    let session = Session::new("search", STEPS, CONFIG)?;
    let candidate = session.candidate("sail-symbolic-predicate-v1.json");
    let search = session.check(&[], 0)?;
    assert_eq!(search["verdict"], "success");
    assert_eq!(search["distinct"], 2);
    assert_eq!(search["generated"], 3);
    assert_eq!(search["depth"], 2);
    let established = fs::read(&candidate)?;

    let proof = session.check(&[], 0)?;
    assert_eq!(proof["proof"], "inductive-safety");
    assert!(proof.get("distinct").is_none());
    assert_eq!(fs::read(&candidate)?, established);

    // The saved predicate belongs to a prior program and cannot authorize
    // the new run. The engine's independent replay checks the new witness.
    fs::write(
        session.0.join("M.tla"),
        STEPS.replace("IF x = 0 THEN 1 ELSE 0", "2"),
    )?;
    let finding = session.check(&[], 1)?;
    assert_eq!(finding["trace_validated"], true);
    assert_eq!(finding["ending"]["name"], "Safe");
    assert!(finding["trace"]["states"].is_array());
    assert_eq!(fs::read(&candidate)?, established);

    // A corrupt hypothesis must not block a fresh, successful search.
    fs::write(session.0.join("M.tla"), STEPS)?;
    fs::write(&candidate, b"corrupt")?;
    assert_eq!(session.check(&[], 0)?["verdict"], "success");
    assert_ne!(fs::read(candidate)?, b"corrupt");
    session.no_staging_files()
}

#[test]
fn occupancy_reports_exact_counts_and_rechecks_a_portable_predicate() -> Test {
    let session = Session::new("occupancy", MACHINES, POPULATION)?;
    let options = ["--strategy", "occupancy", "--max-orbits", "100"];
    let candidate = session.candidate("sail-occupancy-predicate-v1.json");
    let search = session.check(&options, 0)?;
    assert_eq!(search["format"], "dive-occupancy-report-v1");
    assert_eq!(search["distinct"], 4);
    assert_eq!(search["distinct_decimal"], "4");
    assert_eq!(search["generated"], 9);
    assert_eq!(search["generated_decimal"], "9");
    let saved = fs::read(&candidate)?;
    let proof = session.check(&options, 0)?;
    assert_eq!(proof["proof"], "inductive-safety");
    assert!(proof.get("occupancies").is_none());
    fs::write(
        session.0.join("M.cfg"),
        format!("{POPULATION}INVARIANT AllOff\n"),
    )?;
    let finding = session.check(&options, 1)?;
    assert_eq!(finding["trace_validated"], true);
    assert_eq!(finding["ending"]["name"], "AllOff");
    assert_eq!(fs::read(candidate)?, saved);
    session.no_staging_files()
}

#[test]
fn finite_induction_and_named_property_proofs_have_no_graph_counts() -> Test {
    let session = Session::new("proofs", STEPS, CONFIG)?;
    let finite = ["--strategy", "finite-induction"];
    for _ in 0..2 {
        let proof = session.check(&finite, 0)?;
        assert_eq!(proof["format"], "dive-finite-induction-report-v1");
        assert_eq!(proof["proof"], "inductive-safety");
        assert!(proof.get("distinct").is_none());
    }
    let named = ["--property-proof", "Safe"];
    let scoped = session.candidate("sail-named-property-predicate-v1.json");
    let proof = session.check(&named, 0)?;
    assert_eq!(proof["format"], "dive-property-proof-v1");
    assert_eq!(proof["property"], "Safe");
    assert_eq!(proof["proof"], "inductive-safety");
    assert!(proof.get("distinct").is_none());
    let warm = session.check(&named, 0)?;
    assert!(warm["reused_obligations"].as_u64().is_some_and(|n| n > 0));
    let mut receipt: Value = serde_json::from_slice(&fs::read(&scoped)?)?;
    // Solver identity is part of the signed context digest. A foreign
    // context makes every obligation miss while the predicate is rechecked.
    receipt["closure_receipt"]["context"] = Value::from("0".repeat(64));
    fs::write(&scoped, serde_json::to_vec(&receipt)?)?;
    let renewed = session.check(&named, 0)?;
    assert_eq!(renewed["proof"], "inductive-safety");
    assert_eq!(renewed["reused_obligations"], 0);
    session.no_staging_files()
}

#[test]
fn source_obligations_bind_current_source_and_leave_a_fresh_route() -> Test {
    let session = Session::new("source", STEPS, CONFIG)?;
    let digest = sail_api::temporal::sha256(CONFIG.as_bytes());
    let cached = session.candidate(&format!("sail-source-obligations-v1-{digest}.json"));
    let first = session.check(SOURCE, 0)?;
    assert_eq!(first["format"], "dive-source-obligations-v1");
    assert_eq!(first["result"], "proved");
    assert_eq!(first["backend"], "bdd");
    assert_eq!(first["config_sha256"], digest);
    assert_eq!(
        first["module_sha256"],
        sail_api::temporal::sha256(STEPS.as_bytes())
    );
    assert_eq!(first["retained"], 0);
    let warm = session.check(SOURCE, 0)?;
    assert!(warm["retained"].as_u64().is_some_and(|n| n > 0), "{warm}");
    let prior = fs::read(&cached)?;
    let fresh = [SOURCE, &["--fresh"]].concat();
    assert_eq!(session.check(&fresh, 0)?["retained"], 0);
    assert_eq!(fs::read(&cached)?, prior);

    let model = session.0.join("M.tla");
    let import = session.0.join("Rules.tla");
    fs::write(&import, "---- MODULE Rules ----\nX == 0\n====\n")?;
    let moved = session.0.join("other");
    fs::create_dir(&moved)?;
    let source = moved.join("M.tla");
    fs::write(
        &source,
        STEPS
            .replace("VARIABLE x", "EXTENDS Rules\nVARIABLE x")
            .replace("Init == x = 0", "Init == x = X"),
    )?;
    fs::remove_file(&model)?;
    symlink(&source, &model)?;
    assert_eq!(session.check(&fresh, 0)?["result"], "proved");
    fs::write(&import, "---- MODULE Rules ----\nX == 2\n====\n")?;
    assert_eq!(session.check(SOURCE, 2)?["result"], "inconclusive");
    assert_eq!(fs::read(&cached)?, prior);

    fs::remove_file(&model)?;
    symlink(&cached, &model)?;
    let alias = session.invoke(SOURCE)?;
    assert_eq!(alias.status.code(), Some(2), "{alias:?}");
    assert!(String::from_utf8_lossy(&alias.stderr).contains("receipt aliases an input"));
    assert_eq!(fs::read(&cached)?, prior);
    fs::remove_file(&model)?;
    assert!(Command::new("mkfifo").arg(&model).status()?.success());
    let fifo = session.invoke(&fresh)?;
    assert_eq!(fifo.status.code(), Some(2), "{fifo:?}");
    assert!(String::from_utf8_lossy(&fifo.stderr).contains("input must be a regular file"));
    session.no_staging_files()
}

#[test]
fn old_worker_options_and_incomplete_source_requests_are_usage_errors() -> Test {
    let session = Session::new("usage", STEPS, CONFIG)?;
    for options in [
        &["--dive", "external-dive"][..],
        &["--backend", "z3"][..],
        &["--strategy", "source-obligations", "--fresh"][..],
    ] {
        let output = session.invoke(options)?;
        assert_eq!(output.status.code(), Some(2), "{output:?}");
        assert!(String::from_utf8_lossy(&output.stderr).contains("SAIL6101"));
    }
    Ok(())
}
