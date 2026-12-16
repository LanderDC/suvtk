# Local workflow fixtures

These files provide synthetic metadata for exercising every `suvtk` command
with `tests/test_contigs.fasta`. They are test data only: accessions, sample
metadata, database annotations, and submission metadata are deliberately fake.

| Command | Inputs or controlled boundary |
| --- | --- |
| `download-database` | A temporary local tar archive replaces the Zenodo download. |
| `taxonomy` | `database/` plus fake MMseqs taxonomy and alignment output. |
| `features` | `taxonomy.tsv`, `database/`, and fake MMseqs BFVD matches. |
| `virus-info` | `taxonomy.tsv` and the minimal local taxonomy database. |
| `co-occurrence` | `abundance.tsv`, `contig_lengths.tsv`, and `segments.txt`. |
| `gbk2tbl` | A GenBank record derived locally from `test_contigs.fasta`. |
| `comments` | MIUVIG, assembly, CheckV, taxonomy, and feature TSV fixtures. |
| `table2asn` | `source.src`, `featuretable.tbl`, `submission_template.sbt`, and a generated `.cmt` file. |

The workflow tests never contact NCBI or Zenodo and never submit data. MMseqs,
Zenodo downloading, and the `table2asn` executable are replaced at their process
or network boundaries. The fake `table2asn` writes an explicitly marked local
`.sqn` file solely so downstream output handling can be tested.

Generated files are retained under `tests/workflow_outputs/`, grouped by
workflow. That directory is ignored by Git and each workflow replaces only its
own previous output directory when the tests are run again.
