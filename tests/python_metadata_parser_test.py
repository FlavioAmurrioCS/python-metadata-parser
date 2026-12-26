from __future__ import annotations

import io
import json
import zipfile
from typing import TYPE_CHECKING

import pytest

from python_metadata_parser import __main__ as cli
from python_metadata_parser import core_metadata
from python_metadata_parser import pep0723
from python_metadata_parser import pyproject
from python_metadata_parser import wheel

if TYPE_CHECKING:
    from pathlib import Path

METADATA = """\
Metadata-Version: 2.4
Name: Mi_Paquete
Version: 1.2.0
Summary: Analiza paquetes
Keywords: uno, dos
Author-email: Lucia Gomez <lucia@example.com>, Wang Wei <wei@example.com>
Dynamic: version
Requires-Dist: attrs>=23
Requires-Dist: colorama; os_name == "nt"
Requires-Dist: rich; extra == "color"
Project-URL: Source, https://example.com/src

नमस्ते
"""

SCRIPT = """\
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "attrs",
# ]
# ///

print("hola")
"""


@pytest.fixture
def wheel_path(tmp_path: Path) -> Path:
    path = tmp_path / "mi_paquete-1.2.0-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mi_paquete/__init__.py", "import os.path\nfrom json import loads\n")
        z.writestr("mi_paquete-1.2.0.dist-info/METADATA", METADATA.encode())
        z.writestr("mi_paquete-1.2.0.dist-info/WHEEL", "Wheel-Version: 1.0\n")
        z.writestr(
            "mi_paquete-1.2.0.dist-info/entry_points.txt",
            "[console_scripts]\npaquete = mi_paquete:main\n",
        )
        z.writestr("mi_paquete-1.2.0.dist-info/RECORD", "mi_paquete/__init__.py,sha256=x,46\n")
    return path


def test_main_prints_pyproject_for_a_wheel(
    wheel_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main([str(wheel_path)]) == 0
    project = json.loads(capsys.readouterr().out)
    assert project["name"] == "mi-paquete"
    assert project["description"] == "Analiza paquetes"
    assert project["dynamic"] == ["version"]
    assert project["keywords"] == ["uno", "dos"]
    assert project["authors"] == [
        {"name": "Lucia Gomez", "email": "lucia@example.com"},
        {"name": "Wang Wei", "email": "wei@example.com"},
    ]
    assert project["dependencies"] == ["attrs>=23", 'colorama; os_name == "nt"']
    assert project["optional-dependencies"] == {"color": ["rich"]}
    assert project["urls"] == {"Source": "https://example.com/src"}


def test_main_prints_raw_metadata_for_a_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "METADATA"
    path.write_text(METADATA, encoding="utf-8")
    assert cli.main([str(path), "--output", "raw"]) == 0
    raw = json.loads(capsys.readouterr().out)
    assert raw["Name"] == "Mi_Paquete"
    assert raw["Dynamic"] == ["version"]


def test_main_downloads_a_url(
    wheel_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def urlopen(_request: object) -> io.BytesIO:
        return io.BytesIO(wheel_path.read_bytes())

    monkeypatch.setattr(cli, "urlopen", urlopen)
    assert cli.main(["https://example.com/mi_paquete.whl"]) == 0
    assert json.loads(capsys.readouterr().out)["version"] == "1.2.0"


def test_loads_and_dumps_round_trip() -> None:
    data = core_metadata.loads(METADATA)
    assert data.get("Requires-Dist") == [
        "attrs>=23",
        'colorama; os_name == "nt"',
        'rich; extra == "color"',
    ]
    assert core_metadata.loads(core_metadata.dumps(data)) == data


def test_loads_keeps_non_ascii_text() -> None:
    data = core_metadata.loads("Name: paquete\nSummary: señal 信号\n\nनमस्ते\n")
    assert data.get("Summary") == "señal 信号"
    assert data["Body"] == "नमस्ते\n"


@pytest.mark.parametrize("convert", [bytes, bytearray])
def test_loads_reads_bytes_as_utf_8(convert: type[bytes | bytearray]) -> None:
    text = "Name: paquete\nSummary: señal 信号\n\nनमस्ते\n"
    assert core_metadata.loads(convert(text.encode())) == core_metadata.loads(text)


def test_loads_replaces_invalid_utf_8() -> None:
    data = core_metadata.loads("Name: paquete\nSummary: señal\n\n".encode("latin-1"))
    assert data.get("Summary") == "se\ufffdal"


def test_loads_turns_surrogate_escapes_into_str() -> None:
    data = core_metadata.loads("Name: paquete\nSummary: se\udcf1al\n\n")
    assert isinstance(data.get("Summary"), str)


def test_deprecated_fields_move_to_their_replacements() -> None:
    data = core_metadata.loads(
        "Name: viejo\nVersion: 1\nHome-page: https://example.com\n"
        "Download-URL: https://example.com/dl\nRequires: uno\nProvides: dos\nObsoletes: tres\n\n"
    )
    updated = core_metadata.update_deprecated_metadata_fields(data)
    assert updated.get("Project-URL") == [
        "Homepage, https://example.com",
        "Download, https://example.com/dl",
    ]
    assert updated.get("Requires-Dist") == ["uno"]
    assert updated.get("Provides-Dist") == ["dos"]
    assert updated.get("Obsoletes-Dist") == ["tres"]


def test_empty_deprecated_fields_are_dropped() -> None:
    data = core_metadata.loads("Name: viejo\nVersion: 1\nHome-page: \nDownload-URL: \n\n")
    assert "Project-URL" not in core_metadata.update_deprecated_metadata_fields(data)


def test_email_parser_treats_an_empty_name_as_missing() -> None:
    expected = [{"name": "Lucía", "email": "lucia@example.com"}]
    assert core_metadata.email_parser("", "Lucía <lucia@example.com>") == expected
    assert core_metadata.email_parser("Lucía", "lucia@example.com") == expected
    assert core_metadata.email_parser("Lucía", "") == []


def test_wheel_without_metadata_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "vacio.whl"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("vacio.py", "")
    with pytest.raises(ValueError, match="No \\.dist-info/METADATA"):
        core_metadata.load_whl_file(str(path))


def test_load_wheel_package(wheel_path: Path) -> None:
    package = wheel.load_wheel_package(str(wheel_path))
    assert package["python_files"] == {"mi_paquete/__init__.py": {"imports": ["json", "os"]}}
    assert package["dist_info"]["entry_points.txt"] == {
        "console_scripts": {"paquete": "mi_paquete:main"}
    }
    assert package["dist_info"]["top_level.txt"] == ["mi_paquete"]


def test_load_wheel_package_with_a_data_folder(tmp_path: Path) -> None:
    path = tmp_path / "datos-1.0-py3-none-any.whl"
    script = "datos-1.0.data/scripts/datos.py"
    config = "datos-1.0.data/data/etc/datos/config.json"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("datos/__init__.py", "")
        z.writestr(script, "")
        z.writestr(config, "{}")
        z.writestr("datos-1.0.data/otro/x", "")
        z.writestr("datos-1.0.dist-info/METADATA", "Name: datos\nVersion: 1.0\n\n")
        z.writestr("datos-1.0.dist-info/RECORD", f"datos/__init__.py,,\n{script},,\n{config},,\n")
    package = wheel.load_wheel_package(str(path))
    assert package["data"] == {
        "purelib": [],
        "platlib": [],
        "headers": [],
        "scripts": [script],
        "data": [config],
    }
    assert package["dist_info"]["top_level.txt"] == ["datos"]


def test_pyproject_loads() -> None:
    assert pyproject.loads('[project]\nname = "señal"\n') == {"project": {"name": "señal"}}


def test_read_script_metadata() -> None:
    assert pep0723.read(SCRIPT) == {"requires-python": ">=3.11", "dependencies": ["attrs"]}
    assert pep0723.read('print("hola")\n') is None
    with pytest.raises(ValueError, match="Multiple script blocks found"):
        pep0723.read(SCRIPT + "\n" + SCRIPT)


def test_add_script_dependency() -> None:
    updated = pep0723.read(pep0723.add(SCRIPT, "rich"))
    assert updated is not None
    assert updated["dependencies"] == ["attrs", "rich"]
