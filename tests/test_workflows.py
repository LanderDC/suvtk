"""Local workflow tests using complete fixtures and no external submission."""

import shlex
import shutil
import tarfile
from importlib import import_module
from pathlib import Path

from Bio import SeqIO
from Bio.SeqFeature import SeqFeature, SimpleLocation
from click.testing import CliRunner

from suvtk.cli import cli


TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
TEST_FASTA = TESTS / "test_contigs.fasta"
DATABASE = FIXTURES / "database"
OUTPUTS = TESTS / "workflow_outputs"


def assert_success(result):
    """Show Click's captured exception when a workflow command fails."""
    assert result.exit_code == 0, f"{result.output}\n{result.exception!r}"


def workflow_directory(name):
    """Create a clean, persistent directory for inspecting workflow output."""
    path = OUTPUTS / name
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def test_download_database_with_local_archive(monkeypatch, tmp_path):
    """Exercise database discovery and extraction without contacting Zenodo."""
    module = import_module("suvtk.download_database")
    workdir = workflow_directory("download_database")
    archive = workdir / "fixture_database.tar.gz"
    marker = workdir / "READY"
    marker.write_text("local fixture database\n")

    with tarfile.open(archive, "w:gz") as tar:
        tar.add(marker, arcname="database/READY")

    monkeypatch.setattr(
        module,
        "fetch_record_metadata",
        lambda record_id: {
            "files": [
                {
                    "key": archive.name,
                    "links": {"download": "https://example.invalid/database"},
                }
            ]
        },
    )

    def fake_download(url, destination):
        assert url == "https://example.invalid/database"
        shutil.copyfile(archive, destination)

    monkeypatch.setattr(module, "download_file", fake_download)

    output = workdir / "downloaded"
    runner = CliRunner()

    result = runner.invoke(
        cli,
        ["download-database", "--output-dir", str(output)],
    )

    assert_success(result)
    assert (output / archive.name).is_file()
    assert (output / "database" / "READY").read_text() == (
        "local fixture database\n"
    )


def test_taxonomy_workflow_with_fake_mmseqs(monkeypatch, tmp_path):
    """Run taxonomy parsing and virus-info generation with fake MMseqs output."""
    module = import_module("suvtk.taxonomy")
    workdir = workflow_directory("taxonomy")
    output = workdir / "taxonomy_output"
    record_ids = [
        record.id for record in SeqIO.parse(TEST_FASTA, "fasta")
    ]

    def fake_exec(command, **kwargs):
        assert command.startswith("mmseqs easy-taxonomy ")

        Path("tmp").mkdir(exist_ok=True)
        taxresult = output / "taxresults"

        with Path(f"{taxresult}_lca.tsv").open("w") as handle:
            for record_id in record_ids:
                handle.write(
                    f"{record_id}\t1\tno rank\troot\t1\t1\t1\t1\tr_root\n"
                )

        with Path(f"{taxresult}_tophit_aln").open("w") as handle:
            for record_id in record_ids:
                handle.write(
                    f"{record_id}\tfixture_target\t99\t100\t0\t0\t"
                    "1\t100\t1\t100\t1e-20\t200\n"
                )

    monkeypatch.setattr(module.utils, "Exec", fake_exec)

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "taxonomy",
            "--input",
            str(TEST_FASTA),
            "--database",
            str(DATABASE),
            "--output",
            str(output),
            "--memory-limit",
            "30G",
            "--threads",
            "1",
        ],
        env={"TMPDIR": str(tmp_path)},
    )

    assert_success(result)
    assert (output / "taxonomy.tsv").is_file()
    assert (output / "miuvig_taxonomy.tsv").is_file()


def test_features_workflow_with_fake_mmseqs(monkeypatch, tmp_path):
    """Run real ORF prediction while replacing only the BFVD search."""
    module = import_module("suvtk.features")
    workdir = workflow_directory("features")
    output = workdir / "features_output"

    def fake_exec(command, capture=False, **kwargs):
        if command.startswith("mmseqs version"):
            return "fixture-mmseqs\n"

        args = shlex.split(command)
        assert args[:2] == ["mmseqs", "easy-search"]

        proteins = Path(args[2])
        alignments = Path(args[4])

        Path("tmp").mkdir(exist_ok=True)

        with alignments.open("w") as handle:
            for protein in SeqIO.parse(proteins, "fasta"):
                handle.write(
                    f"{protein.id}\tfixture_model\t99\t100\t0\t0\t"
                    "1\t100\t1\t100\t1e-20\t200\n"
                )

        return None

    monkeypatch.setattr(module.utils, "Exec", fake_exec)

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "features",
            "--input",
            str(TEST_FASTA),
            "--database",
            str(DATABASE),
            "--output",
            str(output),
            "--taxonomy",
            str(FIXTURES / "taxonomy.tsv"),
            "--threads",
            "1",
        ],
        env={"TMPDIR": str(tmp_path)},
    )

    assert_success(result)
    assert (output / "featuretable.tbl").is_file()
    assert (output / "miuvig_features.tsv").is_file()
    assert (output / "reoriented_nucleotide_sequences.fna").is_file()


def test_virus_info_workflow():
    """Generate MIUVIG taxonomy fields from a local taxonomy table."""
    workdir = workflow_directory("virus_info")
    output = workdir / "virus_info_output"

    result = CliRunner().invoke(
        cli,
        [
            "virus-info",
            "--taxonomy",
            str(FIXTURES / "taxonomy.tsv"),
            "--database",
            str(DATABASE),
            "--output",
            str(output),
        ],
    )

    assert_success(result)
    assert (output / "miuvig_taxonomy.tsv").is_file()


def test_co_occurrence_workflows():
    """Exercise both all-contig and selected-segment correlation modes."""
    workdir = workflow_directory("co_occurrence")
    runner = CliRunner()

    all_contigs = workdir / "all_contigs"

    result = runner.invoke(
        cli,
        [
            "co-occurrence",
            "--input",
            str(FIXTURES / "abundance.tsv"),
            "--output",
            str(all_contigs),
        ],
    )

    assert_success(result)
    assert Path(f"{all_contigs}_correlation_matrix.tsv").is_file()
    assert Path(f"{all_contigs}_related_contigs.tsv").is_file()

    selected = workdir / "selected_segments"

    result = runner.invoke(
        cli,
        [
            "co-occurrence",
            "--input",
            str(FIXTURES / "abundance.tsv"),
            "--output",
            str(selected),
            "--segments",
            str(FIXTURES / "segments.txt"),
            "--lengths",
            str(FIXTURES / "contig_lengths.tsv"),
            "--strict",
            "--correlation",
            "0.5",
        ],
    )

    assert_success(result)
    assert Path(f"{selected}.tsv").is_file()


def test_gbk2tbl_workflow():
    """Derive a GenBank fixture from test_contigs.fasta and convert it."""
    workdir = workflow_directory("gbk2tbl")

    record = next(SeqIO.parse(TEST_FASTA, "fasta"))
    record.name = "fixture_contig"
    record.annotations["molecule_type"] = "DNA"
    record.features = [
        SeqFeature(
            SimpleLocation(0, 300, strand=1),
            type="CDS",
            qualifiers={"product": ["fixture viral protein"]},
        )
    ]

    genbank = workdir / "annotation.gbk"
    SeqIO.write(record, genbank, "genbank")

    prefix = workdir / "converted"

    result = CliRunner().invoke(
        cli,
        ["gbk2tbl", "--input", str(genbank), "--prefix", str(prefix)],
    )

    assert_success(result)
    assert Path(f"{prefix}.fsa").is_file()
    assert Path(f"{prefix}.tbl").is_file()


def test_comments_and_table2asn_workflow_without_submission(monkeypatch):
    """Prepare a fake ASN.1 package without running the real table2asn binary."""
    workdir = workflow_directory("submission_preparation")
    comments_prefix = workdir / "structured_comments"
    runner = CliRunner()

    result = runner.invoke(
        cli,
        [
            "comments",
            "--taxonomy",
            str(FIXTURES / "miuvig_taxonomy.tsv"),
            "--features",
            str(FIXTURES / "miuvig_features.tsv"),
            "--miuvig",
            str(FIXTURES / "miuvig.tsv"),
            "--assembly",
            str(FIXTURES / "assembly.tsv"),
            "--checkv",
            str(FIXTURES / "checkv_quality_summary.tsv"),
            "--output",
            str(comments_prefix),
        ],
    )

    assert_success(result)

    comments = Path(f"{comments_prefix}.cmt")
    source = workdir / "source.src"
    shutil.copyfile(FIXTURES / "source.src", source)

    output = workdir / "local_submission"
    module = import_module("suvtk.table2asn")

    def fake_table2asn(command, **kwargs):
        args = shlex.split(command)
        assert args[0] == "table2asn"

        sqn = Path(args[args.index("-o") + 1])
        sqn.write_text("fake ASN.1 package; never submitted\n")
        sqn.with_suffix(".val").write_text(
            "Warning: local fixture validation\n"
        )

    monkeypatch.setattr(module.utils, "Exec", fake_table2asn)

    result = runner.invoke(
        cli,
        [
            "table2asn",
            "--input",
            str(TEST_FASTA),
            "--output",
            str(output),
            "--src-file",
            str(source),
            "--features",
            str(FIXTURES / "featuretable.tbl"),
            "--template",
            str(FIXTURES / "submission_template.sbt"),
            "--comments",
            str(comments),
        ],
    )

    assert_success(result)
    assert Path(f"{output}.sqn").read_text() == (
        "fake ASN.1 package; never submitted\n"
    )
    assert "collection_date" in comments.read_text().splitlines()[0]
