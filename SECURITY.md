# Trust boundary

Run the controller from a trusted checkout, with separate, operator-owned plan and output paths. The target Git repository can be untrusted. Only a declared, non-hidden, regular JSON or Python blob at a pinned commit is read. Python edits use syntax-tree locations to replace named literals. An allowed edit is a choice among literal values. A candidate has no executable command, import path, filesystem handle, data split selector, price, clock, label or evaluator. Do not pass those choices through a shell or eval in your own adapters.

Trusted components include Python, Git, the task implementations, the host and any operator-provided executable, model, evaluator, data custodian or SSH endpoint. A private working directory and a timeout are not an OS sandbox. Run untrusted programs behind a separately administered isolation boundary. External evaluators must own their data, independently compute scores and enforce any resource limits inside their service. Use a server-enforced spending cap before connecting a paid provider. No payment or live model service is enabled by default.

The controller checks limits before dispatch. Timers bound worker wall time, with OS scheduling and termination latency. Prices are user-supplied upper bounds for active worker time and flat per-proposal charges. Zero prices indicate local unbilled work. They do not estimate electricity, amortization or the opportunity cost of computing.

All searches finish before any test worker starts. Prior evidence uses development trajectories only. A public dataset has no secrecy against an operator who opens it separately. A test used to revise the experiment becomes development evidence. Use new tests for a new confirmatory claim.

Output directories contain raw configuration, observations and checkpoints. Keep them private unless explicitly reviewed. Hashes detect changed bytes relative to recorded roots. An operator who can rewrite the entire ledger can also change the roots. Pin a trusted Git revision or external digest when verifying another person's evidence. Recompute from the original input for independent verification.
