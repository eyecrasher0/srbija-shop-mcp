import subprocess

from srbija_shop import setup


def run(monkeypatch, capsys, claude, code=0):
    calls = []

    def fake(argv, **_):
        calls.append(argv[1:])
        return subprocess.CompletedProcess(argv, code)

    monkeypatch.setattr(setup.shutil, "which", lambda name: claude if name == "claude" else "/bin/srbija-shop-mcp")
    monkeypatch.setattr(setup.subprocess, "run", fake)
    monkeypatch.setattr(setup.sys, "argv", ["pytest"])
    setup.main()
    return calls, capsys.readouterr().out


def test_connects_claude_code(monkeypatch, capsys):
    calls, out = run(monkeypatch, capsys, "/bin/claude")
    assert calls[-1] == ["mcp", "add", "--scope", "user", "srbija-shop", "--", "/bin/srbija-shop-mcp"]
    assert "✓" in out


def test_prints_settings_without_claude_or_on_failure(monkeypatch, capsys):
    for claude, code in ((None, 0), ("/bin/claude", 1)):
        _, out = run(monkeypatch, capsys, claude, code)
        assert '"command": "/bin/srbija-shop-mcp"' in out and "✓" not in out
