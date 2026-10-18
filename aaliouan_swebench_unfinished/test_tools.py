"""
Tool test harness for the SWE-bench MCP server tools.

Run locally (Docker daemon must be running):
    uv run pytest aaliouan_swebench_unfinished/test_tools.py -v

What this does:
    - starts ONE container for the whole module
    - writes a known fixture file inside it (/testbed/sample.py) with known content
    - calls each tool THROUGH THE MCP PROTOCOL (fastmcp Client connected
      in-memory to the server) and asserts on the result

The DockerManager tests still call exec_command directly: they test the
exec contract, not an MCP tool.
"""

import pytest
from fastmcp import Client

from aaliouan_swebench_unfinished.swebench_server import SWEBenchServer

IMAGE = "swebench/sweb.eval.x86_64.sympy_1776_sympy-23534:latest"

# A fixture file with content we fully control, so assertions are exact.
# Note the deliberately nasty bits: a line with a colon in it, an apostrophe,
# and a path we can later make awkward.
SAMPLE = """\
def validate_email(addr):
    # config: {"strict": True}
    if "@" not in addr:
        return False
    return True


class EmailChecker:
    def run(self, addr):
        return validate_email(addr)
"""


@pytest.fixture(scope="module")
def server():
    """One container + server for all tests; torn down at the end."""
    srv = SWEBenchServer(docker_image=IMAGE, transport="stdio")
    dm = srv.docker_manager

    # create the fixture file inside the container, at /testbed
    dm.exec_command(["mkdir", "-p", "/testbed"])
    # write SAMPLE via a here-doc-free, injection-free method: python stdin
    dm.exec_command([
        "python", "-c",
        "import sys,pathlib; pathlib.Path('/testbed/sample.py').write_text(sys.argv[1])",
        SAMPLE,
    ])
    yield srv
    # teardown: stop + remove the container no matter what
    try:
        dm.shutdown_container()
    except Exception as e:
        print(f"teardown warning: {e}")


@pytest.fixture(scope="module")
def anyio_backend():
    # module scope so the module-scoped async `client` fixture can use it
    return "asyncio"


@pytest.fixture(scope="module")
async def client(server):
    """One MCP client session, connected in-memory to the FastMCP server."""
    async with Client(server.server) as c:
        yield c


async def call(client, tool: str, **arguments) -> dict:
    """Call a tool over MCP and return its structured result (the dict)."""
    result = await client.call_tool(tool, arguments)
    return result.structured_content


# ---------- DockerManager level (exec_command contract) ------------------

def test_exec_returns_output_and_exit_code(server):
    dm = server.docker_manager
    res = dm.exec_command(["echo", "hello"])
    assert res["exit_code"] == 0
    assert "hello" in res["output"]


def test_exec_nonzero_exit_code_is_reported(server):
    dm = server.docker_manager
    res = dm.exec_command(["false"])          # /bin/false exits 1
    assert res["exit_code"] != 0


def test_exec_list_form_is_injection_safe(server):
    """List form must treat a nasty arg as ONE literal argument, not shell."""
    dm = server.docker_manager
    payload = "a; echo PWNED; b"
    res = dm.exec_command(["echo", payload])
    # the WHOLE payload should come back verbatim; 'PWNED' must NOT be on its own
    assert payload in res["output"]
    assert "PWNED\n" not in res["output"].replace(payload, "")


def test_exec_string_form_runs_a_pipe(server):
    dm = server.docker_manager
    res = dm.exec_command("printf 'a\\nb\\nc\\n' | wc -l")
    assert res["output"].strip() == "3"


def test_exec_timeout_fires(server):
    """A command exceeding the timeout must be killed, not hang forever."""
    dm = server.docker_manager
    res = dm.exec_command(["sleep", "30"], timeout=2)
    # `timeout` returns 124 when it kills the command
    assert res["exit_code"] != 0


def test_exec_default_workdir_is_testbed(server):
    dm = server.docker_manager
    res = dm.exec_command(["pwd"])
    assert res["output"].strip() == "/testbed"


# ---------- MCP layer ----------------------------------------------------

@pytest.mark.anyio
async def test_all_tools_are_exposed_over_mcp(client):
    names = {t.name for t in await client.list_tools()}
    expected = {
        "read_file", "edit_file", "list_files", "search_code",
        "search_function_or_class_definition_in_code", "find_references",
        "get_patch", "run_command",
    }
    assert expected <= names


# ---------- read_file ----------------------------------------------------

@pytest.mark.anyio
async def test_read_file_basic_range(client):
    res = await call(client, "read_file",
                     filepath="/testbed/sample.py", start_line=1, end_line=2)
    assert "def validate_email" in res["output"]
    # line 3 (the 'if "@"...') must NOT appear when we asked for 1..2
    assert 'if "@" not in addr' not in res["output"]


@pytest.mark.anyio
async def test_read_file_line_with_colon_survives(client):
    # line 2 has a colon inside it; make sure it comes back intact
    res = await call(client, "read_file",
                     filepath="/testbed/sample.py", start_line=2, end_line=2)
    assert '"strict": True' in res["output"]


@pytest.mark.anyio
async def test_read_file_path_with_space(server, client):
    """A path containing a space must not break the command (shlex.quote)."""
    server.docker_manager.exec_command([
        "python", "-c",
        "import pathlib; pathlib.Path('/testbed/a b.py').write_text('x = 1\\n')",
    ])
    res = await call(client, "read_file",
                     filepath="/testbed/a b.py", start_line=1, end_line=1)
    assert "x = 1" in res["output"]


# ---------- edit_file (the critical one) ---------------------------------

@pytest.mark.anyio
async def test_edit_file_literal_replace(client):
    res = await call(client, "edit_file", filepath="/testbed/sample.py",
                     old_str="return False", new_str="return None")
    assert res["exit_code"] == 0
    res = await call(client, "read_file",
                     filepath="/testbed/sample.py", start_line=1, end_line=20)
    assert "return None" in res["output"]
    # restore for later tests
    await call(client, "edit_file", filepath="/testbed/sample.py",
               old_str="return None", new_str="return False")


@pytest.mark.anyio
async def test_edit_file_handles_regex_metachars(server, client):
    """old/new containing . * / [ ] & must be treated LITERALLY, not as regex."""
    server.docker_manager.exec_command([
        "python", "-c",
        "import pathlib; pathlib.Path('/testbed/meta.py').write_text('x = a.b[0] * 2\\n')",
    ])
    await call(client, "edit_file", filepath="/testbed/meta.py",
               old_str="a.b[0] * 2", new_str="C()")
    res = await call(client, "read_file",
                     filepath="/testbed/meta.py", start_line=1, end_line=1)
    assert "x = C()" in res["output"]


@pytest.mark.anyio
async def test_edit_file_apostrophe_in_value(server, client):
    server.docker_manager.exec_command([
        "python", "-c",
        "import pathlib; pathlib.Path('/testbed/q.py').write_text('msg = PLACEHOLDER\\n')",
    ])
    await call(client, "edit_file", filepath="/testbed/q.py",
               old_str="PLACEHOLDER", new_str='"it\'s fixed"')
    res = await call(client, "read_file",
                     filepath="/testbed/q.py", start_line=1, end_line=1)
    assert "it's fixed" in res["output"]


@pytest.mark.anyio
async def test_edit_file_missing_string_does_not_corrupt(client):
    """If old_str isn't present, the file must be unchanged and the error reported."""
    read_args = {"filepath": "/testbed/sample.py", "start_line": 1, "end_line": 20}
    before = (await call(client, "read_file", **read_args))["output"]
    res = await call(client, "edit_file", filepath="/testbed/sample.py",
                     old_str="THIS_DOES_NOT_EXIST", new_str="whatever")
    assert res["exit_code"] != 0
    assert "found 0 times" in res["errors"]
    after = (await call(client, "read_file", **read_args))["output"]
    assert before == after


# ---------- search tools -------------------------------------------------

@pytest.mark.anyio
async def test_search_code_finds_pattern_with_path_and_lineno(client):
    res = await call(client, "search_code",
                     pattern="validate_email", file_pattern="*.py")
    # format is now "path:line content"
    assert "/testbed/sample.py:1 def validate_email" in res["output"]


@pytest.mark.anyio
async def test_search_function_definition_matches_def_not_calls(client):
    res = await call(client, "search_function_or_class_definition_in_code",
                     name="validate_email")
    assert "def validate_email" in res["output"]
    # the call site inside EmailChecker.run must not be reported
    assert "return validate_email(addr)" not in res["output"]


@pytest.mark.anyio
async def test_search_finds_class_definition(client):
    res = await call(client, "search_function_or_class_definition_in_code",
                     name="EmailChecker")
    assert "class EmailChecker" in res["output"]


@pytest.mark.anyio
async def test_find_references_finds_definition_and_call(client):
    res = await call(client, "find_references", name="validate_email")
    assert "def validate_email" in res["output"]
    assert "return validate_email(addr)" in res["output"]


# ---------- list_files ---------------------------------------------------

@pytest.mark.anyio
async def test_list_files_matches_pattern(client):
    # /testbed holds the whole sympy repo: a broad "*.py" gets truncated,
    # so look for the exact fixture filename
    res = await call(client, "list_files", directory="/testbed", pattern="sample.py")
    assert "/testbed/sample.py" in res["output"].split()


# ---------- get_patch / run_command --------------------------------------

@pytest.mark.anyio
async def test_get_patch_reflects_an_edit(server, client):
    """After an edit, get_patch should contain a diff of that change."""
    # make /testbed a git repo with a committed baseline
    server.docker_manager.exec_command(
        "git init -q && git add -A && git -c user.email=a@b.c -c user.name=x commit -qm base",
        timeout=60,
    )
    await call(client, "edit_file", filepath="/testbed/sample.py",
               old_str="return True", new_str="return 1")
    patch = (await call(client, "get_patch"))["output"]
    assert "sample.py" in patch
    assert "return 1" in patch
    # restore
    await call(client, "edit_file", filepath="/testbed/sample.py",
               old_str="return 1", new_str="return True")


@pytest.mark.anyio
async def test_run_command_respects_workdir(client):
    res = await call(client, "run_command", command="pwd", workdir="/tmp")
    assert res["output"].strip() == "/tmp"


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v"]))
