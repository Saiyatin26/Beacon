# COBOL reference for CBTRN02C (RQ7)

* `build.sh OUTDIR` compiles the unmodified `../llm_rules/sources/CBTRN02C.cbl` (CardDemo commit 59cc6c2)
  with GnuCOBOL 3.1.2 (`-std=ibm`), plus `S2LOAD.cbl` and `S2DUMP.cbl`, which load the input batch into
  indexed files and dump the final files. `CEE3ABD.cbl` replaces the mainframe abend service; it is never
  reached on the recorded inputs.
* `cobol_cbtrn02c.py` runs one input batch through the three programs in a temporary folder. The binaries
  are read from `$COBOL_BIN` (default `~/.cache/beacon_cobol_bin`).
* `python_port.py` holds the published masquerade-cobol port and the two repaired variants (FIX1: reject-code
  order; FIX2: FIX1 plus COBOL field sizes).
* `port_vs_cobol.py` compares them with COBOL on the recorded random and Hypothesis suites and the frozen pool
  `datasets/test_inputs_subject2/round3_pool.json.gz` (Hypothesis output depends on the loaded modules, so the
  pool is frozen to a file).
