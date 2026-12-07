from app.ui.boot import BootLine, build_lines, format_line, should_finish

H = [{"name": "Server", "ping": True, "winrm": True},
     {"name": "PC-005", "ping": True, "winrm": True},
     {"name": "PC-014", "ping": False, "winrm": False}]


def test_all_ok():
    ls = build_lines("Server", H, None, True)
    assert [l.status for l in ls] == ["OK", "OK", "WARN", "OK"]
    assert "1/2 online" in ls[2].text


def test_server_winrm_down_is_fail():
    h = [{"name": "Server", "ping": True, "winrm": False}]
    assert build_lines("Server", h, None, True)[1].status == "FAIL"


def test_server_name_case_insensitive():
    h = [{"name": "SERVER", "ping": True, "winrm": True}, {"name": "PC-005", "ping": True, "winrm": True}]
    ls = build_lines("Server", h, None, True)
    assert ls[1].status == "OK" and "1/1 online" in ls[2].text


def test_deadline_marks_pending():
    ls = build_lines("Server", None, None, False)
    assert ls[1].status == ls[2].status == "PEND"
    assert "verificação em andamento" in ls[1].text
    assert ls[3].status == "PEND" and "pendente" in ls[3].text


def test_error_is_fail_truncated():
    ls = build_lines("Server", None, "x" * 100, True)
    assert ls[1].status == "FAIL" and len(ls[1].text) <= 80


def test_should_finish():
    assert not should_finish(3.0, True)
    assert should_finish(3.6, True)
    assert not should_finish(6.0, False)
    assert should_finish(8.0, False)


def test_format_line_width():
    s = format_line(BootLine("loading config/hub.json", "OK"))
    assert s.endswith("[ OK ]") and len(s) == 44 + len(" [ OK ]")
