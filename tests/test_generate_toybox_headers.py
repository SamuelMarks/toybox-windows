"""Unit tests for ``cmake/GenerateToyboxHeaders.cmake`` and ``CMakeLists.txt``."""

from __future__ import annotations

import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from scripts.update_coverage_shields import build_clean_git_env

REPO_ROOT = Path(__file__).resolve().parent.parent
CMAKE_SCRIPT = REPO_ROOT / "cmake" / "GenerateToyboxHeaders.cmake"


def _rmtree_readonly_safe(root: Path) -> None:
    """Recursively delete ``root``, clearing read-only bits on nested paths first.

    Git marks loose object and pack files under ``.git/objects/`` as read-only
    (``0o444`` / ``FILE_ATTRIBUTE_READONLY``). On Windows NTFS, ``DeleteFileW``
    (invoked by ``shutil.rmtree``) raises ``PermissionError`` (``WinError 5``)
    unless write permission (``stat.S_IWRITE``) is restored prior to unlinking.

    Args:
        root: Directory tree to remove recursively.
    """
    root.chmod(root.stat().st_mode | stat.S_IWRITE)
    for entry in root.rglob("*"):
        entry.chmod(entry.stat().st_mode | stat.S_IWRITE)
    shutil.rmtree(root)


def _create_mock_toybox_tree(root: Path) -> Path:
    """Create a synthetic ``toybox`` source tree in ``root`` for CMake unit testing.

    Args:
        root: Base directory in which to create ``toybox/``.

    Returns:
        Path to the created synthetic ``toybox`` directory.
    """
    nl = chr(10)
    tab = chr(9)
    bs = chr(92)
    tb = root / "toybox"
    lib_dir = tb / "lib"
    posix_dir = tb / "toys" / "posix"
    other_dir = tb / "toys" / "other"
    lib_dir.mkdir(parents=True)
    posix_dir.mkdir(parents=True)
    other_dir.mkdir(parents=True)

    (tb / "toys.h").write_text(f'#define TOYBOX_VERSION "0.8.15"{nl}', encoding="utf-8")
    (tb / "main.c").write_text(f"/* main.c */{nl}", encoding="utf-8")
    (lib_dir / "args.c").write_text(f"/* args.c */{nl}", encoding="utf-8")
    (lib_dir / "lib.h").write_text(f"/* lib.h */{nl}", encoding="utf-8")

    (tb / "Config.in").write_text(
        nl.join(
            [
                "# Comment line",
                'mainmenu "Toybox Configuration"',
                "",
                "config TOYBOX",
                '  bool "Toybox"',
                "  default y",
                "  help",
                "",
                f"{tab}Toybox multicall binary.",
                f"{tab}  Indented detail line.",
                "",
                "config TOYBOX_UID_SYS",
                '  int "First system UID"',
                "  default 100",
                "",
                "endmenu",
                "",
            ]
        ),
        encoding="utf-8",
    )

    (posix_dir / "cat.c").write_text(
        nl.join(
            [
                "/* cat.c",
                (
                    'USE_CAT(NEWTOY(cat, "u"USE_CAT_V("vte")'
                    'SKIP_TOYBOX_LSM_NONE("Z:")"(long-opt)~(bare-long)n#<1=-2[+uv]", '
                    "TOYFLAG_BIN))"
                ),
                "USE_EGREP(OLDTOY(egrep, cat, TOYFLAG_BIN))",
                "",
                "config CAT",
                '  bool "cat"',
                "  default y",
                "  help",
                "    usage: cat [-u] [FILE...]",
                "",
                "    Copy files to stdout.",
                "*/",
                "#define FOR_cat",
                '#include "toys.h"',
                "GLOBALS(",
                "  char *opt;",
                "  long count;",
                ")",
                "TAGGED_ARRAY(CAT_TAG,",
                '  {"alpha"}, {"beta-1"},',
                ")",
                "void cat_main(void) {}",
                "",
            ]
        ),
        encoding="utf-8",
    )

    (other_dir / "emptyglob.c").write_text(
        nl.join(
            [
                "/* emptyglob.c",
                f'USE_TRUE(NEWTOY(true, "{bs}200", TOYFLAG_BIN))',
                "USE_FALSE(NEWTOY(false, 0, TOYFLAG_BIN))",
                "config TRUE",
                '  bool "true"',
                "  help",
                "    Return zero.",
                "config NOHELP_SYM",
                '  bool "nohelp"',
                "*/",
                "#define FOR_true",
                "GLOBALS(  int inline_field;",
                ")",
                "#define FOR_false",
                "GLOBALS(",
                ")",
                "#define FOR_false",
                "GLOBALS(",
                ")",
                "TAGGED_ARRAY(EMPTY_INVALID)",
                "",
            ]
        ),
        encoding="utf-8",
    )

    return tb


def test_cmake_script_mode_integration(tmp_path: Path) -> None:
    """Verify ``cmake/GenerateToyboxHeaders.cmake`` in CMake script mode.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    tb_dir = _create_mock_toybox_tree(tmp_path)
    out_win = tmp_path / "cmake_out_win"
    out_dos = tmp_path / "cmake_out_dos"

    res_win = subprocess.run(
        [
            "cmake",
            f"-DTOYBOX_DIR={tb_dir}",
            f"-DOUT_DIR={out_win}",
            "-P",
            str(CMAKE_SCRIPT),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_win.returncode == 0, res_win.stderr
    for gen_file in ("config.h", "newtoys.h", "flags.h", "globals.h", "tags.h", "help.h"):
        assert (out_win / "generated" / gen_file).is_file()
    assert (out_win / "enabled_sources.cmake").is_file()
    assert (out_win / "sys" / "mount.h").is_file()
    assert (out_win / "syslog.h").is_file()

    cfg_h = (out_win / "generated" / "config.h").read_text(encoding="utf-8")
    assert "#define CFG_CAT 1" in cfg_h
    assert "#define CFG_DF 1" in cfg_h
    assert "#define CFG_TOYBOX_UID_SYS 100" in cfg_h

    flags_h = (out_win / "generated" / "flags.h").read_text(encoding="utf-8")
    assert "#ifdef FOR_cat" in flags_h
    assert "#define OPTSTR_false 0" in flags_h
    assert "#define FLAG_X00 (1LL<<0)" in flags_h

    globals_h = (out_win / "generated" / "globals.h").read_text(encoding="utf-8")
    assert "intptr_t count;" in globals_h
    assert "int _dummy;" in globals_h

    tags_h = (out_win / "generated" / "tags.h").read_text(encoding="utf-8")
    assert "#define CAT_TAG_alpha" in tags_h
    assert "#define _CAT_TAG_beta_1" in tags_h

    help_h = (out_win / "generated" / "help.h").read_text(encoding="utf-8")
    assert '#define HELP_cat "' in help_h
    assert '#define HELP_toybox "' in help_h

    res_dos = subprocess.run(
        [
            "cmake",
            f"-DTOYBOX_DIR={tb_dir}",
            f"-DOUT_DIR={out_dos}",
            "-DTARGET_DOS=ON",
            "-DFETCH_TOYBOX=ON",
            "-P",
            str(CMAKE_SCRIPT),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_dos.returncode == 0, res_dos.stderr
    dos_cfg_h = (out_dos / "generated" / "config.h").read_text(encoding="utf-8")
    assert "#define CFG_DF 0" in dos_cfg_h

    # Error path when TOYBOX_DIR is missing
    res_err = subprocess.run(
        ["cmake", "-P", str(CMAKE_SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_err.returncode != 0
    assert "TOYBOX_DIR is required" in res_err.stderr

    # Error path when TOYBOX_DIR is invalid (missing toys.h)
    bad_dir = tmp_path / "bad_tb"
    bad_dir.mkdir()
    res_bad = subprocess.run(
        [
            "cmake",
            f"-DTOYBOX_DIR={bad_dir}",
            f"-DOUT_DIR={out_win}",
            "-P",
            str(CMAKE_SCRIPT),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_bad.returncode != 0
    assert "Invalid toybox source directory" in res_bad.stderr


def _git(repo: Path, *args: str) -> str:
    """Execute a Git command in ``repo`` with isolated identity and signing disabled.

    Args:
        repo: Working directory of the Git repository.
        *args: Git subcommand and arguments.

    Returns:
        Stripped standard output from the Git command.
    """
    res = subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
            *args,
        ],
        cwd=repo,
        env=build_clean_git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    return res.stdout.strip()


def test_auto_win_msvc_tracks_latest_master(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ``auto-win-msvc`` is unpinned and reconfigures always pull latest ``master``.

    Args:
        tmp_path: Pytest temporary directory fixture.
        monkeypatch: Pytest monkeypatch fixture.
    """
    nl = chr(10)
    sentinel_index = tmp_path / "outer_index.lock"
    sentinel_index.write_text("UNTOUCHED", encoding="utf-8")
    monkeypatch.setenv("GIT_INDEX_FILE", str(sentinel_index))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "outer_git_dir"))

    cmake_lists = (REPO_ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    assert 'set(AUTO_WIN_MSVC_GIT_TAG "origin/master"' in cmake_lists
    assert "FETCHCONTENT_UPDATES_DISCONNECTED_AUTO_WIN_MSVC OFF" in cmake_lists
    assert "GIT_REMOTE_UPDATE_STRATEGY CHECKOUT" in cmake_lists

    ci_yml = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert ci_yml.count("repository: SamuelMarks/auto-win-msvc") == 4
    assert ci_yml.count("ref: master") == 4
    assert "msdos_testing: true" in ci_yml
    assert "run_dos_watcom_matrix.sh" in ci_yml
    assert re.search(r"ref:\s*[0-9a-f]{7,40}\b", ci_yml) is None

    precommit_yml = (REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "id: build-msdos" in precommit_yml
    assert "id: test-msdos" in precommit_yml
    assert "precommit_matrix.py" in precommit_yml

    tb_dir = _create_mock_toybox_tree(tmp_path)
    awm_remote = tmp_path / "awm_remote"
    awm_remote.mkdir()
    _git(awm_remote, "init")
    _git(awm_remote, "checkout", "-B", "master")

    awm_cmake = awm_remote / "CMakeLists.txt"
    base_awm_cmake = nl.join(
        [
            "cmake_minimum_required(VERSION 3.15)",
            "project(auto-win-msvc LANGUAGES NONE)",
            "add_library(auto-win-msvc INTERFACE)",
        ]
    )
    awm_cmake.write_text(f"{base_awm_cmake}{nl}# rev 1{nl}", encoding="utf-8")
    _git(awm_remote, "add", "CMakeLists.txt")
    _git(awm_remote, "commit", "-m", "initial master")
    sha1 = _git(awm_remote, "rev-parse", "HEAD")

    clean_env = build_clean_git_env()
    build_dir = tmp_path / "build_awm"
    res1 = subprocess.run(
        [
            "cmake",
            "-B",
            str(build_dir),
            "-S",
            str(REPO_ROOT),
            "-DCMAKE_C_COMPILER_WORKS=TRUE",
            f"-DTOYBOX_SOURCE_DIR={tb_dir.as_posix()}",
            "-DAUTO_WIN_MSVC_FORCE_FETCH=ON",
            f"-DAUTO_WIN_MSVC_GIT_REPOSITORY={awm_remote.as_posix()}",
            "-DAUTO_WIN_MSVC_GIT_TAG=master",
            "-DFETCHCONTENT_UPDATES_DISCONNECTED=ON",
            "-DBUILD_TESTING=OFF",
        ],
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res1.returncode == 0, res1.stderr
    fetched_dir = build_dir / "_deps" / "auto_win_msvc-src"
    assert _git(fetched_dir, "rev-parse", "HEAD") == sha1

    # Advance remote master (fast-forward) and ensure reconfigure pulls sha2
    awm_cmake.write_text(f"{base_awm_cmake}{nl}# rev 2{nl}", encoding="utf-8")
    _git(awm_remote, "add", "CMakeLists.txt")
    _git(awm_remote, "commit", "-m", "second master commit")
    sha2 = _git(awm_remote, "rev-parse", "HEAD")
    assert sha2 != sha1

    res2 = subprocess.run(
        ["cmake", "-B", str(build_dir), "-S", str(REPO_ROOT)],
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res2.returncode == 0, res2.stderr
    assert _git(fetched_dir, "rev-parse", "HEAD") == sha2

    # Rewrite remote master history (force-push equivalent) and ensure reconfigure pulls sha3
    awm_cmake.write_text(f"{base_awm_cmake}{nl}# rev 3 rewritten{nl}", encoding="utf-8")
    _git(awm_remote, "add", "CMakeLists.txt")
    _git(awm_remote, "commit", "--amend", "-m", "rewritten master commit")
    sha3 = _git(awm_remote, "rev-parse", "HEAD")
    assert sha3 not in {sha1, sha2}

    # Also pass uncleaned environment to verify CMakeLists.txt itself unsets GIT_* vars
    res3 = subprocess.run(
        ["cmake", "-B", str(build_dir), "-S", str(REPO_ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res3.returncode == 0, res3.stderr
    assert _git(fetched_dir, "rev-parse", "HEAD") == sha3
    assert sentinel_index.read_text(encoding="utf-8") == "UNTOUCHED"
    _rmtree_readonly_safe(build_dir)
    _rmtree_readonly_safe(awm_remote)
    assert not build_dir.exists()
    assert not awm_remote.exists()


def test_cmake_target_hygiene_and_no_globals() -> None:
    """Verify CMake files use ``target_*`` commands and omit globals or dead options."""
    cmake_lists = (REPO_ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    codegen_cmake = CMAKE_SCRIPT.read_text(encoding="utf-8")
    vagrantfile = (REPO_ROOT / "vagrant" / "dos" / "Vagrantfile").read_text(encoding="utf-8")

    assert "target_include_directories(toybox PRIVATE" in cmake_lists
    assert "target_link_libraries(toybox PRIVATE" in cmake_lists
    assert "target_compile_features(toybox PRIVATE c_std_11)" in cmake_lists
    assert "target_compile_definitions(toybox PRIVATE" in cmake_lists
    assert "target_compile_options(toybox PRIVATE" in cmake_lists
    assert "target_link_options(toybox PRIVATE" in cmake_lists

    assert re.search(r"(?m)^\s*include_directories\s*\(", cmake_lists) is None
    assert re.search(r"(?m)^\s*add_definitions\s*\(", cmake_lists) is None
    assert re.search(r"(?m)^\s*add_compile_options\s*\(", cmake_lists) is None
    assert re.search(r"(?m)^\s*add_compile_definitions\s*\(", cmake_lists) is None
    assert re.search(r"(?m)^\s*link_libraries\s*\(", cmake_lists) is None
    assert re.search(r"(?m)^\s*link_directories\s*\(", cmake_lists) is None

    assert "CMAKE_C_STANDARD" not in cmake_lists
    assert "CMAKE_C_FLAGS_INIT" not in cmake_lists
    assert "CMAKE_C_FLAGS_DEBUG" not in cmake_lists
    assert "CMAKE_EXE_LINKER_FLAGS_DEBUG" not in cmake_lists
    assert "set(CMAKE_C_FLAGS " not in cmake_lists
    assert "CMAKE_OSX_ARCHITECTURES" not in cmake_lists
    assert "AUTO_WIN_MSVC_BUILD_TESTS" not in cmake_lists
    assert "CMP0091" not in cmake_lists
    assert "CMP0135" not in cmake_lists
    assert "CMP0141" not in cmake_lists
    assert "shlwapi" not in cmake_lists
    assert "bcrypt" not in cmake_lists
    assert "dos4gw.exe" not in cmake_lists

    assert "toybox_parse_version" not in codegen_cmake
    assert "PYTHON_EXECUTABLE" not in codegen_cmake

    assert "CMAKE_C_STANDARD" not in vagrantfile
    assert "target_compile_features(dosmath PUBLIC c_std_90)" in vagrantfile


def test_patched_toybox_llp64_and_ci_safeguards(tmp_path: Path) -> None:
    """Verify LLP64 source staging, ``arc4random_buf`` hookup, DOS prompt cleanup, and CI guards.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    nl = chr(10)
    tb_dir = _create_mock_toybox_tree(tmp_path)
    pending_dir = tb_dir / "toys" / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)

    orig_lib_h = nl.join(
        [
            "struct dirtree {",
            "  long extra; // place for user to store their stuff (can be pointer)",
            "};",
            "",
        ]
    )
    orig_lib_c = nl.join(
        [
            "  if (1 < (long)tempfile2zap) unlink(tempfile2zap);",
            'out+=sprintf(out, "-%02x"+!(0x550&(1<<i)), uuid[i]);',
            "",
        ]
    )
    orig_port_c = f'  xreadall(fd = xopen("/dev/urandom", O_RDONLY), buf, buflen);{nl}'
    orig_main_c = f"    if (labs((long)toys.stacktop-(long)&which)>24000) return;{nl}"
    orig_sed_c = nl.join(
        [
            "/* sed.c",
            'USE_SED(NEWTOY(sed, "e*", TOYFLAG_BIN))',
            "config SED",
            '  bool "sed"',
            "  default y",
            "*/",
            "#define FOR_sed",
            "  command = (void *)(TT.restart ? ((unsigned long)TT.restart)-1",
            "    : (unsigned long)TT.pattern);",
            "TT.restart = (void *)(((unsigned long)command->next)+1);",
            'sprintf(toybuf, "%ld", TT.count);',
            "",
        ]
    )
    orig_bc_c = nl.join(
        [
            "/* bc.c",
            "USE_BC(NEWTOY(bc, 0, TOYFLAG_BIN))",
            "config BC",
            '  bool "bc"',
            "  default y",
            "*/",
            "  s = xmalloc(((unsigned long) ptr) - ((unsigned long) str) + 1);",
            "",
        ]
    )
    orig_csplit_c = nl.join(
        [
            "/* csplit.c",
            "USE_CSPLIT(NEWTOY(csplit, 0, TOYFLAG_BIN))",
            "config CSPLIT",
            '  bool "csplit"',
            "  default y",
            "*/",
            '      } else if (!sscanf(rule,"{%lu}",&TT.btc)) abrt("bad rule");',
            "",
        ]
    )

    (tb_dir / "lib" / "lib.h").write_text(orig_lib_h, encoding="utf-8")
    (tb_dir / "lib" / "lib.c").write_text(orig_lib_c, encoding="utf-8")
    (tb_dir / "lib" / "portability.c").write_text(orig_port_c, encoding="utf-8")
    (tb_dir / "main.c").write_text(orig_main_c, encoding="utf-8")
    (tb_dir / "toys" / "posix" / "sed.c").write_text(orig_sed_c, encoding="utf-8")
    (pending_dir / "bc.c").write_text(orig_bc_c, encoding="utf-8")
    (pending_dir / "csplit.c").write_text(orig_csplit_c, encoding="utf-8")

    out_dir = tmp_path / "gen_llp64"
    res = subprocess.run(
        [
            "cmake",
            f"-DTOYBOX_DIR={tb_dir}",
            f"-DOUT_DIR={out_dir}",
            "-P",
            str(CMAKE_SCRIPT),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr

    # Upstream synthetic source files remain 100% unmodified
    assert (tb_dir / "lib" / "lib.h").read_text(encoding="utf-8") == orig_lib_h
    assert (tb_dir / "lib" / "portability.c").read_text(encoding="utf-8") == orig_port_c
    assert (tb_dir / "toys" / "posix" / "sed.c").read_text(encoding="utf-8") == orig_sed_c

    patched = out_dir / "patched_toybox"
    assert "intptr_t extra;" in (patched / "lib" / "lib.h").read_text(encoding="utf-8")
    patched_lib_c = (patched / "lib" / "lib.c").read_text(encoding="utf-8")
    assert "(uintptr_t)tempfile2zap" in patched_lib_c
    assert "(unsigned char)uuid[i]" in patched_lib_c
    assert "arc4random_buf(buf, buflen);" in (patched / "lib" / "portability.c").read_text(
        encoding="utf-8"
    )
    assert "intptr_t _sdiff" in (patched / "main.c").read_text(encoding="utf-8")
    patched_sed = (patched / "toys" / "posix" / "sed.c").read_text(encoding="utf-8")
    assert "(uintptr_t)TT.restart" in patched_sed
    assert "(uintptr_t)TT.pattern" in patched_sed
    assert "(uintptr_t)command->next" in patched_sed
    assert "(uintptr_t) ptr" in (patched / "toys" / "pending" / "bc.c").read_text(encoding="utf-8")
    assert "TT.btc = (size_t)_btc_ul;" in (patched / "toys" / "pending" / "csplit.c").read_text(
        encoding="utf-8"
    )

    cmake_lists = (REPO_ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "/we4311" in cmake_lists and "/we4312" in cmake_lists
    assert "/wd4311" not in cmake_lists and "/wd4312" not in cmake_lists
    assert r"s.match?(/\\A[A-Za-z](?::[^>]*>|:|>)[ \\t]*\\z/)" in cmake_lists
    assert "-4[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[89abAB]" in cmake_lists

    ci_yml = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "FORCE_JAVASCRIPT_ACTIONS_TO_NODE24: true" in ci_yml
    assert "actions/cache@v4" not in ci_yml
    assert ci_yml.count("if errorlevel 1 exit /b %errorlevel%") == 4
    assert "$PSNativeCommandUseErrorActionPreference = $true" in ci_yml
    assert "winget install --id NSIS.NSIS" in ci_yml

    release_bat = (REPO_ROOT / "release.bat").read_bytes()
    assert b"\t" not in release_bat
    assert b"Release\\toybox.exe" in release_bat


def test_rmtree_readonly_safe_and_no_raw_rmtree(tmp_path: Path) -> None:
    """Verify ``_rmtree_readonly_safe`` removes read-only Git object trees and forbid raw calls.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    ro_root = tmp_path / "ro_git_tree"
    ro_obj_dir = ro_root / ".git" / "objects" / "0b"
    ro_obj_dir.mkdir(parents=True)
    ro_obj_file = ro_obj_dir / "5aef289413716c685711d9ce8e648598353e7c"
    ro_obj_file.write_bytes(b"immutable-git-loose-object")

    ro_obj_file.chmod(stat.S_IREAD)
    ro_obj_dir.chmod(stat.S_IREAD | stat.S_IEXEC)
    ro_root.chmod(stat.S_IREAD | stat.S_IEXEC)
    assert (ro_obj_file.stat().st_mode & stat.S_IWRITE) == 0

    _rmtree_readonly_safe(ro_root)
    assert not ro_root.exists()

    rmtree_call = "shutil." + "rmtree("
    this_file = Path(__file__).resolve()
    rmtree_files = [
        py_file.resolve()
        for folder in ("scripts", "tests")
        for py_file in (REPO_ROOT / folder).glob("*.py")
        for line in py_file.read_text(encoding="utf-8").splitlines()
        if rmtree_call in line
    ]
    assert rmtree_files == [this_file]
    assert this_file.read_text(encoding="utf-8").count(rmtree_call) == 1

    ci_yml = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert ci_yml.count("pytest --cov=scripts --cov=tests --cov-branch --cov-fail-under=100") == 2
