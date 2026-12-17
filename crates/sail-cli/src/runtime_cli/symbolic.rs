//! Recheck portable predicates with the linked D.I.V.E. engine.
use sail_dive::symbolic as dive;
use serde::{Deserialize, Deserializer};
use serde_json::value::RawValue;
use std::collections::BTreeMap;
use std::fs;
use std::io::Write;
use std::num::NonZeroU64;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, RecvTimeoutError};

use super::external_dive as process;
use std::time::{Duration, Instant};

pub(super) const USAGE: &str = "sail runtime symbolic-check --session DIR --module MODULE --config CFG --time-limit SECONDS [--type-invariant NAME] [--property-proof NAME] [--strategy symbolic|occupancy|finite-induction|source-obligations] [--max-orbits N] [--layout NAME --candidate NAME --property NAME [--fresh]]";
use process::MAX_BYTES;
struct Strategy {
    option: &'static str,
    report: &'static str,
    candidate: &'static str,
}

const SYMBOLIC: Strategy = Strategy {
    option: "symbolic",
    report: "dive-symbolic-report-v1",
    candidate: "sail-symbolic-predicate-v1.json",
};

const INDUCTION: Strategy = Strategy {
    option: "finite-induction",
    report: "dive-finite-induction-report-v1",
    candidate: "sail-finite-induction-certificate-v1.json",
};

const SOURCE_OBLIGATIONS: Strategy = Strategy {
    option: "source-obligations",
    report: "dive-source-obligations-v1",
    candidate: "sail-source-obligations-v1.json",
};

const SUPPORT_FORMAT: &str = "dive-occupancy-support-v1";

const OCCUPANCY: Strategy = Strategy {
    option: "occupancy",
    report: "dive-occupancy-report-v1",
    candidate: "sail-occupancy-predicate-v1.json",
};

struct Job {
    module: PathBuf,
    config: PathBuf,
    session: PathBuf,
    duration: Duration,
    type_invariant: Option<String>,
    strategy: Strategy,
    max_orbits: Option<NonZeroU64>,
    property: Option<String>,
    source: Option<SourceNames>,
    fresh: bool,
}

struct SourceNames {
    layout: String,
    candidate: String,
    property: String,
}

fn failure(message: impl std::fmt::Display) -> String {
    format!("error[SAIL6102]: symbolic check: {message}")
}

fn usage() -> String {
    format!("error[SAIL6101]: usage: {USAGE}")
}

fn source_names(
    flags: &BTreeMap<&str, &String>,
    is_source: bool,
    fresh: bool,
) -> Result<Option<SourceNames>, String> {
    if is_source {
        if flags.contains_key("--type-invariant") {
            return Err(usage());
        }
        let name = |flag: &str| {
            flags
                .get(flag)
                .filter(|name| !name.is_empty())
                .map(|name| (*name).clone())
                .ok_or_else(usage)
        };
        Ok(Some(SourceNames {
            layout: name("--layout")?,
            candidate: name("--candidate")?,
            property: name("--property")?,
        }))
    } else if fresh
        || ["--layout", "--candidate", "--property"]
            .iter()
            .any(|flag| flags.contains_key(flag))
    {
        Err(usage())
    } else {
        Ok(None)
    }
}

impl Job {
    fn parse(args: &[String]) -> Result<Self, String> {
        let mut flags = BTreeMap::new();
        let mut args = args.iter();
        let mut fresh = false;
        while let Some(flag) = args.next() {
            if flag == "--fresh" && !fresh {
                fresh = true;
                continue;
            }
            if !matches!(
                flag.as_str(),
                "--session"
                    | "--module"
                    | "--config"
                    | "--time-limit"
                    | "--type-invariant"
                    | "--property-proof"
                    | "--strategy"
                    | "--max-orbits"
                    | "--layout"
                    | "--candidate"
                    | "--property"
            ) || flags
                .insert(flag.as_str(), args.next().ok_or_else(usage)?)
                .is_some()
            {
                return Err(usage());
            }
        }
        let required = |name: &str| flags.get(name).copied().ok_or_else(usage);
        let file = |name| fs::canonicalize(required(name)?).map_err(failure);
        let seconds = required("--time-limit")?
            .parse::<u64>()
            .map_err(|_| usage())?;
        if seconds == 0 {
            return Err(usage());
        }
        let strategy = match flags.get("--strategy").map(|s| s.as_str()) {
            None | Some("symbolic") => SYMBOLIC,
            Some("occupancy") => OCCUPANCY,
            Some("finite-induction") => INDUCTION,
            Some("source-obligations") => SOURCE_OBLIGATIONS,
            _ => return Err(usage()),
        };
        let property = flags.get("--property-proof").map(|s| (*s).clone());
        if property.as_ref().is_some_and(String::is_empty)
            || (property.is_some() && strategy.option != SYMBOLIC.option)
        {
            return Err(usage());
        }
        let max_orbits = flags
            .get("--max-orbits")
            .map(|s| s.parse::<NonZeroU64>().map_err(|_| usage()))
            .transpose()?;
        if max_orbits.is_some() && strategy.option != OCCUPANCY.option {
            return Err(usage());
        }
        let type_invariant = flags.get("--type-invariant").map(|s| (*s).clone());
        // Import paths for a source proof are interpreted from the supplied
        // module location, including when its file is a symlink.
        let preserve_import_scope = strategy.option == SOURCE_OBLIGATIONS.option;
        let source = source_names(&flags, preserve_import_scope, fresh)?;
        let source_file = |flag| {
            if preserve_import_scope {
                std::path::absolute(required(flag)?).map_err(failure)
            } else {
                file(flag)
            }
        };
        Ok(Self {
            strategy,
            fresh,
            property,
            max_orbits,
            module: source_file("--module")?,
            config: source_file("--config")?,
            session: required("--session")?.into(),
            duration: Duration::from_secs(seconds),
            type_invariant,
            source,
        })
    }

    fn check(
        &self,
        write: Option<&Path>,
        verify: Option<&Path>,
        started: Instant,
        cancel: &Arc<AtomicBool>,
    ) -> Result<(u8, Vec<u8>), String> {
        let remaining = self.duration.saturating_sub(started.elapsed());
        if remaining.is_zero() || cancel.load(Ordering::Relaxed) {
            return Ok(process::stop(cancel, "symbolic"));
        }
        let strategy = match self.strategy.option {
            "symbolic" => dive::Strategy::Symbolic,
            "occupancy" => dive::Strategy::occupancy(self.max_orbits.map(NonZeroU64::get)),
            "finite-induction" => dive::Strategy::FiniteInduction,
            _ => return Err(failure("expected a finite symbolic strategy")),
        };
        let mut request =
            dive::CheckRequest::new(self.module.clone(), self.config.clone(), strategy);
        let compat = std::env::var("DIVE_COMPAT").ok();
        request.compat_tlc = if self.strategy.option == INDUCTION.option {
            compat.is_some_and(|profile| profile != "dive")
        } else {
            compat.as_deref() == Some("tlc")
        };
        request.type_invariant.clone_from(&self.type_invariant);
        request.write_predicate = write.map(Path::to_owned);
        request.verify_predicate = verify.map(Path::to_owned);
        request.budget.cancel = Some(Arc::clone(cancel));
        request.budget.time_limit = Some(remaining);
        if let Some(property) = &self.property {
            request.mode = dive::Mode::PropertyProof {
                property: property.clone(),
            };
        }
        let mut reports = Vec::new();
        let outcome = dive::check(&request, &mut |row| {
            if reports.len() < 2 {
                reports.push(report_bytes(row));
            }
        })
        .map_err(failure)?;
        if let dive::Outcome::Done(status) = outcome
            && reports.len() == 1
            && let Some(bytes) = reports.pop()
        {
            return Ok((status.exit_code(), bytes?));
        }
        Err(failure("expected one report from the linked Dive check"))
    }
}

fn report_bytes(row: &dive::Row) -> Result<Vec<u8>, String> {
    let bytes = row.dumps().map_err(failure)?.into_bytes();
    if bytes.len() as u64 > MAX_BYTES {
        return Err(failure("Dive report exceeds 16 MiB"));
    }
    Ok(bytes)
}

// Inspect the protocol without parsing or re-serializing exact state counts.
#[derive(Deserialize)]
struct Report<'a> {
    format: Option<&'a str>,
    module: Option<PathBuf>,
    config: Option<PathBuf>,
    proof: Option<&'a str>,
    property: Option<&'a str>,
    verdict: Option<&'a str>,
    trace_validated: Option<bool>,
    #[serde(default, borrow, deserialize_with = "present")]
    trace: Option<&'a RawValue>,
    #[serde(default, borrow, deserialize_with = "present")]
    trace_file: Option<&'a RawValue>,
    #[serde(default, borrow, deserialize_with = "present")]
    occupancies: Option<&'a RawValue>,
    #[serde(default, borrow, deserialize_with = "present")]
    distinct_decimal: Option<&'a RawValue>,
    #[serde(default, borrow, deserialize_with = "present")]
    generated_decimal: Option<&'a RawValue>,
    predicate_format: Option<&'a str>,
    ending: Option<Ending>,
    #[serde(default, borrow, deserialize_with = "present")]
    failed_obligation: Option<&'a RawValue>,
    #[serde(default, borrow, deserialize_with = "present")]
    distinct: Option<&'a RawValue>,
    #[serde(default, borrow, deserialize_with = "present")]
    generated: Option<&'a RawValue>,
    #[serde(default, borrow, deserialize_with = "present")]
    depth: Option<&'a RawValue>,
}

fn present<'de, D: Deserializer<'de>>(d: D) -> Result<Option<&'de RawValue>, D::Error> {
    Deserialize::deserialize(d).map(Some)
}

fn natural(number: Option<&RawValue>) -> bool {
    number.is_some_and(|n| n.get().bytes().all(|b| b.is_ascii_digit()))
}

fn same_decimal(integer: Option<&RawValue>, string: Option<&RawValue>) -> bool {
    integer.zip(string).is_some_and(|(integer, string)| {
        string
            .get()
            .strip_prefix('"')
            .and_then(|v| v.strip_suffix('"'))
            == Some(integer.get())
    })
}

#[derive(Deserialize)]
struct Trace {
    format: String,
    version: u32,
    variables: Vec<String>,
    states: Vec<TraceState>,
    ending: Ending,
}

#[derive(Deserialize)]
struct TraceState {
    // The wire format is an object; only its variable keys are needed here.
    #[allow(clippy::zero_sized_map_values)]
    values: std::collections::BTreeMap<String, serde::de::IgnoredAny>,
}

#[derive(Deserialize, PartialEq)]
struct Ending {
    kind: String,
    name: Option<String>,
}

enum Route {
    Proved,
    Retry,
    Searched,
    Terminal,
}

impl Report<'_> {
    fn valid_witness(&self) -> bool {
        let Some(trace) = self
            .trace
            .and_then(|t| serde_json::from_str::<Trace>(t.get()).ok())
        else {
            return false;
        };
        let length = self.depth.and_then(|n| n.get().parse::<usize>().ok());
        let names: std::collections::BTreeSet<_> = trace.variables.iter().collect();
        names.len() == trace.variables.len()
            && trace.format == "dive-trace"
            && trace.version == 1
            && !trace.states.is_empty()
            && Some(trace.states.len()) == length
            && self.ending.as_ref() == Some(&trace.ending)
            && trace.states.iter().all(|s| {
                s.values.len() == trace.variables.len()
                    && trace.variables.iter().all(|v| s.values.contains_key(v))
            })
    }

    fn bound_to(&self, job: &Job) -> bool {
        let format = if job.property.is_some() {
            "dive-property-proof-v1"
        } else {
            job.strategy.report
        };
        self.format == Some(format)
            && self.property == job.property.as_deref()
            && self.module.as_ref() == Some(&job.module)
            && self.config.as_ref() == Some(&job.config)
    }

    fn admit(&self, code: u8, verifying: bool, job: &Job) -> Result<Route, String> {
        let named = job.property.is_some();
        let bound = self.bound_to(job);
        let population = job.strategy.option == OCCUPANCY.option;
        if (population || named) && self.trace_file.is_some() {
            return Err(failure("unexpected external trace path on scoped report"));
        }
        let predicate_format = !population || self.predicate_format == Some(SUPPORT_FORMAT);
        let no_population_counts = !(population || named)
            || (self.occupancies.is_none()
                && self.distinct_decimal.is_none()
                && self.generated_decimal.is_none());
        let counted = natural(self.distinct)
            && natural(self.generated)
            && natural(self.depth)
            && (!population
                || (natural(self.occupancies)
                    && same_decimal(self.distinct, self.distinct_decimal)
                    && same_decimal(self.generated, self.generated_decimal)));
        let uncounted = self.distinct.is_none()
            && self.generated.is_none()
            && self.depth.is_none()
            && no_population_counts;
        match (verifying, code, self.proof, self.verdict) {
            (_, 0, Some("inductive-safety"), None)
                if (verifying || named || job.strategy.option == INDUCTION.option)
                    && bound
                    && predicate_format
                    && uncounted
                    && self.trace.is_none()
                    && self.ending.is_none()
                    && self.trace_validated.is_none()
                    && self.failed_obligation.is_some_and(|o| o.get() == "null") =>
            {
                Ok(if verifying {
                    Route::Proved
                } else {
                    Route::Searched
                })
            }
            (true, 2, Some("inconclusive"), None)
                if bound
                    && predicate_format
                    && uncounted
                    && self.trace.is_none()
                    && self.ending.is_none()
                    && self.trace_validated.is_none()
                    && self
                        .failed_obligation
                        .is_some_and(|o| o.get().starts_with('"')) =>
            {
                Ok(Route::Retry)
            }
            (true, 2, None, Some("unsupported")) => Ok(Route::Retry),
            (false, 0, None, Some("success"))
                if !named
                    && job.strategy.option != INDUCTION.option
                    && bound
                    && predicate_format
                    && counted
                    && self.trace.is_none()
                    && self.ending.is_none()
                    && self.trace_validated.is_none()
                    && self.failed_obligation.is_none() =>
            {
                Ok(Route::Searched)
            }
            (false, 1, None, Some("invariant-violation" | "deadlock"))
                if bound
                    && no_population_counts
                    && (!population || self.predicate_format.is_none())
                    && self.distinct.is_none()
                    && self.generated.is_none()
                    && self.failed_obligation.is_none()
                    && self.trace_validated == Some(true)
                    && self.valid_witness()
                    && (!named
                        || (self.verdict == Some("invariant-violation")
                            && self.ending.as_ref().and_then(|e| e.name.as_deref())
                                == job.property.as_deref()))
                    && self
                        .ending
                        .as_ref()
                        .is_some_and(|ending| match self.verdict {
                            Some("deadlock") => ending.kind == "deadlock",
                            _ => {
                                ending.kind == "invariant"
                                    && ending.name.as_deref().is_some_and(|name| !name.is_empty())
                            }
                        }) =>
            {
                Ok(Route::Terminal)
            }
            (_, 2, None, Some("unsupported"))
            | (_, 3, None, Some("error"))
            | (_, 4, None, Some("stopped")) => Ok(Route::Terminal),
            _ => Err(failure(format!("unexpected Dive report for exit {code}"))),
        }
    }
}

#[derive(Deserialize)]
struct NamedWork {
    seconds: f64,
    support_bits: u64,
    support_variables: Vec<String>,
    projected_integers: Vec<String>,
    closure_sweeps: u64,
}

#[derive(Deserialize)]
struct ProofWork<'a> {
    #[serde(borrow)]
    transition_obligations: &'a RawValue,
    reused_obligations: u64,
}

fn validate_named_work(bytes: &[u8], parsed: &Report<'_>) -> Result<(), String> {
    let work: NamedWork = serde_json::from_slice(bytes).map_err(failure)?;
    if !work.seconds.is_finite()
        || work.seconds < 0.0
        || u64::try_from(work.support_variables.len()).map_err(failure)? > work.support_bits
        || work
            .projected_integers
            .iter()
            .any(|n| work.support_variables.contains(n))
    {
        return Err(failure("invalid named-property work statistics"));
    }
    if let Some(proof) = parsed.proof {
        let counts: ProofWork<'_> = serde_json::from_slice(bytes).map_err(failure)?;
        let total: Option<u64> =
            serde_json::from_str(counts.transition_obligations.get()).map_err(failure)?;
        let valid = match proof {
            "inductive-safety" => total.is_some_and(|n| counts.reused_obligations <= n),
            "inconclusive" => {
                total.is_none() && counts.reused_obligations == 0 && work.closure_sweeps == 0
            }
            _ => false,
        };
        if !valid {
            return Err(failure("inconsistent named-property induction obligations"));
        }
    }
    Ok(())
}

fn report(bytes: &[u8], named: bool) -> Result<Report<'_>, String> {
    let parsed: Report<'_> =
        serde_json::from_slice(bytes).map_err(|e| failure(format!("invalid Dive report: {e}")))?;
    if named {
        // A scoped proof is a closed wire format. Forwarding unknown fields could
        // attach graph-exhaustion statistics or another property's witness.
        let fields: std::collections::BTreeMap<String, &RawValue> =
            serde_json::from_slice(bytes).map_err(failure)?;
        let diagnostic = matches!(parsed.verdict, Some("unsupported" | "error" | "stopped"));
        if diagnostic {
            #[derive(Deserialize)]
            struct Diagnostic {
                reason: String,
            }
            let d: Diagnostic = serde_json::from_slice(bytes).map_err(failure)?;
            if d.reason.is_empty() {
                return Err(failure("empty named-property diagnostic"));
            }
        } else {
            validate_named_work(bytes, &parsed)?;
        }
        for field in fields.keys().map(String::as_str) {
            let allowed = if diagnostic {
                matches!(field, "verdict" | "reason")
            } else {
                matches!(
                    field,
                    "format"
                        | "module"
                        | "config"
                        | "property"
                        | "projected_integers"
                        | "support_bits"
                        | "support_variables"
                        | "closure_sweeps"
                        | "seconds"
                ) || if parsed.proof.is_some() {
                    matches!(
                        field,
                        "proof"
                            | "transition_obligations"
                            | "reused_obligations"
                            | "failed_obligation"
                    )
                } else {
                    matches!(
                        field,
                        "verdict" | "depth" | "ending" | "trace_validated" | "trace"
                    )
                }
            };
            if !allowed {
                return Err(failure(format!("unexpected named-property field: {field}")));
            }
        }
    }
    Ok(parsed)
}

fn emit(out: &mut dyn Write, code: u8, bytes: &[u8]) -> Result<u8, String> {
    out.write_all(bytes).map_err(failure)?;
    if !bytes.ends_with(b"\n") {
        writeln!(out).map_err(failure)?;
    }
    Ok(code)
}

struct Stage(PathBuf);

impl Stage {
    fn create(dir: &Path) -> Result<Self, String> {
        #[cfg(unix)]
        let builder = {
            use std::os::unix::fs::DirBuilderExt as _;
            let mut builder = fs::DirBuilder::new();
            builder.mode(0o700);
            builder
        };
        #[cfg(not(unix))]
        let builder = fs::DirBuilder::new();
        for suffix in 0..=u32::MAX {
            let path = dir.join(format!("sail-symbolic-{}-{suffix}.tmp", std::process::id()));
            match builder.create(&path) {
                Ok(()) => return Ok(Self(path)),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => (),
                Err(e) => return Err(failure(e)),
            }
        }
        Err(failure("could not allocate a search staging directory"))
    }
}

impl Drop for Stage {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[derive(Deserialize)]
struct SourceProof<'a> {
    format: &'a str,
    result: &'a str,
    module_sha256: &'a str,
    config_sha256: &'a str,
    #[serde(borrow)]
    proof: Option<&'a RawValue>,
    retained: Option<u64>,
}

fn checked_digest(path: &Path) -> Result<String, String> {
    let bytes = read_regular(path, "source proof input", false)?;
    Ok(sail_api::temporal::sha256(&bytes))
}

fn read_regular(path: &Path, kind: &str, no_follow: bool) -> Result<Vec<u8>, String> {
    use std::io::Read as _;
    let regular = |meta: fs::Metadata| {
        if meta.is_file() {
            Ok(())
        } else {
            Err(failure(format!("{kind} must be a regular file")))
        }
    };
    let metadata = if no_follow {
        fs::symlink_metadata(path)
    } else {
        fs::metadata(path)
    };
    regular(metadata.map_err(failure)?)?;
    #[cfg(unix)]
    let input = {
        use rustix::fs::{Mode, OFlags, open};
        let mut flags = OFlags::RDONLY | OFlags::NONBLOCK | OFlags::CLOEXEC;
        if no_follow {
            flags |= OFlags::NOFOLLOW;
        }
        let fd = open(path, flags, Mode::empty()).map_err(failure)?;
        fs::File::from(fd)
    };
    #[cfg(not(unix))]
    let input = fs::File::open(path).map_err(failure)?;
    regular(input.metadata().map_err(failure)?)?;
    let mut bytes = Vec::new();
    input
        .take(MAX_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(failure)?;
    if bytes.len() as u64 > MAX_BYTES {
        return Err(failure(format!("{kind} exceeds the report limit")));
    }
    Ok(bytes)
}

struct SourceCache {
    stage: Stage,
    candidate: PathBuf,
    prior: Option<Vec<u8>>,
}

impl SourceCache {
    fn prepare(job: &Job, dir: &Path, config: &str) -> Result<Self, String> {
        let candidate = dir.join(format!("sail-source-obligations-v1-{config}.json"));
        for input in [&job.module, &job.config] {
            if fs::canonicalize(input).map_err(failure)? == candidate {
                return Err(failure("source obligation receipt aliases an input"));
            }
        }
        let kind = "source obligation receipt";
        let prior = match fs::symlink_metadata(&candidate) {
            Ok(meta) if meta.is_file() && meta.len() <= MAX_BYTES => {
                Some(read_regular(&candidate, kind, true)?)
            }
            Ok(meta) if meta.is_file() => None,
            Ok(_) => return Err(failure(format!("{kind} must be a regular file"))),
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => None,
            Err(error) => return Err(failure(error)),
        };
        let cache = Self {
            stage: Stage::create(dir)?,
            candidate,
            prior,
        };
        if let Some(bytes) = &cache.prior {
            fs::write(cache.pending(), bytes).map_err(failure)?;
        }
        Ok(cache)
    }

    fn pending(&self) -> PathBuf {
        self.stage.0.join("predicate.json")
    }

    fn publish(&self) -> Result<(), String> {
        let path = self.pending();
        match fs::symlink_metadata(&path) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
            Err(e) => Err(failure(e)),
            Ok(_) => {
                let bytes = read_regular(&path, "staged source obligation receipt", true)?;
                if self.prior.as_ref() != Some(&bytes) {
                    fs::rename(path, &self.candidate).map_err(failure)?;
                }
                Ok(())
            }
        }
    }
}

// The source proof API polls its budget in the evaluator. Bound the caller
// independently while the engine is binding files or rechecking imports.
// An unfinished proof can write only its private staging path.
fn wait_for_source(
    mut request: dive::ObligationRequest,
    started: Instant,
    duration: Duration,
    cancel: &AtomicBool,
) -> Result<Option<dive::Row>, String> {
    let stop = Arc::new(AtomicBool::new(false));
    request.budget.cancel = Some(Arc::clone(&stop));
    let (sender, report) = mpsc::sync_channel(1);
    std::thread::Builder::new()
        .name("sail-source-induction".to_owned())
        .spawn(move || {
            let _ = sender.send(dive::source_obligations(&request));
        })
        .map_err(failure)?;
    loop {
        let remaining = duration.saturating_sub(started.elapsed());
        if remaining.is_zero() || cancel.load(Ordering::Relaxed) {
            stop.store(true, Ordering::Relaxed);
            return Ok(None);
        }
        match report.recv_timeout(remaining.min(Duration::from_millis(5))) {
            Ok(row) => return Ok(Some(row)),
            Err(RecvTimeoutError::Timeout) => (),
            Err(RecvTimeoutError::Disconnected) => {
                return Err(failure("linked source induction ended without a report"));
            }
        }
    }
}

fn source_obligations(
    job: &Job,
    names: &SourceNames,
    dir: &Path,
    started: Instant,
    cancel: &AtomicBool,
    out: &mut dyn Write,
) -> Result<u8, String> {
    let module = checked_digest(&job.module)?;
    let config = checked_digest(&job.config)?;
    let cache = (!job.fresh)
        .then(|| SourceCache::prepare(job, dir, &config))
        .transpose()?;
    let remaining = job.duration.saturating_sub(started.elapsed());
    if remaining.is_zero() || cancel.load(Ordering::Relaxed) {
        let (code, row) = process::stop(cancel, "source-induction");
        return emit(out, code, &row);
    }
    let mut request = dive::ObligationRequest::new(dive::Revision::new(&job.module, &job.config));
    request.layout = Some(names.layout.clone());
    request.candidate = Some(names.candidate.clone());
    request.property = Some(names.property.clone());
    request.obligation_cache = cache.as_ref().map(SourceCache::pending);
    request.budget.time_limit = Some(remaining);
    let Some(row) = wait_for_source(request, started, job.duration, cancel)? else {
        let (code, row) = process::stop(cancel, "source-induction");
        return emit(out, code, &row);
    };
    if cancel.load(Ordering::Relaxed) || started.elapsed() >= job.duration {
        let (code, row) = process::stop(cancel, "source-induction");
        return emit(out, code, &row);
    }
    let bytes = report_bytes(&row)?;
    let proof: SourceProof<'_> = serde_json::from_slice(&bytes).map_err(failure)?;
    let code = match proof.result {
        "proved" => 0,
        "inconclusive" => 2,
        _ => return Err(failure("unexpected result from linked source induction")),
    };
    if proof.format != SOURCE_OBLIGATIONS.report
        || proof.module_sha256 != module
        || proof.config_sha256 != config
        || checked_digest(&job.module)? != module
        || checked_digest(&job.config)? != config
        || (code == 0
            && !proof
                .proof
                .is_some_and(|result| result.get().starts_with('{')))
        || (code != 0 && proof.proof.is_some())
        || (job.fresh && proof.retained != Some(0))
    {
        return Err(failure(
            "source induction report disagrees with the current query",
        ));
    }
    if cancel.load(Ordering::Relaxed) || started.elapsed() >= job.duration {
        let (code, row) = process::stop(cancel, "source-induction");
        return emit(out, code, &row);
    }
    if code == 0
        && let Some(cache) = &cache
    {
        cache.publish()?;
    }
    emit(out, code, &bytes)
}

pub(super) fn run(args: &[String], out: &mut dyn Write) -> Result<u8, String> {
    let started = Instant::now();
    let job = Job::parse(args)?;
    let cancel = process::cancellation()?;

    fs::create_dir_all(&job.session).map_err(failure)?;
    let dir = fs::canonicalize(&job.session).map_err(failure)?;
    if let Some(names) = &job.source {
        return source_obligations(&job, names, &dir, started, &cancel, out);
    }
    let candidate = dir.join(if job.property.is_some() {
        "sail-named-property-predicate-v1.json"
    } else {
        job.strategy.candidate
    });
    if candidate == job.module || candidate == job.config {
        return Err(failure("session candidate aliases an input file"));
    }
    // The linked engine determines the route. The shared candidate never
    // selects a capability or establishes a verdict.
    let repair =
        job.property.is_some() && dive::capabilities().contains(&"named-predicate-repair-v1");
    let mut hypothesis = None;
    match fs::symlink_metadata(&candidate) {
        Ok(meta) if meta.is_file() && meta.len() <= MAX_BYTES && repair => {
            hypothesis = Some(candidate.as_path());
        }
        Ok(meta) if meta.is_file() && meta.len() <= MAX_BYTES => {
            let (code, bytes) = job.check(None, Some(&candidate), started, &cancel)?;
            let route = report(&bytes, job.property.is_some())?.admit(code, true, &job)?;
            if cancel.load(Ordering::Relaxed) || started.elapsed() >= job.duration {
                let (code, row) = process::stop(&cancel, "symbolic");
                return emit(out, code, &row);
            }
            if !matches!(route, Route::Retry) {
                return emit(out, code, &bytes);
            }
        }
        Ok(meta) if meta.is_file() => (),
        Ok(_) => return Err(failure("session candidate must be a regular file")),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
        Err(e) => return Err(failure(e)),
    }
    let stage = Stage::create(&dir)?;
    let pending = stage.0.join("predicate.json");
    let (code, bytes) = job.check(Some(&pending), hypothesis, started, &cancel)?;
    let route = report(&bytes, job.property.is_some())?.admit(code, false, &job)?;
    if cancel.load(Ordering::Relaxed) || started.elapsed() >= job.duration {
        let (code, row) = process::stop(&cancel, "symbolic");
        return emit(out, code, &row);
    }
    if matches!(route, Route::Searched) {
        let meta = fs::symlink_metadata(&pending).map_err(failure)?;
        if !meta.is_file() || meta.len() == 0 || meta.len() > MAX_BYTES {
            return Err(failure(
                "completed search provided an invalid candidate file",
            ));
        }
        fs::rename(pending, candidate).map_err(failure)?;
    }
    emit(out, code, &bytes)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn job(strategy: Strategy, property: Option<&str>) -> Job {
        Job {
            module: "M.tla".into(),
            config: "M.cfg".into(),
            session: "session".into(),
            duration: Duration::from_secs(1),
            type_invariant: None,
            strategy,
            max_orbits: None,
            property: property.map(str::to_owned),
            source: None,
            fresh: false,
        }
    }

    #[test]
    fn scoped_report_rejects_unknown_fields_and_inconsistent_obligations() -> Result<(), String> {
        let job = job(SYMBOLIC, Some("Safe"));
        let mut proof = serde_json::json!({
            "format": "dive-property-proof-v1",
            "module": "M.tla", "config": "M.cfg", "property": "Safe",
            "projected_integers": [], "support_bits": 1, "support_variables": ["x"],
            "closure_sweeps": 0, "seconds": 0.0, "proof": "inductive-safety",
            "transition_obligations": 2, "reused_obligations": 2, "failed_obligation": null,
        });
        let valid = serde_json::to_vec(&proof).map_err(failure)?;
        assert!(matches!(
            report(&valid, true)?.admit(0, false, &job)?,
            Route::Searched
        ));

        for field in [
            "trace_file",
            "left_on_queue",
            "statistics",
            "predicate_format",
        ] {
            let mut malformed = proof.clone();
            malformed[field] = serde_json::Value::Null;
            assert!(report(&serde_json::to_vec(&malformed).map_err(failure)?, true).is_err());
        }
        proof["reused_obligations"] = serde_json::Value::from(3);
        assert!(report(&serde_json::to_vec(&proof).map_err(failure)?, true).is_err());
        Ok(())
    }

    #[test]
    fn terminal_report_requires_a_coherent_validated_witness() -> Result<(), String> {
        let job = job(SYMBOLIC, None);
        let ending = serde_json::json!({"kind": "invariant", "name": "Safe"});
        let finding = serde_json::json!({
            "format": "dive-symbolic-report-v1", "module": "M.tla", "config": "M.cfg",
            "verdict": "invariant-violation", "depth": 1, "ending": ending,
            "trace_validated": true,
            "trace": {"format": "dive-trace", "version": 1, "variables": ["x"],
                      "states": [{"values": {"x": 1}}], "ending": ending},
        });
        let admit = |row: &serde_json::Value| {
            let bytes = serde_json::to_vec(row).map_err(failure)?;
            report(&bytes, false)?.admit(1, false, &job)
        };
        assert!(matches!(admit(&finding)?, Route::Terminal));
        let mut malformed = finding.clone();
        malformed["trace"]["variables"] = serde_json::json!(["x", "x"]);
        assert!(admit(&malformed).is_err());
        malformed = finding.clone();
        malformed["trace"]["ending"]["name"] = serde_json::Value::from("Different");
        assert!(admit(&malformed).is_err());
        malformed = finding;
        malformed["trace_validated"] = serde_json::Value::Bool(false);
        assert!(admit(&malformed).is_err());
        Ok(())
    }
}
