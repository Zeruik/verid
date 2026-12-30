# Study VII same-host CPython 3.13.5 portability replication

This is the actual alternate-runtime replication of the public fixed finite Study VII, using the same five byte-identical original research source/protocol files but a new independently reviewed runtime-only lock. The original execution used CPython 3.12.16; the alternate run used installed stock CPython 3.13.5, GCC 14.2.0, on the same Linux host. The original lock remains unmodified. No runtime binary is distributed.

All 196,608 ordered synthetic graph-pattern records (each contains three arm outcomes) and all 1,572,864 single-edge additions were retained. Exit status was 0; mismatch and stderr files are present and empty. The complete alternate results.jsonl is byte-identical to the original publicly deposited stream: 31,218,269 bytes, SHA-256 c402134deff1c43e88671687c29365eebe38e3e314bda010e9100e706489540e. Rather than redistribute identical raw bytes twice, reconstruct that exact stream from the original three ordered gzip members in the immutable Study VII archive:
https://github.com/Zeruik/verid/tree/bfc66969a1eac0408f92e65c40a8d582346a31c9/research/jss-study-vii-artifact-v1

The alternate completion/start metadata and exact runtime-only lock are included here; stdout equals completion. Internal absolute-path monitor manifests are retained privately. These records demonstrate same-host finite reproducibility across two CPython versions, not external researcher replication, cross-OS portability, native Verid integration, performance advantage or new assignment theory. Diagnostic elapsed time must not be compared as speed.

Original research code, where applicable, MIT; original synthetic protocol/observed result metadata CC BY 4.0. See license files.
