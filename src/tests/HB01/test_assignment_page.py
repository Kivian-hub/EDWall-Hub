from base64 import b64encode
from hashlib import sha256
from server import __main__ as server


def test_assignment_page_has_no_dynamic_script_content():
    first, policy = server.assignment_page('Alice "A" & B', "R01")
    second, other = server.assignment_page("Bob", "R15")
    assert 'Alice &quot;A&quot; &amp; B' in first
    assert 'data-role="R01"' in first
    assert 'data-role="R15"' in second
    script = first.split("<script>", 1)[1].split("</script>", 1)[0]
    assert script == second.split("<script>", 1)[1].split("</script>", 1)[0]
    assert "Alice" not in script and "@@ACCOUNT@@" not in first
    assert policy == other == "sha256-" + b64encode(sha256(script.encode()).digest()).decode()
