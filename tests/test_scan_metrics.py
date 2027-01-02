from dataclasses import dataclass

from src.scan_metrics import format_source_counts


@dataclass
class JobStub:
    source: str


def test_format_source_counts_groups_and_sorts_sources():
    result = format_source_counts(
        [JobStub("Remotive"), JobStub("Jobicy"), JobStub("Remotive"), JobStub("Jobicy")]
    )

    assert result == "Jobicy=2 | Remotive=2"


def test_format_source_counts_handles_empty_results():
    assert format_source_counts([]) == "kayıt yok"


def test_format_source_counts_handles_missing_source_label():
    @dataclass
    class MissingSource:
        source: str = ""

    assert format_source_counts([MissingSource()]) == "Bilinmeyen kaynak=1"
