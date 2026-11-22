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
#   AUTO_WIN_MSVC_GIT_TAG        - Git ref for auto-win-msvc (default: origin/master,
#                                  unpinned so builds always pull latest master).
#   AUTO_WIN_MSVC_FORCE_FETCH    - Ignore local ../auto-win-msvc or ./auto-win-msvc
#                                  checkouts and fetch latest remote ref (default: OFF).
#   BUILD_TESTING                - Enable CTest functional verification suite (default: ON).
# =============================================================================

cmake_minimum_required(VERSION 3.15)
if(POLICY CMP0135)
    cmake_policy(SET CMP0135 NEW)
endif()
if(POLICY CMP0091)
    cmake_policy(SET CMP0091 NEW)
    set(CMAKE_POLICY_DEFAULT_CMP0091 NEW)
endif()
if(POLICY CMP0141)
    cmake_policy(SET CMP0141 NEW)
    set(CMAKE_POLICY_DEFAULT_CMP0141 NEW)
endif()

if((CMAKE_SYSTEM_NAME STREQUAL "Windows" OR CMAKE_SYSTEM_NAME STREQUAL "DOS") AND CMAKE_HOST_SYSTEM_NAME STREQUAL "Darwin")
    set(CMAKE_OSX_ARCHITECTURES "")
endif()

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
    if(NOT CMAKE_C_FLAGS_INIT MATCHES "-3r")
        set(CMAKE_C_FLAGS_INIT "-bt=dos -mf -3r -zq")
    endif()
endif()

project(toybox-windows VERSION 0.8.15 LANGUAGES C)

include(CTest)
include(FetchContent)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/GenerateToyboxHeaders.cmake")

# -----------------------------------------------------------------------------
# 1. Locate or Fetch auto-win-msvc Compatibility Layer
# -----------------------------------------------------------------------------
set(BUILD_SHARED_LIBS OFF CACHE BOOL "Build static libraries" FORCE)
set(AUTO_WIN_MSVC_BUILD_TESTS OFF CACHE BOOL "Disable auto-win-msvc internal tests" FORCE)
set(AUTO_WIN_MSVC_BUILD_TESTING OFF CACHE BOOL "Disable auto-win-msvc internal test targets" FORCE)
set(AUTO_WIN_MSVC_GIT_REPOSITORY "https://github.com/SamuelMarks/auto-win-msvc.git"
    CACHE STRING "Git repository URL for auto-win-msvc")
set(AUTO_WIN_MSVC_GIT_TAG "origin/master"
    CACHE STRING "Git ref for auto-win-msvc (unpinned; tracks latest master)")
option(AUTO_WIN_MSVC_FORCE_FETCH
    "Ignore local ../auto-win-msvc or ./auto-win-msvc checkouts and fetch from AUTO_WIN_MSVC_GIT_REPOSITORY"
    OFF)

set(_awm_effective_git_tag "${AUTO_WIN_MSVC_GIT_TAG}")
if("${_awm_effective_git_tag}" STREQUAL "master")
    set(_awm_effective_git_tag "origin/master")
endif()

if(CMAKE_SYSTEM_NAME STREQUAL "DOS" OR WATCOM OR CMAKE_C_COMPILER_ID MATCHES "Watcom")
    set(TOYBOX_TARGET_DOS TRUE)
    set(AUTO_WIN_MSVC_SINGLE_THREADED ON CACHE BOOL "Enable single-threaded mode for DOS" FORCE)
    string(REPLACE "-d2" "-d0" CMAKE_C_FLAGS_DEBUG "${CMAKE_C_FLAGS_DEBUG}")
    string(REPLACE "debug all" "" CMAKE_EXE_LINKER_FLAGS_DEBUG "${CMAKE_EXE_LINKER_FLAGS_DEBUG}")
    set(_tb_orig_fi "")
    if(CMAKE_C_FLAGS MATCHES "-fi=\"([^\"]+)\"")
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
        string(REPLACE "${_tb_orig_fi}" "${_tb_cached_fi}" _tb_updated_c_flags "${CMAKE_C_FLAGS}")
        set(CMAKE_C_FLAGS "${_tb_updated_c_flags}" CACHE STRING "Flags used by the C compiler" FORCE)
        set(CMAKE_C_FLAGS "${_tb_updated_c_flags}")
    endif()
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
    set(BUILD_TESTING OFF CACHE BOOL "" FORCE)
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
    set(FETCHCONTENT_UPDATES_DISCONNECTED "${_saved_updates_disconnected}")
    set(BUILD_TESTING "${_saved_build_testing}" CACHE BOOL "" FORCE)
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

if(COMMAND auto_win_msvc_transform_sources)
    set(_tb_transform_args
        OUTPUT_DIR "${CMAKE_CURRENT_BINARY_DIR}/src_gen"
        SOURCES ${TOYBOX_RAW_SOURCES}
        OUTPUT_VAR TOYBOX_SOURCES
    )
    if(TOYBOX_TARGET_DOS)
        list(APPEND _tb_transform_args RENAME_MAIN toybox_real_main)
    endif()
    auto_win_msvc_transform_sources(${_tb_transform_args})
    if(TOYBOX_TARGET_DOS)
        set(_tb_dos_entry "${CMAKE_CURRENT_BINARY_DIR}/src_gen/dos_entry.c")
        string(CONCAT _tb_dos_entry_text
"#include <stdlib.h>

int toybox_real_main(int argc, char *argv[]);

int main(int argc, char *argv[])
{
    static char dos_argv0[] = \"toybox\";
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
    return toybox_real_main(argc, argv);
}
")
        toybox_write_var_if_different("${_tb_dos_entry}" _tb_dos_entry_text)
        list(APPEND TOYBOX_SOURCES "${_tb_dos_entry}")
    endif()
else()
    set(TOYBOX_SOURCES ${TOYBOX_RAW_SOURCES})
endif()

# -----------------------------------------------------------------------------
# 5. Executable Target, Include Directories, and Platform Flags
# -----------------------------------------------------------------------------
add_executable(toybox ${TOYBOX_SOURCES})

target_include_directories(toybox PRIVATE
    "${TOYBOX_GENERATED_DIR}"
    "${CMAKE_CURRENT_BINARY_DIR}/src_gen"
    "${TOYBOX_SOURCE_DIR}"
)

if(WIN32 OR MSVC OR MINGW OR TOYBOX_TARGET_DOS)
    target_link_libraries(toybox PRIVATE auto-win-msvc)
endif()

set(_awm_configure_h "${auto_win_msvc_SOURCE_DIR}/include/auto-win-msvc-configure.h")
if(NOT EXISTS "${_awm_configure_h}" AND DEFINED AUTO_WIN_MSVC_DIR)
    set(_awm_configure_h "${AUTO_WIN_MSVC_DIR}/include/auto-win-msvc-configure.h")
endif()

if(MSVC)
    target_compile_definitions(toybox PRIVATE
        _CRT_SECURE_NO_WARNINGS
        _CRT_NONSTDC_NO_DEPRECATE
        _WINSOCK_DEPRECATED_NO_WARNINGS
        WIN32_LEAN_AND_MEAN
    )
    target_compile_options(toybox PRIVATE
        /utf-8
        /std:c11
        /wd4018 /wd4090 /wd4101 /wd4113 /wd4146 /wd4244 /wd4267 /wd4311 /wd4312 /wd4996
    )
    if(EXISTS "${_awm_configure_h}")
        target_compile_options(toybox PRIVATE "/FI${_awm_configure_h}")
    endif()
    target_link_libraries(toybox PRIVATE
        ws2_32
        advapi32
        userenv
        psapi
        iphlpapi
        shlwapi
        bcrypt
    )
elseif(WATCOM OR CMAKE_C_COMPILER_ID MATCHES "Watcom")
    set(_tb_watcom_preinc "${CMAKE_CURRENT_BINARY_DIR}/toybox_watcom_preinclude.h")
    set(_tb_preinc_lines "/* Generated OpenWatcom pre-include wrapper */\n")
    if(CMAKE_C_FLAGS MATCHES "-fi=\"([^\"]+)\"")
        string(APPEND _tb_preinc_lines "#include \"${CMAKE_MATCH_1}\"\n")
    elseif(CMAKE_C_FLAGS MATCHES "-fi=([^ ]+)")
        string(APPEND _tb_preinc_lines "#include \"${CMAKE_MATCH_1}\"\n")
    endif()
    if(EXISTS "${_awm_configure_h}")
        string(APPEND _tb_preinc_lines "#include \"${_awm_configure_h}\"\n")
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
    target_compile_options(toybox PRIVATE "-fi=${_tb_watcom_preinc}")
    target_compile_options(toybox PRIVATE -za99 -wcd=107 -wcd=1178 -wcd=1179 -wcd=124 -wcd=136 -wcd=201 -wcd=202)
elseif(MINGW)
    if(EXISTS "${_awm_configure_h}")
        target_compile_options(toybox PRIVATE "-include" "${_awm_configure_h}")
    endif()
    target_compile_options(toybox PRIVATE -std=gnu11 -w -funsigned-char)
    target_link_libraries(toybox PRIVATE
        ws2_32
        advapi32
        userenv
        psapi
        iphlpapi
        shlwapi
        bcrypt
    )
else()
    target_compile_options(toybox PRIVATE
        -std=gnu11
        -funsigned-char
        -Wno-deprecated-declarations
        -Wno-string-plus-int
        -Wno-char-subscripts
        -Wno-unused-result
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
# 6. OpenWatcom DOS Extender Staging (dos32a.exe / dos4gw.exe)
# -----------------------------------------------------------------------------
if(TOYBOX_TARGET_DOS)
    set(_watcom_env "$ENV{WATCOM}")
    if(_watcom_env)
        file(TO_CMAKE_PATH "${_watcom_env}" _watcom_root)
        foreach(_extender dos32a.exe dos4gw.exe)
            if(EXISTS "${_watcom_root}/binw/${_extender}")
                file(COPY "${_watcom_root}/binw/${_extender}"
                     DESTINATION "${CMAKE_CURRENT_BINARY_DIR}")
            endif()
        endforeach()
    endif()
endif()

# -----------------------------------------------------------------------------
# 7. Installation & CPack Configuration
# -----------------------------------------------------------------------------
install(TARGETS toybox RUNTIME DESTINATION bin)
include("${CMAKE_CURRENT_SOURCE_DIR}/CPackConfig.cmake")
include(CPack)

# -----------------------------------------------------------------------------
# 8. CTest Functional Verification Suite
# -----------------------------------------------------------------------------
if(TOYBOX_TARGET_DOS AND CMAKE_CROSSCOMPILING_EMULATOR AND NOT "${CMAKE_CROSSCOMPILING_EMULATOR}" MATCHES "msdos_ctest_emulator\\.rb")
    set(TOYBOX_DOS_EMULATOR_RB "${CMAKE_CURRENT_BINARY_DIR}/toybox_dos_ctest_emulator.rb")
    string(CONCAT _tb_dos_emulator_rb_text
"#!/usr/bin/env ruby
# frozen_string_literal: true

require \"digest\"
require \"fileutils\"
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

bs          = [92].pack(\"C\")
dos_flavor  = (ENV[\"DOS_FLAVOR\"] || \"msdos\").downcase
dos_ver     = ENV[\"DOS_VERSION\"] || (dos_flavor == \"msdos\" ? \"4.0\" : \"1.3\")
serial_host = ENV[\"DOS_SERIAL_HOST\"] || ENV[\"MSDOS_SERIAL_HOST\"] || ENV[\"FREEDOS_SERIAL_HOST\"] || \"127.0.0.1\"
serial_port = (ENV[\"DOS_SERIAL_PORT\"] || ENV[\"MSDOS_SERIAL_PORT\"] || ENV[\"FREEDOS_SERIAL_PORT\"] || (dos_flavor == \"msdos\" ? \"2324\" : \"2323\")).to_i
is_v4       = (dos_flavor != \"msdos\") || dos_ver.to_s.start_with?(\"4\")
cache_dir   = \"${CMAKE_CURRENT_BINARY_DIR}/.dos_guest_cache\"
FileUtils.mkdir_p(cache_dir)

if dos_flavor == \"msdos\"
  require \"bento/vagrant_msdos\"
  cfg = Bento::VagrantMsdos::Config.new
  cfg.host = serial_host
  cfg.port = serial_port
  cfg.dos_version = dos_ver
  cfg.finalize!
  vm_s   = Struct.new(:communicator, :guest).new(:msdos, :msdos)
  conf_s = Struct.new(:vm, :msdos).new(vm_s, cfg)
  mach_s = Struct.new(:config, :data_dir).new(conf_s, nil)
  comm   = Bento::VagrantMsdos::Communicator.new(mach_s)
else
  require \"bento/vagrant_freedos\"
  cfg = Bento::VagrantFreedos::Config.new
  cfg.host = serial_host
  cfg.port = serial_port
  cfg.finalize!
  vm_s   = Struct.new(:communicator, :guest).new(:freedos, :freedos)
  conf_s = Struct.new(:vm, :freedos).new(vm_s, cfg)
  mach_s = Struct.new(:config, :data_dir).new(conf_s, nil)
  comm   = Bento::VagrantFreedos::Communicator.new(mach_s)
end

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

  if is_v4
    comm.execute(\"IF NOT EXIST C:\#{bs}TEMP\#{bs}NUL MKDIR C:\#{bs}TEMP\", error_check: false)
  end

  dos32a_stamp = File.join(cache_dir, \"DOS32A_\#{dos_flavor}_\#{dos_ver}_\#{serial_port}.stamped\")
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
  stamp_file = File.join(cache_dir, \"\#{dos_flavor}_\#{dos_ver}_\#{serial_port}_\#{dos_name}.sha256\")
  already_staged = false
  if File.exist?(stamp_file) && File.read(stamp_file).strip == exe_sha
    dir_out = +\"\"
    dir_cmd = is_v4 ? \"DIR C:\#{bs}TEMP\#{bs}\#{dos_name}\" : \"DIR \#{dos_name}\"
    comm.execute(dir_cmd, error_check: false) { |_t, d| dir_out << d }
    already_staged = !dir_out.downcase.include?(\"not found\") && dir_out.upcase.include?(raw_stem)
  end

  unless already_staged
    upload_fn.call(exe_path, dos_path)
    File.write(stamp_file, exe_sha)
  end

  dos_args = []
  filter_staged = false
  applet_name = ARGV.first.to_s.downcase
  ARGV.each_with_index do |arg, idx|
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
  run_line = arg_str.empty? ? \"\#{dos32a_bin} \#{cmd_exe}\" : \"\#{dos32a_bin} \#{cmd_exe} \#{arg_str}\"

  captured = +\"\"
  exit_code = comm.execute(run_line, error_check: false) do |_type, data|
    captured << data
  end
  cleaned = captured.gsub(\"\\r\\n\", \"\\n\")
                    .lines
                    .reject { |ln| ln.include?(\"DOS/32A warning (9004)\") }
                    .join
                    .sub(/\\A\\n+/, \"\")
  \$stdout.print(cleaned)
  \$stdout.flush
  if captured.include?(\"DOS/32A fatal\") || captured.include?(\"DOS/32A run-time\") || captured.include?(\"Program too big\")
    exit(1)
  end
  exit(exit_code.to_i)
ensure
  comm.send(:close_socket) if defined?(comm) && comm && comm.respond_to?(:close_socket, true)
end
")
    toybox_write_var_if_different("${TOYBOX_DOS_EMULATOR_RB}" _tb_dos_emulator_rb_text)
    set_target_properties(toybox PROPERTIES
        CROSSCOMPILING_EMULATOR "/usr/bin/env;ruby;${TOYBOX_DOS_EMULATOR_RB}"
    )
endif()

if(BUILD_TESTING)
    string(ASCII 92 _TB_BS)
    add_test(NAME toybox_version COMMAND toybox --version)
    set_tests_properties(toybox_version PROPERTIES PASS_REGULAR_EXPRESSION "toybox 0${_TB_BS}.8${_TB_BS}.15")

    add_test(NAME toybox_list COMMAND toybox)
    set_tests_properties(toybox_list PROPERTIES PASS_REGULAR_EXPRESSION "echo.*grep.*sed.*tar")

    add_test(NAME toybox_help_echo COMMAND toybox help echo)
    set_tests_properties(toybox_help_echo PROPERTIES PASS_REGULAR_EXPRESSION "usage: echo")

    add_test(NAME toybox_echo COMMAND toybox echo "hello toybox-windows")
    set_tests_properties(toybox_echo PROPERTIES PASS_REGULAR_EXPRESSION "hello toybox-windows")

    add_test(NAME toybox_printf COMMAND toybox printf "%s-%04d" "item" 42)
    set_tests_properties(toybox_printf PROPERTIES PASS_REGULAR_EXPRESSION "item-0042")

    add_test(NAME toybox_true COMMAND toybox true)

    add_test(NAME toybox_test_expr COMMAND toybox test 42 -eq 42)

    add_test(NAME toybox_expr_math COMMAND toybox expr 6 + 7)
    set_tests_properties(toybox_expr_math PROPERTIES PASS_REGULAR_EXPRESSION "^13")

    add_test(NAME toybox_seq COMMAND toybox seq 1 3)
    set_tests_properties(toybox_seq PROPERTIES PASS_REGULAR_EXPRESSION "1.*2.*3")

    add_test(NAME toybox_basename COMMAND toybox basename /usr/local/bin/toybox.exe .exe)
    set_tests_properties(toybox_basename PROPERTIES PASS_REGULAR_EXPRESSION "^toybox")

    add_test(NAME toybox_dirname COMMAND toybox dirname /usr/local/bin/toybox)
    set_tests_properties(toybox_dirname PROPERTIES PASS_REGULAR_EXPRESSION "^/usr/local/bin")

    add_test(NAME toybox_factor COMMAND toybox factor 42)
    set_tests_properties(toybox_factor PROPERTIES PASS_REGULAR_EXPRESSION "42: 2 3 7")

    add_test(NAME toybox_uname COMMAND toybox uname)

    add_test(NAME toybox_whoami COMMAND toybox whoami)

    add_test(NAME toybox_pwd COMMAND toybox pwd)

    add_test(NAME toybox_uuidgen COMMAND toybox uuidgen)
    set_tests_properties(toybox_uuidgen PROPERTIES PASS_REGULAR_EXPRESSION "[0-9a-fA-F-]+")

    add_test(NAME toybox_awk COMMAND toybox awk "BEGIN { print 21 * 2 }")
    set_tests_properties(toybox_awk PROPERTIES PASS_REGULAR_EXPRESSION "^42")

    if(NOT TOYBOX_TARGET_DOS)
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
