//! Offline desktop discovery and durable work scheduling.
//! Parsing belongs to the Python worker.

pub mod discovery;
pub mod local;
pub mod queue;
#[doc(hidden)]
pub mod scratch;
pub mod update;
