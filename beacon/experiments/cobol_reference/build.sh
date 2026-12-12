#!/usr/bin/env bash
# Compiles the unmodified CBTRN02C.cbl plus the loader and dumper. Usage: build.sh OUTDIR
set -e
H="$(cd "$(dirname "$0")" && pwd)"; O="$1"; mkdir -p "$O"
CPY="$H/../../data/copybooks"
cobc -x -std=ibm -I "$CPY" -o "$O/s2load" "$H/S2LOAD.cbl"
cobc -x -std=ibm -I "$CPY" -o "$O/s2dump" "$H/S2DUMP.cbl"
cobc -x -std=ibm -I "$CPY" -o "$O/cbtrn02c" "$H/../llm_rules/sources/CBTRN02C.cbl" "$H/CEE3ABD.cbl"
