use std::sync::Mutex;

use harper_core::linting::{LintGroup, Linter, Suggestion};
use harper_core::parsers::PlainEnglish;
use harper_core::spell::FstDictionary;
use harper_core::{Dialect, Document};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

type Hit = (usize, usize, String, String, Vec<String>);

/// Harper checker. Checks run without the GIL, so Python threads keep running.
#[pyclass]
struct Checker {
    linter: Mutex<LintGroup>,
}

fn run(linter: &mut LintGroup, text: &str) -> Vec<Hit> {
    let doc = Document::new_curated(text, &PlainEnglish);
    linter
        .lint(&doc)
        .into_iter()
        .map(|l| {
            let sugg = l
                .suggestions
                .iter()
                .map(|s| match s {
                    Suggestion::ReplaceWith(c) => c.iter().collect(),
                    Suggestion::InsertAfter(c) => format!("+{}", c.iter().collect::<String>()),
                    Suggestion::Remove => String::new(),
                })
                .collect();
            (l.span.start, l.span.end, l.lint_kind.to_string(), l.message, sugg)
        })
        .collect()
}

#[pymethods]
impl Checker {
    #[new]
    #[pyo3(signature = (dialect = "en-GB"))]
    fn new(dialect: &str) -> PyResult<Self> {
        let d = match dialect {
            "en-GB" => Dialect::British,
            "en-US" => Dialect::American,
            "en-CA" => Dialect::Canadian,
            "en-AU" => Dialect::Australian,
            "en-IN" => Dialect::Indian,
            _ => return Err(PyValueError::new_err(format!("unknown dialect {dialect}"))),
        };
        Ok(Self { linter: Mutex::new(LintGroup::new_curated(FstDictionary::curated(), d)) })
    }

    /// Return (start, end, kind, message, suggestions); offsets are Python str indices.
    fn check(&self, py: Python<'_>, text: String) -> Vec<Hit> {
        py.detach(|| run(&mut self.linter.lock().unwrap(), &text))
    }

    /// Check several texts in one call.
    fn check_many(&self, py: Python<'_>, texts: Vec<String>) -> Vec<Vec<Hit>> {
        py.detach(|| {
            let mut linter = self.linter.lock().unwrap();
            texts.iter().map(|t| run(&mut linter, t)).collect()
        })
    }
}

#[pymodule]
fn scriptorium_harper(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Checker>()
}
