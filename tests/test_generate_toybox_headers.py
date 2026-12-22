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
    """Verify unpinned ``auto-win-msvc`` default ``master`` ref and tracking on reconfigure.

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
    assert 'set(AUTO_WIN_MSVC_GIT_TAG "master"' in cmake_lists
    assert re.search(r'AUTO_WIN_MSVC_GIT_TAG\s+"[0-9a-f]{7,40}"', cmake_lists) is None
    assert "FETCHCONTENT_UPDATES_DISCONNECTED_AUTO_WIN_MSVC OFF" in cmake_lists
    assert "GIT_REMOTE_UPDATE_STRATEGY CHECKOUT" in cmake_lists

    ci_yml = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert ci_yml.count("repository: SamuelMarks/auto-win-msvc") == 4
    assert ci_yml.count("ref: master") == 4
    assert "msdos_testing: true" in ci_yml
    assert "run_dos_watcom_matrix.sh" in ci_yml
    assert re.search(r"ref:\s*[0-9a-f]{7,40}\b", ci_yml) is None

    precommit_yml = (REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "id: forbid-patch-and-diff-files" in precommit_yml
    assert "id: forbid-toybox-source-patching" in precommit_yml
    assert "id: build-msdos" in precommit_yml
    assert "id: test-msdos" in precommit_yml
    assert "MSDOS_ARCHS" not in precommit_yml
    assert precommit_yml.count("C_CI_DIR") == 2
    assert precommit_yml.count("~/repos/c-ci/precommit_matrix.py") == 2
    assert precommit_yml.count("os.environ.setdefault('DOS_BUILD_TYPE', 'Release')") == 2
    assert (
        precommit_yml.count(
            "os.environ.setdefault('DOS_WORK_DIR', os.path.abspath('.vagrant/c-ci-dos'))"
        )
        == 2
    )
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


def test_zero_patch_llp64_and_ci_safeguards(tmp_path: Path) -> None:
    """Verify zero-patch codegen, immutability, ``cdd-c-transform`` LLP64 lowering, and CI guards.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    nl = chr(10)
    bs = chr(92)
    tb_dir = _create_mock_toybox_tree(tmp_path)
    pending_dir = tb_dir / "toys" / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)

    orig_toys_h = nl.join(
        [
            '#define TOYBOX_VERSION "0.8.15"',
            "#include <stddef.h>",
            "#define GLOBALS(...)",
            '#include "generated/config.h"',
            '#include "lib/lib.h"',
            '#include "generated/globals.h"',
            "#ifdef FOR_sed",
            "#define TT this.sed",
            "#endif",
            "#ifdef FOR_csplit",
            "#define TT this.csplit",
            "#endif",
            "struct toy_context { char *stacktop; char **argv; void *which; };",
            "extern struct toy_context toys;",
            "",
        ]
    )
    orig_lib_h = nl.join(
        [
            "struct stat { long st_size; };",
            "struct mtab_list { struct stat stat; };",
            "struct dirtree {",
            "  struct dirtree *next;",
            "  long extra; // place for user to store their stuff (can be pointer)",
            "};",
            "void *xmalloc(unsigned long size);",
            "",
        ]
    )
    orig_lib_c = nl.join(
        [
            '#include "toys.h"',
            "static char *tempfile2zap;",
            "int unlink(const char *p);",
            "int sprintf(char *s, const char *fmt, ...);",
            "void lib_demo(char *uuid, char *out) {",
            f'  char *to = "{bs}{bs}{bs}a{bs}b{bs}e{bs}f{bs}n{bs}r{bs}t{bs}v";',
            "  int i = 0;",
            "  (void)to;",
            "  if (1 < (long)tempfile2zap) unlink(tempfile2zap);",
            '  out += sprintf(out, "-%02x"+!(0x550&(1<<i)), uuid[i]);',
            "}",
            "",
        ]
    )
    orig_port_c = nl.join(
        [
            '#include "toys.h"',
            "int xopen(char *path, int flags);",
            "void xreadall(int fd, void *buf, unsigned len);",
            "void xgetrandom(void *buf, unsigned buflen) {",
            "  int fd;",
            '  xreadall(fd = xopen("/dev/urandom", 0), buf, buflen);',
            "}",
            "char *fs_type_demo(long f_type) {",
            "#if defined(__APPLE__)",
            "  (void)f_type;",
            '  return "apfs";',
            "#elif defined(__linux__)",
            "  (void)f_type;",
            '  char *s = "ext4";',
            "  int i = 0;",
            "  return s + i;",
            "#else",
            "#error unknown fs_type_demo platform",
            "#endif",
            "}",
            "",
        ]
    )
    orig_main_c = nl.join(
        [
            '#include "toys.h"',
            "long labs(long x);",
            "void toy_singleinit(void *which, char *argv[], void **slot) {",
            "  size_t pad = sizeof(void *)+1;",
            "  toys.which = which;",
            "  toys.argv = argv;",
            "  if (slot) *slot = slot;",
            "  (void)pad;",
            "  if (labs((long)toys.stacktop-(long)&which)>24000) return;",
            "}",
            "",
        ]
    )
    orig_sed_c = nl.join(
        [
            "/* sed.c",
            'USE_SED(NEWTOY(sed, "e*", TOYFLAG_BIN))',
            "config SED",
            '  bool "sed"',
            "  default y",
            "*/",
            "#define FOR_sed",
            '#include "toys.h"',
            "GLOBALS(",
            "  void *pattern, *restart;",
            "  long count;",
            ")",
            "struct sed_cmd { struct sed_cmd *next; };",
            "int sprintf(char *s, const char *fmt, ...);",
            "void sed_demo(char *toybuf) {",
            ("  struct sed_cmd *command = (void *)(TT.restart ? ((unsigned long)TT.restart)-1"),
            "    : (unsigned long)TT.pattern);",
            "  TT.restart = (void *)(((unsigned long)command->next)+1);",
            '  sprintf(toybuf, "%ld", TT.count);',
            "}",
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
            "#define FOR_bc",
            '#include "toys.h"',
            "char *bc_demo(char *ptr, char *str) {",
            "  char *s;",
            "  s = xmalloc(((unsigned long) ptr) - ((unsigned long) str) + 1);",
            "  return s;",
            "}",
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
            "#define FOR_csplit",
            '#include "toys.h"',
            "GLOBALS(",
            "  size_t btc;",
            ")",
            "int sscanf(const char *s, const char *fmt, ...);",
            "int csplit_demo(const char *rule) {",
            '  return sscanf(rule, "{%lu}", &TT.btc);',
            "}",
            "",
        ]
    )

    (tb_dir / "toys.h").write_text(orig_toys_h, encoding="utf-8")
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

    # Patched staging directory and string-patching helpers must NOT exist
    assert not (out_dir / "patched_toybox").exists()
    forbidden_patch_fn = "_tb_patch_" + "toybox_source_content"
    forbidden_stage_fn = "_tb_stage_" + "patched_sources"
    codegen_cmake = CMAKE_SCRIPT.read_text(encoding="utf-8")
    cmake_lists = (REPO_ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    assert forbidden_patch_fn not in codegen_cmake
    assert forbidden_stage_fn not in codegen_cmake
    assert forbidden_patch_fn not in cmake_lists
    assert "patched_toybox" not in codegen_cmake
    assert "patched_toybox" not in cmake_lists

    # Upstream synthetic source files remain 100% unmodified
    assert (tb_dir / "toys.h").read_text(encoding="utf-8") == orig_toys_h
    assert (tb_dir / "lib" / "lib.h").read_text(encoding="utf-8") == orig_lib_h
    assert (tb_dir / "lib" / "lib.c").read_text(encoding="utf-8") == orig_lib_c
    assert (tb_dir / "lib" / "portability.c").read_text(encoding="utf-8") == orig_port_c
    assert (tb_dir / "main.c").read_text(encoding="utf-8") == orig_main_c
    assert (tb_dir / "toys" / "posix" / "sed.c").read_text(encoding="utf-8") == orig_sed_c
    assert (pending_dir / "bc.c").read_text(encoding="utf-8") == orig_bc_c
    assert (pending_dir / "csplit.c").read_text(encoding="utf-8") == orig_csplit_c

    # Verify cdd-c-transform --with-auto-win-msvc --llp64-safe --transform-local-includes lowering
    xform_dir = tmp_path / "xform_out"
    xform_dos_dir = tmp_path / "xform_dos_out"
    boot_dir = tmp_path / "cdd_boot"
    driver_cmake = tmp_path / "run_cdd_transform.cmake"
    driver_cmake.write_text(
        nl.join(
            [
                f'set(CMAKE_SOURCE_DIR "{REPO_ROOT.as_posix()}")',
                f'set(CMAKE_BINARY_DIR "{boot_dir.as_posix()}")',
                'set(_awm_rel "auto-win-msvc/cmake/AutoWinMsvcTransform.cmake")',
                'if(EXISTS "${CMAKE_SOURCE_DIR}/../${_awm_rel}")',
                '    include("${CMAKE_SOURCE_DIR}/../${_awm_rel}")',
                'elseif(EXISTS "${CMAKE_SOURCE_DIR}/${_awm_rel}")',
                '    include("${CMAKE_SOURCE_DIR}/${_awm_rel}")',
                "else()",
                '    message(FATAL_ERROR "AutoWinMsvcTransform.cmake not found")',
                "endif()",
                "_auto_win_msvc_resolve_cdd_c_transform(_cdd_bin)",
                "execute_process(",
                '    COMMAND "${_cdd_bin}"',
                "        --target-msvc=modern",
                "        --with-auto-win-msvc",
                "        --llp64-safe",
                "        --transform-local-includes",
                f'        -I "{out_dir.as_posix()}"',
                f'        -I "{tb_dir.as_posix()}"',
                f'        -I "{(tb_dir / "lib").as_posix()}"',
                f'        --root-dir "{tb_dir.as_posix()}"',
                f'        --out-dir "{xform_dir.as_posix()}"',
                f'        "{(tb_dir / "lib" / "lib.h").as_posix()}"',
                f'        "{(tb_dir / "lib" / "lib.c").as_posix()}"',
                f'        "{(tb_dir / "lib" / "portability.c").as_posix()}"',
                f'        "{(tb_dir / "main.c").as_posix()}"',
                f'        "{(tb_dir / "toys" / "posix" / "sed.c").as_posix()}"',
                f'        "{(pending_dir / "bc.c").as_posix()}"',
                f'        "{(pending_dir / "csplit.c").as_posix()}"',
                "    RESULT_VARIABLE _xrc",
                ")",
                "if(NOT _xrc EQUAL 0)",
                '    message(FATAL_ERROR "cdd-c-transform modern failed (${_xrc})")',
                "endif()",
                "execute_process(",
                '    COMMAND "${_cdd_bin}"',
                "        --target-msvc=watcom",
                "        --with-auto-win-msvc",
                "        --llp64-safe",
                "        --transform-local-includes",
                f'        -I "{out_dir.as_posix()}"',
                f'        -I "{tb_dir.as_posix()}"',
                f'        -I "{(tb_dir / "lib").as_posix()}"',
                f'        --root-dir "{tb_dir.as_posix()}"',
                f'        --out-dir "{xform_dos_dir.as_posix()}"',
                f'        "{(tb_dir / "lib" / "lib.h").as_posix()}"',
                f'        "{(tb_dir / "lib" / "portability.c").as_posix()}"',
                f'        "{(tb_dir / "main.c").as_posix()}"',
                "    RESULT_VARIABLE _xrc_dos",
                ")",
                "if(NOT _xrc_dos EQUAL 0)",
                '    message(FATAL_ERROR "cdd-c-transform watcom failed (${_xrc_dos})")',
                "endif()",
                "",
            ]
        ),
        encoding="utf-8",
    )
    xres = subprocess.run(
        ["cmake", "-P", str(driver_cmake)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert xres.returncode == 0, xres.stderr

    # Upstream remains untouched after cdd-c-transform
    assert (tb_dir / "lib" / "lib.h").read_text(encoding="utf-8") == orig_lib_h
    assert (tb_dir / "lib" / "lib.c").read_text(encoding="utf-8") == orig_lib_c
    assert (tb_dir / "lib" / "portability.c").read_text(encoding="utf-8") == orig_port_c
    assert (tb_dir / "main.c").read_text(encoding="utf-8") == orig_main_c

    xform_lib_h = (xform_dir / "lib" / "lib.h").read_text(encoding="utf-8")
    assert "intptr_t extra;" in xform_lib_h
    assert "struct stat stat;" in xform_lib_h
    assert "posix_stat_func" not in xform_lib_h
    xform_lib_c = (xform_dir / "lib" / "lib.c").read_text(encoding="utf-8")
    assert "(intptr_t)tempfile2zap" in xform_lib_c
    assert f"{bs}033" in xform_lib_c
    assert f"{bs}e" not in xform_lib_c
    assert "(unsigned char)" in xform_lib_c
    xform_main_c = (xform_dir / "main.c").read_text(encoding="utf-8")
    assert "(intptr_t)toys.stacktop" in xform_main_c
    assert "(intptr_t)&which" in xform_main_c
    assert "toys.which = which;" in xform_main_c
    assert "toys.argv = argv;" in xform_main_c
    assert "*slot = slot;" in xform_main_c
    assert "toys.which = {" not in xform_main_c
    assert "sizeof(void *)(uintptr_t)" not in xform_main_c
    assert "sizeof(void*)+1" in xform_main_c.replace(" ", "")
    xform_dos_port_c = (xform_dos_dir / "lib" / "portability.c").read_text(encoding="utf-8")
    assert "#elif defined(__linux__)\n" not in xform_dos_port_c
    assert xform_dos_port_c.count("defined(__WATCOMC__)") >= 2
    xform_sed = (xform_dir / "toys" / "posix" / "sed.c").read_text(encoding="utf-8")
    assert "(uintptr_t)TT.restart" in xform_sed
    assert "(uintptr_t)TT.pattern" in xform_sed
    assert "(uintptr_t)command->next" in xform_sed
    assert "(long)(TT.count)" in xform_sed
    assert "(uintptr_t) ptr" in (xform_dir / "toys" / "pending" / "bc.c").read_text(
        encoding="utf-8"
    )
    assert "{%zu}" in (xform_dir / "toys" / "pending" / "csplit.c").read_text(encoding="utf-8")

    assert 'SOURCE_ROOT "${TOYBOX_SOURCE_DIR}"' in cmake_lists
    assert "TRANSFORM_HEADERS" in cmake_lists
    assert '"--with-auto-win-msvc"' in cmake_lists
    assert '"--llp64-safe"' in cmake_lists
    assert "NAME test_upstream_immutability" in cmake_lists
    assert "/W4 /WX" in cmake_lists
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


def test_dos_ctest_emulator_unix_socket_and_retry_codegen(tmp_path: Path) -> None:
    """Verify DOS ``CROSSCOMPILING_EMULATOR`` generates Unix-socket, cache, and retry support.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    nl = chr(10)
    tb_dir = _create_mock_toybox_tree(tmp_path)
    awm_stub = tmp_path / "awm_stub"
    awm_stub.mkdir()
    (awm_stub / "CMakeLists.txt").write_text(
        nl.join(
            [
                "cmake_minimum_required(VERSION 3.15)",
                "project(auto-win-msvc LANGUAGES NONE)",
                "add_library(auto-win-msvc INTERFACE)",
                "",
            ]
        ),
        encoding="utf-8",
    )

    dos_build_dir = tmp_path / "build_dos_emu"
    cfg_res = subprocess.run(
        [
            "cmake",
            "-B",
            str(dos_build_dir),
            "-S",
            str(REPO_ROOT),
            "-DWATCOM=TRUE",
            "-DCMAKE_C_COMPILER_WORKS=TRUE",
            "-DCMAKE_CROSSCOMPILING_EMULATOR=ruby;dos_ctest_emulator.rb",
            f"-DTOYBOX_SOURCE_DIR={tb_dir.as_posix()}",
            f"-DFETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC={awm_stub.as_posix()}",
            "-DBUILD_TESTING=ON",
        ],
        env=build_clean_git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert cfg_res.returncode == 0, cfg_res.stderr

    emulator_rb_path = dos_build_dir / "toybox_dos_ctest_emulator.rb"
    assert emulator_rb_path.is_file()
    emulator_rb = emulator_rb_path.read_text(encoding="utf-8")

    assert 'ENV["DOS_SERIAL_SOCKET"]' in emulator_rb
    assert 'ENV["MSDOS_SERIAL_SOCKET"]' in emulator_rb
    assert 'ENV["FREEDOS_SERIAL_SOCKET"]' in emulator_rb
    assert "cfg.transport = :unix_socket" in emulator_rb
    assert "cfg.serial_socket = serial_socket" in emulator_rb
    assert "!v.empty? && v.to_i.positive?" in emulator_rb
    assert "UNIXSocket.new(serial_socket)" in emulator_rb
    assert 'ENV["DOS_UPLOAD_CACHE_FILE"]' in emulator_rb
    assert "endpoint_key" in emulator_rb
    assert "with_comm_retries" in emulator_rb
    assert "Errno::ECONNREFUSED" in emulator_rb
    assert "TBPRG.AWK" in emulator_rb

    ctest_file = (dos_build_dir / "CTestTestfile.cmake").read_text(encoding="utf-8")
    assert "toybox_dos_ctest_emulator.rb" in ctest_file
    assert "/usr/bin/env" in ctest_file

    # Verify explicit host Ruby binary path in CMAKE_CROSSCOMPILING_EMULATOR is preserved
    fake_ruby = tmp_path / "ruby32.exe"
    fake_ruby.write_bytes(b"")
    dos_build_explicit = tmp_path / "build_dos_emu_explicit"
    cfg_explicit = subprocess.run(
        [
            "cmake",
            "-B",
            str(dos_build_explicit),
            "-S",
            str(REPO_ROOT),
            "-DWATCOM=TRUE",
            "-DCMAKE_C_COMPILER_WORKS=TRUE",
            f"-DCMAKE_CROSSCOMPILING_EMULATOR={fake_ruby.as_posix()};dos_ctest_emulator.rb",
            f"-DTOYBOX_SOURCE_DIR={tb_dir.as_posix()}",
            f"-DFETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC={awm_stub.as_posix()}",
            "-DBUILD_TESTING=ON",
        ],
        env=build_clean_git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert cfg_explicit.returncode == 0, cfg_explicit.stderr
    explicit_ctest = (dos_build_explicit / "CTestTestfile.cmake").read_text(encoding="utf-8")
    assert fake_ruby.as_posix() in explicit_ctest
    assert "toybox_dos_ctest_emulator.rb" in explicit_ctest

    vagrantfile = (REPO_ROOT / "vagrant" / "dos" / "Vagrantfile").read_text(encoding="utf-8")
    assert 'ENV["DOS_SERIAL_SOCKET"]' in vagrantfile
    assert 'ENV["MSDOS_SERIAL_SOCKET"]' in vagrantfile
    assert 'ENV["FREEDOS_SERIAL_SOCKET"]' in vagrantfile
    assert "cfg.transport = :unix_socket" in vagrantfile
    assert "cfg.serial_socket = serial_sock" in vagrantfile
    assert "!v.empty? && v.to_i.positive?" in vagrantfile
    assert "with_comm_retries" in vagrantfile
    assert "TBPRG.AWK" in vagrantfile
    assert "TOYBOXPRG.AWK" not in vagrantfile
