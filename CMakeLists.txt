# =============================================================================
# CMakeLists.txt - Toybox Native Windows (MSVC) & OpenWatcom 32-bit DOS Build
#
# Orchestrates locating or fetching upstream Toybox (0.8.15), deterministic
# build-time header and configuration generation (generated/config.h,
# generated/newtoys.h, generated/flags.h, generated/globals.h,
# generated/tags.h, generated/help.h), C99/GNU-to-C89/MSVC/Watcom AST source
# transformation via auto-win-msvc, POSIX/BSD/Linux polyfill linking, CPack
# installer packaging (ZIP, NSIS, WiX), and CTest functional verification.
#
# Parameters / Cache Variables:
#   TOYBOX_SOURCE_DIR            - Path to upstream Toybox source tree (auto-detected
#                                  at ../toybox or ./toybox, or shallow-fetched via Git).
#   TOYBOX_GIT_TAG               - Git revision/tag to fetch if TOYBOX_SOURCE_DIR is not
#                                  present locally (default: 0.8.15).
#   AUTO_WIN_MSVC_GIT_REPOSITORY - Git repository URL for auto-win-msvc.
#   AUTO_WIN_MSVC_GIT_TAG        - Git ref for auto-win-msvc (default: master).
#   AUTO_WIN_MSVC_FORCE_FETCH    - Ignore local ../auto-win-msvc or ./auto-win-msvc
#                                  checkouts and fetch latest remote ref (default: OFF).
#   BUILD_TESTING                - Enable CTest functional verification suite (default: ON).
# =============================================================================

cmake_minimum_required(VERSION 3.15)

if(CMAKE_SYSTEM_NAME STREQUAL "DOS")
    set(CMAKE_SYSTEM_PROCESSOR "I386" CACHE STRING "32-bit Protected-Mode DOS" FORCE)
    set(CMAKE_SYSTEM_PROCESSOR "I386")
    set(_tb_watcom_bin_hints)
    if(DEFINED ENV{WATCOM} AND NOT "$ENV{WATCOM}" STREQUAL "")
        foreach(_sub armo64 bino64 arml64 binl64 binl binnt64 binnt)
            if(IS_DIRECTORY "$ENV{WATCOM}/${_sub}")
                list(APPEND _tb_watcom_bin_hints "$ENV{WATCOM}/${_sub}")
            endif()
        endforeach()
    endif()
    if(NOT CMAKE_C_COMPILER OR CMAKE_C_COMPILER MATCHES "(^|[/\\\\])wcl(\\.exe)?$")
        find_program(_tb_wcl386 NAMES wcl386 wcl386.exe NO_DEFAULT_PATH HINTS ${_tb_watcom_bin_hints})
        if(NOT _tb_wcl386)
            find_program(_tb_wcl386 NAMES wcl386 wcl386.exe)
        endif()
        if(_tb_wcl386)
            set(CMAKE_C_COMPILER "${_tb_wcl386}" CACHE FILEPATH "OpenWatcom 32-bit C compiler" FORCE)
            set(CMAKE_C_COMPILER "${_tb_wcl386}")
        endif()
    endif()
endif()

project(toybox-windows VERSION 0.8.15 LANGUAGES C)

include(CTest)
include(FetchContent)
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/GenerateToyboxHeaders.cmake")

# -----------------------------------------------------------------------------
# 1. Locate or Fetch auto-win-msvc Compatibility Layer
# -----------------------------------------------------------------------------
set(AUTO_WIN_MSVC_GIT_REPOSITORY "https://github.com/SamuelMarks/auto-win-msvc.git"
    CACHE STRING "Git repository URL for auto-win-msvc")
set(AUTO_WIN_MSVC_GIT_TAG "master"
    CACHE STRING "Git ref for auto-win-msvc")
option(AUTO_WIN_MSVC_FORCE_FETCH
    "Ignore local ../auto-win-msvc or ./auto-win-msvc checkouts and fetch from AUTO_WIN_MSVC_GIT_REPOSITORY"
    OFF)

set(_awm_effective_git_tag "${AUTO_WIN_MSVC_GIT_TAG}")
if("${_awm_effective_git_tag}" STREQUAL "master")
    set(_awm_effective_git_tag "origin/master")
endif()

if(CMAKE_SYSTEM_NAME STREQUAL "DOS" OR WATCOM OR CMAKE_C_COMPILER_ID MATCHES "Watcom")
    set(TOYBOX_TARGET_DOS TRUE)
else()
    set(TOYBOX_TARGET_DOS FALSE)
endif()

unset(AUTO_WIN_MSVC_DIR)
if(NOT AUTO_WIN_MSVC_FORCE_FETCH)
    if(DEFINED FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC
       AND NOT "${FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC}" STREQUAL ""
       AND EXISTS "${FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC}/CMakeLists.txt")
        get_filename_component(AUTO_WIN_MSVC_DIR "${FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC}" ABSOLUTE)
    elseif(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/../auto-win-msvc/CMakeLists.txt")
        get_filename_component(AUTO_WIN_MSVC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../auto-win-msvc" ABSOLUTE)
    elseif(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/auto-win-msvc/CMakeLists.txt")
        get_filename_component(AUTO_WIN_MSVC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/auto-win-msvc" ABSOLUTE)
    endif()
endif()

if(DEFINED AUTO_WIN_MSVC_DIR)
    message(STATUS "Using local auto-win-msvc at ${AUTO_WIN_MSVC_DIR}")
    set(FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC "${AUTO_WIN_MSVC_DIR}" CACHE PATH "" FORCE)
else()
    unset(FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC CACHE)
    set(FETCHCONTENT_UPDATES_DISCONNECTED_AUTO_WIN_MSVC OFF CACHE BOOL
        "Always check remote for latest auto-win-msvc master" FORCE)
endif()

if(WIN32 OR MSVC OR MINGW OR TOYBOX_TARGET_DOS OR NOT DEFINED AUTO_WIN_MSVC_DIR)
    foreach(_tb_git_env_var
        GIT_ALTERNATE_OBJECT_DIRECTORIES
        GIT_CONFIG
        GIT_CONFIG_PARAMETERS
        GIT_CONFIG_COUNT
        GIT_OBJECT_DIRECTORY
        GIT_DIR
        GIT_WORK_TREE
        GIT_IMPLICIT_WORK_TREE
        GIT_GRAFT_FILE
        GIT_INDEX_FILE
        GIT_NO_REPLACE_OBJECTS
        GIT_REPLACE_REF_BASE
        GIT_PREFIX
        GIT_SHALLOW_FILE
        GIT_COMMON_DIR
    )
        unset(ENV{${_tb_git_env_var}})
    endforeach()

    set(_saved_build_testing "${BUILD_TESTING}")
    set(_saved_updates_disconnected "${FETCHCONTENT_UPDATES_DISCONNECTED}")
    if(DEFINED BUILD_SHARED_LIBS)
        set(_had_build_shared_libs TRUE)
        set(_saved_build_shared_libs "${BUILD_SHARED_LIBS}")
    else()
        set(_had_build_shared_libs FALSE)
    endif()

    set(BUILD_TESTING OFF)
    set(BUILD_SHARED_LIBS OFF)
    set(AUTO_WIN_MSVC_BUILD_TESTING OFF)
    if(TOYBOX_TARGET_DOS)
        set(AUTO_WIN_MSVC_SINGLE_THREADED ON)
    endif()
    set(FETCHCONTENT_UPDATES_DISCONNECTED OFF)

    set(_awm_fetch_args
        GIT_REPOSITORY "${AUTO_WIN_MSVC_GIT_REPOSITORY}"
        GIT_TAG        "${_awm_effective_git_tag}"
    )
    if(CMAKE_VERSION VERSION_GREATER_EQUAL "3.18")
        list(APPEND _awm_fetch_args GIT_REMOTE_UPDATE_STRATEGY CHECKOUT)
    endif()
    FetchContent_Declare(auto_win_msvc ${_awm_fetch_args})
    FetchContent_MakeAvailable(auto_win_msvc)

    unset(AUTO_WIN_MSVC_BUILD_TESTING)
    unset(AUTO_WIN_MSVC_SINGLE_THREADED)
    if(_had_build_shared_libs)
        set(BUILD_SHARED_LIBS "${_saved_build_shared_libs}")
    else()
        unset(BUILD_SHARED_LIBS)
    endif()
    set(FETCHCONTENT_UPDATES_DISCONNECTED "${_saved_updates_disconnected}")
    set(BUILD_TESTING "${_saved_build_testing}")

    if(TOYBOX_TARGET_DOS AND TARGET auto-win-msvc)
        get_target_property(_awm_target_type auto-win-msvc TYPE)
        if(NOT "${_awm_target_type}" STREQUAL "INTERFACE_LIBRARY")
            target_compile_options(auto-win-msvc PRIVATE
                -bt=dos
                -mf
                -3r
                -zq
                $<$<CONFIG:Debug>:-d0>
            )
        endif()
    endif()
endif()

# -----------------------------------------------------------------------------
# 2. Locate or Fetch Upstream Toybox Source Tree (Zero Direct Source Edits)
# -----------------------------------------------------------------------------
set(TOYBOX_GIT_TAG "${TOYBOX_DEFAULT_REV}" CACHE STRING "Upstream toybox commit or tag")

if(DEFINED TOYBOX_SOURCE_DIR AND EXISTS "${TOYBOX_SOURCE_DIR}/toys.h")
    get_filename_component(TOYBOX_SOURCE_DIR "${TOYBOX_SOURCE_DIR}" ABSOLUTE)
elseif(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/../toybox/toys.h")
    get_filename_component(TOYBOX_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../toybox" ABSOLUTE)
elseif(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/toybox/toys.h")
    get_filename_component(TOYBOX_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/toybox" ABSOLUTE)
else()
    set(_toybox_fetch_dir "${CMAKE_CURRENT_BINARY_DIR}/toybox_upstream")
    message(STATUS "Fetching upstream toybox (${TOYBOX_GIT_TAG}) into ${_toybox_fetch_dir}...")
    toybox_ensure_source(
        DEST_DIR "${_toybox_fetch_dir}"
        COMMIT "${TOYBOX_GIT_TAG}"
    )
    get_filename_component(TOYBOX_SOURCE_DIR "${_toybox_fetch_dir}" ABSOLUTE)
endif()

message(STATUS "Using Toybox source directory: ${TOYBOX_SOURCE_DIR}")

# -----------------------------------------------------------------------------
# 3. Deterministic Build-Time Header & Source List Generation
# -----------------------------------------------------------------------------
set(TOYBOX_GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/toybox_generated")

set(_gen_args
    TOYBOX_DIR "${TOYBOX_SOURCE_DIR}"
    OUT_DIR "${TOYBOX_GENERATED_DIR}"
    OUT_SOURCES_VAR TOYBOX_RAW_SOURCES
)
if(TOYBOX_TARGET_DOS)
    list(APPEND _gen_args TARGET_DOS)
endif()

toybox_generate_build_files(${_gen_args})

# -----------------------------------------------------------------------------
# 4. Source Transformation (C99/GNU -> C89/MSVC/OpenWatcom via auto-win-msvc)
# -----------------------------------------------------------------------------
if(EXISTS "${auto_win_msvc_SOURCE_DIR}/cmake/AutoWinMsvcTransform.cmake")
    include("${auto_win_msvc_SOURCE_DIR}/cmake/AutoWinMsvcTransform.cmake")
elseif(DEFINED AUTO_WIN_MSVC_DIR AND EXISTS "${AUTO_WIN_MSVC_DIR}/cmake/AutoWinMsvcTransform.cmake")
    include("${AUTO_WIN_MSVC_DIR}/cmake/AutoWinMsvcTransform.cmake")
endif()

set(TOYBOX_INCLUDE_DIRS "${TOYBOX_GENERATED_DIR}")

if(COMMAND auto_win_msvc_transform_sources)
    set(_tb_src_gen_dir "${CMAKE_CURRENT_BINARY_DIR}/src_gen")
    set(_tb_transform_args
        OUTPUT_DIR "${_tb_src_gen_dir}"
        SOURCE_ROOT "${TOYBOX_SOURCE_DIR}"
        TRANSFORM_HEADERS
        INCLUDE_DIRS
            "${TOYBOX_GENERATED_DIR}"
            "${TOYBOX_SOURCE_DIR}"
            "${TOYBOX_SOURCE_DIR}/lib"
        EXTRA_ARGS
            "--with-auto-win-msvc"
            "--llp64-safe"
        SOURCES ${TOYBOX_RAW_SOURCES}
        OUTPUT_VAR TOYBOX_SOURCES
    )
    if(TOYBOX_TARGET_DOS)
        list(APPEND _tb_transform_args RENAME_MAIN toybox_real_main)
    endif()
    auto_win_msvc_transform_sources(${_tb_transform_args})
    list(APPEND TOYBOX_INCLUDE_DIRS "${_tb_src_gen_dir}")
    if(TOYBOX_TARGET_DOS)
        set(_tb_dos_entry "${_tb_src_gen_dir}/dos_entry.c")
        string(CONCAT _tb_dos_entry_text
"#include <stdlib.h>
#include <string.h>

int toybox_real_main(int argc, char *argv[]);

int main(int argc, char *argv[])
{
    static char dos_argv0[] = ${_TB_DQ}toybox${_TB_DQ};
    static char dos_norm0[260];
    char *fallback_argv[2];
    if (!argv) {
        fallback_argv[0] = dos_argv0;
        fallback_argv[1] = 0;
        return toybox_real_main(1, fallback_argv);
    }
#ifdef __WATCOMC__
    if (_osmajor < 3 || !argv[0] || !argv[0][0]) {
        argv[0] = dos_argv0;
    }
#else
    if (!argv[0] || !argv[0][0]) {
        argv[0] = dos_argv0;
    }
#endif
    if (argv[0] && argv[0] != dos_argv0) {
        const char *base = argv[0];
        const char *p = argv[0];
        size_t n = 0;
        while (*p) {
            if (*p == '/' || *p == '\\\\' || *p == ':') {
                base = p + 1;
            }
            ++p;
        }
        while (base[n] && n + 1 < sizeof(dos_norm0)) {
            char c = base[n];
            if (c >= 'A' && c <= 'Z') {
                c = (char)(c - 'A' + 'a');
            }
            dos_norm0[n++] = c;
        }
        dos_norm0[n] = '\\0';
        if (n > 4 && strcmp(dos_norm0 + n - 4, ${_TB_DQ}.exe${_TB_DQ}) == 0) {
            dos_norm0[n - 4] = '\\0';
        }
        if (dos_norm0[0]) {
            argv[0] = dos_norm0;
        } else {
            argv[0] = dos_argv0;
        }
    }
    return toybox_real_main(argc, argv);
}
")
        toybox_write_var_if_different("${_tb_dos_entry}" _tb_dos_entry_text)
        list(APPEND TOYBOX_SOURCES "${_tb_dos_entry}")
    endif()
else()
    set(TOYBOX_SOURCES ${TOYBOX_RAW_SOURCES})
endif()

list(APPEND TOYBOX_INCLUDE_DIRS
    "${TOYBOX_SOURCE_DIR}"
)

# -----------------------------------------------------------------------------
# 5. Executable Target, Include Directories, and Platform Target Options
# -----------------------------------------------------------------------------
add_executable(toybox ${TOYBOX_SOURCES})

target_include_directories(toybox PRIVATE ${TOYBOX_INCLUDE_DIRS})

if(TARGET auto-win-msvc AND (WIN32 OR MSVC OR MINGW OR TOYBOX_TARGET_DOS))
    target_link_libraries(toybox PRIVATE auto-win-msvc)
endif()

if("c_std_11" IN_LIST CMAKE_C_COMPILE_FEATURES)
    target_compile_features(toybox PRIVATE c_std_11)
    set_target_properties(toybox PROPERTIES
        C_STANDARD 11
        C_STANDARD_REQUIRED ON
        C_EXTENSIONS ON
    )
endif()

set(_awm_configure_h "${auto_win_msvc_SOURCE_DIR}/include/auto-win-msvc-configure.h")
if(NOT EXISTS "${_awm_configure_h}" AND DEFINED AUTO_WIN_MSVC_DIR)
    set(_awm_configure_h "${AUTO_WIN_MSVC_DIR}/include/auto-win-msvc-configure.h")
endif()

if(MSVC)
    set_target_properties(toybox PROPERTIES
        MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>"
    )
    target_compile_definitions(toybox PRIVATE
        _CRT_SECURE_NO_WARNINGS
        WIN32_LEAN_AND_MEAN
    )
    target_compile_options(toybox PRIVATE
        /utf-8
        /W4 /WX
        /we4311 /we4312
        /wd4013 /wd4018 /wd4022 /wd4024 /wd4047 /wd4057 /wd4090 /wd4098 /wd4100
        /wd4101 /wd4113 /wd4125 /wd4127 /wd4131 /wd4133 /wd4146 /wd4152 /wd4189
        /wd4200 /wd4201 /wd4204 /wd4214 /wd4218 /wd4244 /wd4245 /wd4267 /wd4273
        /wd4310 /wd4324 /wd4334 /wd4389 /wd4431 /wd4456 /wd4457 /wd4459 /wd4701
        /wd4702 /wd4703 /wd4706 /wd4996 /wd5101 /wd5105
    )
    if(EXISTS "${_awm_configure_h}")
        target_compile_options(toybox PRIVATE "/FI${_awm_configure_h}")
    endif()
elseif(WATCOM OR CMAKE_C_COMPILER_ID MATCHES "Watcom")
    set(_tb_watcom_preinc "${CMAKE_CURRENT_BINARY_DIR}/toybox_watcom_preinclude.h")
    set(_tb_preinc_lines "/* Generated OpenWatcom pre-include wrapper */${_TB_NL}")
    set(_tb_orig_fi "")
    if(CMAKE_C_FLAGS MATCHES "-fi=${_TB_DQ}([^${_TB_DQ}]+)${_TB_DQ}")
        set(_tb_orig_fi "${CMAKE_MATCH_1}")
    elseif(CMAKE_C_FLAGS MATCHES "-fi=([^ ]+)")
        set(_tb_orig_fi "${CMAKE_MATCH_1}")
    endif()
    if(NOT "${_tb_orig_fi}" STREQUAL "" AND EXISTS "${_tb_orig_fi}")
        set(_tb_cached_fi "${CMAKE_CURRENT_BINARY_DIR}/openwatcom_compat_cached.h")
        if(EXISTS "${_tb_cached_fi}")
            file(SHA256 "${_tb_orig_fi}" _orig_fi_sha)
            file(SHA256 "${_tb_cached_fi}" _cached_fi_sha)
            if(NOT "${_orig_fi_sha}" STREQUAL "${_cached_fi_sha}")
                configure_file("${_tb_orig_fi}" "${_tb_cached_fi}" COPYONLY)
            endif()
        else()
            configure_file("${_tb_orig_fi}" "${_tb_cached_fi}" COPYONLY)
        endif()
        string(APPEND _tb_preinc_lines "#include ${_TB_DQ}${_tb_cached_fi}${_TB_DQ}${_TB_NL}")
    endif()
    if(EXISTS "${_awm_configure_h}")
        string(APPEND _tb_preinc_lines "#include ${_TB_DQ}${_awm_configure_h}${_TB_DQ}${_TB_NL}")
    endif()
    string(APPEND _tb_preinc_lines
"#include <stddef.h>
#ifndef strnlen
static __inline size_t _tb_strnlen(const char *s, size_t maxlen) {
    size_t i = 0;
    if (!s) return 0;
    while (i < maxlen && s[i] != 0) { ++i; }
    return i;
}
#define strnlen _tb_strnlen
#endif
")
    toybox_write_var_if_different("${_tb_watcom_preinc}" _tb_preinc_lines)
    target_compile_options(toybox PRIVATE
        -bt=dos
        -mf
        -3r
        -zq
        -za99
        -ze
        $<$<CONFIG:Debug>:-d0>
        "-fi=${_tb_watcom_preinc}"
        -wcd=107 -wcd=1178 -wcd=1179 -wcd=124 -wcd=136 -wcd=201 -wcd=202 -wcd=303
    )
    target_link_options(toybox PRIVATE
        "SHELL:option stack=65536"
        "SHELL:option eliminate"
    )
elseif(MINGW)
    if(EXISTS "${_awm_configure_h}")
        target_compile_options(toybox PRIVATE "-include" "${_awm_configure_h}")
    endif()
    target_compile_options(toybox PRIVATE -w -funsigned-char)
else()
    target_compile_options(toybox PRIVATE
        -funsigned-char
        -Wno-deprecated-declarations
        -Wno-char-subscripts
        -Wno-unused-result
        $<$<C_COMPILER_ID:Clang,AppleClang>:-Wno-string-plus-int>
    )
    find_library(MATH_LIBRARY m)
    if(MATH_LIBRARY)
        target_link_libraries(toybox PRIVATE "${MATH_LIBRARY}")
    endif()
    find_library(CRYPT_LIBRARY crypt)
    if(CRYPT_LIBRARY)
        target_link_libraries(toybox PRIVATE "${CRYPT_LIBRARY}")
    endif()
endif()

# -----------------------------------------------------------------------------
# 6. Installation & CPack Configuration
# -----------------------------------------------------------------------------
install(TARGETS toybox RUNTIME DESTINATION bin)
include("${CMAKE_CURRENT_SOURCE_DIR}/CPackConfig.cmake")
include("${CMAKE_CURRENT_SOURCE_DIR}/CPackSourceConfig.cmake")
include(CPack)

# -----------------------------------------------------------------------------
# 7. CTest Functional Verification Suite
# -----------------------------------------------------------------------------
if(TOYBOX_TARGET_DOS AND CMAKE_CROSSCOMPILING_EMULATOR AND NOT "${CMAKE_CROSSCOMPILING_EMULATOR}" MATCHES "msdos_ctest_emulator\\.rb")
    set(TOYBOX_DOS_EMULATOR_RB "${CMAKE_CURRENT_BINARY_DIR}/toybox_dos_ctest_emulator.rb")
    string(CONCAT _tb_dos_emulator_rb_text
"#!/usr/bin/env ruby
# frozen_string_literal: true

require \"digest\"
require \"fileutils\"
require \"socket\"
require \"tempfile\"

bento_candidates = [
  ENV[\"BENTO_LIB_DIR\"],
  ENV[\"BENTO_DIR\"] ? File.join(ENV[\"BENTO_DIR\"], \"lib\") : nil,
  ENV[\"RUNNER_TEMP\"] ? File.join(ENV[\"RUNNER_TEMP\"], \"bento\", \"lib\") : nil,
  File.expand_path(\"../bento/lib\", \"${CMAKE_CURRENT_SOURCE_DIR}\"),
  File.expand_path(\"../../bento/lib\", \"${CMAKE_CURRENT_SOURCE_DIR}\")
].compact
bento_candidates.each do |dir|
  \$LOAD_PATH.unshift(dir) if File.directory?(dir) && !\$LOAD_PATH.include?(dir)
end

vagrantfile_p = \"${CMAKE_CURRENT_SOURCE_DIR}/vagrant/dos/Vagrantfile\"
load vagrantfile_p if !defined?(MSDOSOpenWatcomCI) && File.exist?(vagrantfile_p)

exe_path = ARGV.shift
abort(\"Usage: toybox_dos_ctest_emulator.rb <dos-exe> [args...]\") unless exe_path && File.exist?(exe_path)

bs            = [92].pack(\"C\")
dos_flavor    = (ENV[\"DOS_FLAVOR\"] || \"msdos\").downcase
dos_ver       = ENV[\"DOS_VERSION\"] || (dos_flavor == \"msdos\" ? \"4.0\" : \"1.3\")
serial_socket = [ENV[\"DOS_SERIAL_SOCKET\"], ENV[\"MSDOS_SERIAL_SOCKET\"], ENV[\"FREEDOS_SERIAL_SOCKET\"]]
                  .map { |v| v.to_s.strip }
                  .find { |v| !v.empty? }
use_unix      = !serial_socket.nil?
serial_host   = [ENV[\"DOS_SERIAL_HOST\"], ENV[\"MSDOS_SERIAL_HOST\"], ENV[\"FREEDOS_SERIAL_HOST\"]]
                  .map { |v| v.to_s.strip }
                  .find { |v| !v.empty? } || \"127.0.0.1\"
raw_port      = [ENV[\"DOS_SERIAL_PORT\"], ENV[\"MSDOS_SERIAL_PORT\"], ENV[\"FREEDOS_SERIAL_PORT\"]]
                  .map { |v| v.to_s.strip }
                  .find { |v| !v.empty? && v.to_i.positive? }
serial_port   = (raw_port || (dos_flavor == \"msdos\" ? \"2324\" : \"2323\")).to_i
is_v4         = (dos_flavor != \"msdos\") || dos_ver.to_s.start_with?(\"4\")
endpoint_key  = Digest::SHA256.hexdigest(use_unix ? \"unix:\#{serial_socket}\" : \"tcp:\#{serial_host}:\#{serial_port}\")[0, 12]
upload_cache  = ENV[\"DOS_UPLOAD_CACHE_FILE\"].to_s.strip
has_vm_cache  = !upload_cache.empty?
cache_dir     = has_vm_cache ? File.join(File.dirname(upload_cache), \"toybox_stage_cache\") : \"${CMAKE_CURRENT_BINARY_DIR}/.dos_guest_cache\"
FileUtils.mkdir_p(cache_dir)

build_comm = lambda do
  if dos_flavor == \"msdos\"
    require \"bento/vagrant_msdos\"
    cfg = Bento::VagrantMsdos::Config.new
    if use_unix && cfg.respond_to?(:transport=) && cfg.respond_to?(:serial_socket=)
      cfg.transport = :unix_socket
      cfg.serial_socket = serial_socket
    else
      cfg.transport = :telnet if cfg.respond_to?(:transport=)
      cfg.host = serial_host
      cfg.port = serial_port
    end
    cfg.dos_version = dos_ver
    cfg.finalize!
    vm_s   = Struct.new(:communicator, :guest).new(:msdos, :msdos)
    conf_s = Struct.new(:vm, :msdos).new(vm_s, cfg)
    mach_s = Struct.new(:config, :data_dir).new(conf_s, nil)
    comm_i = Bento::VagrantMsdos::Communicator.new(mach_s)
  else
    require \"bento/vagrant_freedos\"
    cfg = Bento::VagrantFreedos::Config.new
    if use_unix && cfg.respond_to?(:transport=) && cfg.respond_to?(:serial_socket=)
      cfg.transport = :unix_socket
      cfg.serial_socket = serial_socket
    else
      cfg.transport = :telnet if cfg.respond_to?(:transport=)
      cfg.host = serial_host
      cfg.port = serial_port
    end
    cfg.finalize!
    vm_s   = Struct.new(:communicator, :guest).new(:freedos, :freedos)
    conf_s = Struct.new(:vm, :freedos).new(vm_s, cfg)
    mach_s = Struct.new(:config, :data_dir).new(conf_s, nil)
    comm_i = Bento::VagrantFreedos::Communicator.new(mach_s)
  end
  if use_unix && !cfg.respond_to?(:serial_socket=)
    comm_i.define_singleton_method(:open_socket) do
      @socket = UNIXSocket.new(serial_socket) if @socket.nil? || @socket.closed?
      @socket
    end
  end
  comm_i
end

transient_errors = [
  EOFError,
  Errno::EAGAIN,
  Errno::ECONNREFUSED,
  Errno::ECONNRESET,
  Errno::ENOTCONN,
  Errno::EPIPE
]

with_comm_retries = lambda do |&blk|
  attempts = 0
  begin
    attempts += 1
    blk.call
  rescue StandardError => e
    is_transient = transient_errors.any? { |cls| e.is_a?(cls) } ||
                   e.message.to_s.match?(/Connection closed by .* serial\\/telnet bridge|Connection reset|Broken pipe/i)
    raise e unless is_transient && attempts < 6

    sleep(0.05 * (2**(attempts - 1)))
    retry
  end
end

raw_args = ARGV.dup
captured, exit_code, run_line = with_comm_retries.call do
  comm = build_comm.call
  upload_fn = lambda do |src, dst|
    if comm.respond_to?(:fast_upload_file!)
      comm.fast_upload_file!(src, dst)
    else
      MSDOSOpenWatcomCI.fast_upload_file!(comm, src, dst)
    end
  end

  begin
    raw_stem = File.basename(exe_path, \".*\").upcase.gsub(/[^A-Z0-9_]/, \"\")[0, 8]
    raw_stem = \"DOSTEST\" if raw_stem.empty?
    dos_name = \"\#{raw_stem}.EXE\"
    dos_dir  = is_v4 ? \"C:\#{bs}TEMP\" : \"C:\"
    dos_path = \"\#{dos_dir}\#{bs}\#{dos_name}\"
    cmd_exe  = is_v4 ? dos_path : dos_name

    dos32a_stamp = File.join(cache_dir, \"DOS32A_\#{dos_flavor}_\#{dos_ver}_\#{endpoint_key}.stamped\")
    unless File.exist?(dos32a_stamp)
      if ENV[\"DOS_TARGET_ARCH\"].to_s.upcase != \"I386\" && ENV[\"WATCOM\"]
        d32_src = [
          File.join(ENV[\"WATCOM\"], \"binw\", \"dos32a.exe\"),
          File.join(ENV[\"WATCOM\"], \"binw\", \"DOS32A.EXE\")
        ].find { |p| File.file?(p) }
        if d32_src
          raw_d32 = File.binread(d32_src)
          d32_bytes = is_v4 ? raw_d32 : MSDOSOpenWatcomCI.patch_dos32a_for_legacy_dos(raw_d32)
          dest_d32 = is_v4 ? \"C:\#{bs}BENTO\#{bs}DOS32A.EXE\" : \"C:\#{bs}DOS32A.EXE\"
          Tempfile.create([\"dos32a_staged\", \".exe\"]) do |tf|
            tf.binmode
            tf.write(d32_bytes)
            tf.flush
            upload_fn.call(tf.path, dest_d32)
          end
        end
      end
      File.write(dos32a_stamp, \"ok\")
    end

    exe_sha = Digest::SHA256.file(exe_path).hexdigest
    stamp_file = File.join(cache_dir, \"\#{dos_flavor}_\#{dos_ver}_\#{endpoint_key}_\#{dos_name}.sha256\")
    already_staged = false
    if File.exist?(stamp_file) && File.read(stamp_file).strip == exe_sha
      if has_vm_cache
        already_staged = true
      else
        dir_out = +\"\"
        dir_cmd = is_v4 ? \"DIR C:\#{bs}TEMP\#{bs}\#{dos_name}\" : \"DIR \#{dos_name}\"
        comm.execute(dir_cmd, error_check: false) { |_t, d| dir_out << d }
        already_staged = !dir_out.downcase.include?(\"not found\") && dir_out.upcase.include?(raw_stem)
      end
    end

    unless already_staged
      if is_v4
        comm.execute(\"IF NOT EXIST C:\#{bs}TEMP\#{bs}NUL MKDIR C:\#{bs}TEMP\", error_check: false)
      end
      upload_fn.call(exe_path, dos_path)
      File.write(stamp_file, exe_sha)
    end

    dos_args = []
    filter_staged = false
    applet_name = raw_args.first.to_s.downcase
    raw_args.each_with_index do |arg, idx|
      is_complex_filter = (%w[| \" ' { } [ ]].any? { |c| arg.include?(c) } || arg.include?(\" \"))
      if raw_stem == \"TOYBOX\" && applet_name == \"awk\" && idx.positive? && !filter_staged && !arg.start_with?(\"-\") && is_complex_filter
        flt_upload = \"\#{dos_dir}\#{bs}TBPRG.AWK\"
        flt_arg    = is_v4 ? flt_upload : \"TBPRG.AWK\"
        Tempfile.create([\"tbprg\", \".awk\"]) do |tf|
          tf.binmode
          tf.write(\"\#{arg}\\r\\n\")
          tf.flush
          upload_fn.call(tf.path, flt_upload)
        end
        dos_args << \"-f\" << flt_arg
        filter_staged = true
      else
        dos_args << arg
      end
    end

    arg_str = dos_args.join(\" \")
    dos32a_bin = is_v4 ? \"C:\#{bs}BENTO\#{bs}DOS32A.EXE\" : \"DOS32A.EXE\"
    cmd_line = arg_str.empty? ? \"\#{dos32a_bin} \#{cmd_exe}\" : \"\#{dos32a_bin} \#{cmd_exe} \#{arg_str}\"

    cap_buf = +\"\"
    rc = comm.execute(cmd_line, error_check: false) do |_type, data|
      cap_buf << data
    end
    [cap_buf, rc, cmd_line]
  ensure
    comm.send(:close_socket) if defined?(comm) && comm && comm.respond_to?(:close_socket, true)
  end
end

cleaned = captured.gsub(\"\\r\\n\", \"\\n\")
                  .lines
                  .reject do |ln|
                    s = ln.chomp
                    unprompted = s.sub(/\\A[A-Za-z](?::[^>]*>|:|>)[ \\t]*/, \"\")
                    ln.include?(\"DOS/32A warning (9004)\") ||
                      s.match?(/\\A[A-Za-z](?::[^>]*>|:|>)[ \\t]*\\z/) ||
                      unprompted == run_line ||
                      unprompted.start_with?(\"ECHO ===EXIT_\")
                  end
                  .join
                  .sub(/\\A\\n+/, \"\")
\$stdout.print(cleaned)
\$stdout.flush
if captured.include?(\"DOS/32A fatal\") || captured.include?(\"DOS/32A run-time\") || captured.include?(\"Program too big\")
  exit(1)
end
exit(exit_code.to_i)
")
    toybox_write_var_if_different("${TOYBOX_DOS_EMULATOR_RB}" _tb_dos_emulator_rb_text)
    list(GET CMAKE_CROSSCOMPILING_EMULATOR 0 _tb_emu_ruby)
    if(EXISTS "${_tb_emu_ruby}" AND "${_tb_emu_ruby}" MATCHES "(^|[/\\\\])ruby([^/\\\\]*)?(\\.exe)?$")
        set(_tb_dos_emulator_cmd "${_tb_emu_ruby};${TOYBOX_DOS_EMULATOR_RB}")
    else()
        set(_tb_dos_emulator_cmd "/usr/bin/env;ruby;${TOYBOX_DOS_EMULATOR_RB}")
    endif()
    set_target_properties(toybox PROPERTIES
        CROSSCOMPILING_EMULATOR "${_tb_dos_emulator_cmd}"
    )
endif()

if(BUILD_TESTING)
    string(ASCII 92 _TB_BS)
    add_test(NAME toybox_version COMMAND toybox --version)
    set_tests_properties(toybox_version PROPERTIES PASS_REGULAR_EXPRESSION "^toybox 0${_TB_BS}.8${_TB_BS}.15")

    add_test(NAME toybox_list COMMAND toybox)
    set_tests_properties(toybox_list PROPERTIES PASS_REGULAR_EXPRESSION "echo.*grep.*sed.*tar")

    add_test(NAME toybox_help_echo COMMAND toybox help echo)
    set_tests_properties(toybox_help_echo PROPERTIES PASS_REGULAR_EXPRESSION "usage: echo")

    add_test(NAME toybox_echo COMMAND toybox echo "hello toybox-windows")
    set_tests_properties(toybox_echo PROPERTIES PASS_REGULAR_EXPRESSION "^hello toybox-windows")

    add_test(NAME toybox_printf COMMAND toybox printf "%s-%04d" "item" 42)
    set_tests_properties(toybox_printf PROPERTIES PASS_REGULAR_EXPRESSION "^item-0042")

    add_test(NAME toybox_true COMMAND toybox true)

    add_test(NAME toybox_test_expr COMMAND toybox test 42 -eq 42)

    add_test(NAME toybox_expr_math COMMAND toybox expr 6 + 7)
    set_tests_properties(toybox_expr_math PROPERTIES PASS_REGULAR_EXPRESSION "^13")

    add_test(NAME toybox_seq COMMAND toybox seq 1 3)
    set_tests_properties(toybox_seq PROPERTIES PASS_REGULAR_EXPRESSION "^1[\r\n]+2[\r\n]+3")

    add_test(NAME toybox_basename COMMAND toybox basename /usr/local/bin/toybox.exe .exe)
    set_tests_properties(toybox_basename PROPERTIES PASS_REGULAR_EXPRESSION "^toybox")

    add_test(NAME toybox_dirname COMMAND toybox dirname /usr/local/bin/toybox)
    set_tests_properties(toybox_dirname PROPERTIES PASS_REGULAR_EXPRESSION "^/usr/local/bin")

    add_test(NAME toybox_factor COMMAND toybox factor 42)
    set_tests_properties(toybox_factor PROPERTIES PASS_REGULAR_EXPRESSION "^42: 2 3 7")

    add_test(NAME toybox_uname COMMAND toybox uname)

    add_test(NAME toybox_whoami COMMAND toybox whoami)

    add_test(NAME toybox_pwd COMMAND toybox pwd)

    add_test(NAME toybox_uuidgen COMMAND toybox uuidgen)
    set_tests_properties(toybox_uuidgen PROPERTIES PASS_REGULAR_EXPRESSION "^[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-4[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[89abAB][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]")

    add_test(NAME toybox_awk COMMAND toybox awk "BEGIN { print 21 * 2 }")
    set_tests_properties(toybox_awk PROPERTIES PASS_REGULAR_EXPRESSION "^42")

    find_package(Git QUIET)
    if(GIT_EXECUTABLE AND EXISTS "${TOYBOX_SOURCE_DIR}/.git")
        set(_tb_immutability_cmake "${CMAKE_CURRENT_BINARY_DIR}/check_upstream_immutability.cmake")
        string(CONCAT _tb_immutability_text
"foreach(_git_env_var
    GIT_ALTERNATE_OBJECT_DIRECTORIES
    GIT_CONFIG
    GIT_CONFIG_PARAMETERS
    GIT_CONFIG_COUNT
    GIT_OBJECT_DIRECTORY
    GIT_DIR
    GIT_WORK_TREE
    GIT_IMPLICIT_WORK_TREE
    GIT_GRAFT_FILE
    GIT_INDEX_FILE
    GIT_NO_REPLACE_OBJECTS
    GIT_REPLACE_REF_BASE
    GIT_PREFIX
    GIT_SHALLOW_FILE
    GIT_COMMON_DIR
)
    unset(ENV{\${_git_env_var}})
endforeach()
execute_process(
    COMMAND ${_TB_DQ}${GIT_EXECUTABLE}${_TB_DQ} -C ${_TB_DQ}${TOYBOX_SOURCE_DIR}${_TB_DQ} status --porcelain
    RESULT_VARIABLE _git_rc
    OUTPUT_VARIABLE _git_out
    ERROR_VARIABLE _git_err
    OUTPUT_STRIP_TRAILING_WHITESPACE
)
if(NOT _git_rc EQUAL 0)
    message(FATAL_ERROR ${_TB_DQ}git status failed (\${_git_rc}): \${_git_err}${_TB_DQ})
endif()
if(NOT ${_TB_DQ}\${_git_out}${_TB_DQ} STREQUAL ${_TB_DQ}${_TB_DQ})
    message(FATAL_ERROR ${_TB_DQ}Upstream TOYBOX_SOURCE_DIR was modified:${_TB_BS}n\${_git_out}${_TB_DQ})
endif()
")
        toybox_write_var_if_different("${_tb_immutability_cmake}" _tb_immutability_text)
        add_test(
            NAME test_upstream_immutability
            COMMAND "${CMAKE_COMMAND}" -P "${_tb_immutability_cmake}"
        )
    endif()

    if(NOT TOYBOX_TARGET_DOS)
        find_package(Python3 REQUIRED COMPONENTS Interpreter)
        set(_pipeline_cmd
            "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/scripts/run_toybox_tests.py"
            --toybox "$<TARGET_FILE:toybox>"
        )
        if(CMAKE_CROSSCOMPILING_EMULATOR)
            list(APPEND _pipeline_cmd --emulator "${CMAKE_CROSSCOMPILING_EMULATOR}")
        endif()
        add_test(
            NAME toybox_pipeline_suite
            COMMAND ${_pipeline_cmd}
        )
    endif()
endif()
