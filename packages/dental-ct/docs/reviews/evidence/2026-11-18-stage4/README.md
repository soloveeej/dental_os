# Evidence of the gate

Files of the gate of this stage of the dental-ct audit of 17.11.2026, kept in the repository as the audit asks
(P2-05; its process rule "the gate accepts only what lies in the repository"): the mutant lists (scripts) with their
logs (one JSON line per mutant: `killed` - a test failed, `SURVIVED` - every named test passed, `rc=...` - the run
itself failed), the independent reviewer's report and recheck as the reviewer returned them, and the full-suite logs
of the trees the stage landed with. The scripts ran in the session's workspace (their paths name it); each makes one
exact change in a copy of the package and runs the named tests of the copy. Only synthetic data (the package's
phantoms) was used.
