from club_calendar import console


def test_actions_output_preserves_text_without_extra_commands(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    for writer in (console.log, console.warn, console.error):
        writer("Maç %10\r\nİstanbul")
    assert capsys.readouterr().out.splitlines() == [
        r"LOG: Maç %10\r\nİstanbul",
        "::warning::Maç %2510%0D%0Aİstanbul",
        "::error::Maç %2510%0D%0Aİstanbul",
    ]


def test_local_warning_remains_plain_text(monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    console.warn("İlk satır\nİkinci satır")
    assert capsys.readouterr().out == "UYARI: İlk satır\nİkinci satır\n"
