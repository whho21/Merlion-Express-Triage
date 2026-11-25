"""The client-rules workbook is configuration: its path comes from the environment and rows are pinned."""
from pathlib import Path

import pytest

from backend.api_service import client_rules


def test_default_path_cites_the_pinned_rules():
    citation = client_rules.citation('Q17')
    assert citation['source_id'] == 'client:Q17'
    assert citation['ref'] == 'backend/api_service/client_rules.xlsx'
    assert citation['locator'] == 'sheet:Client Q&A|row:18'
    assert citation['label'] == 'Client Q17'
    for rule, row in [('Q14', 15), ('Q16', 17), ('Q29', 30), ('Q43', 44)]:
        assert client_rules.citation(rule)['locator'] == f'sheet:Client Q&A|row:{row}'
        assert client_rules.citation(rule)['label'] == f'Client {rule}'


def test_env_path_parameterises_the_workbook(tmp_path, monkeypatch):
    override = tmp_path / 'rules-copy.xlsx'
    shutil_copy = Path(client_rules.__file__).resolve().parent / 'client_rules.xlsx'
    override.write_bytes(shutil_copy.read_bytes())
    monkeypatch.setenv('CAPSTONE_CLIENT_RULES_PATH', str(override))
    citation = client_rules.citation('Q17')
    assert citation['ref'] == str(override)
    assert citation['source_id'] == 'client:Q17'
    monkeypatch.setenv('CAPSTONE_CLIENT_RULES_PATH', '   ')  # blank falls back to the default
    assert client_rules.citation('Q17')['ref'] == 'backend/api_service/client_rules.xlsx'


def test_missing_or_edited_file_is_not_citable(tmp_path, monkeypatch):
    monkeypatch.setenv('CAPSTONE_CLIENT_RULES_PATH', str(tmp_path / 'absent.xlsx'))
    assert client_rules.citation('Q17') is None


def test_changed_pinned_answer_is_never_cited(monkeypatch):
    monkeypatch.setitem(client_rules.ANSWERS, 'Q17', 'A paraphrased rule is not the client answer.')
    assert client_rules.citation('Q17') is None


def test_unconfirmed_status_is_never_cited(monkeypatch):
    def fake_workbook(path):
        assert Path(path).is_file()
        return {'Client Q&A': [
            (17, ['Q17', '2026-11-19', 'question', client_rules.ANSWERS['Q17'], 'Draft']),
        ]}
    monkeypatch.setattr(client_rules, 'read_workbook', fake_workbook)
    assert client_rules.citation('Q17') is None


def test_unknown_rule_and_bad_shape_return_none():
    assert client_rules.citation('Q99') is None

    def sparse_workbook(path):
        return {'Client Q&A': [(1, ['Q17'])]}
    client_rules.read_workbook, original = sparse_workbook, client_rules.read_workbook
    try:
        assert client_rules.citation('Q17') is None
    finally:
        client_rules.read_workbook = original
