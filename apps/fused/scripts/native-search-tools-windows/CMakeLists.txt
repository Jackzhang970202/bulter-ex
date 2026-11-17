cmake_minimum_required(VERSION 3.21)

cmake_policy(SET CMP0091 NEW)
project(knowlens_native_ugrep LANGUAGES C CXX)

if(NOT MSVC)
  message(FATAL_ERROR "KnowLens Windows ugrep must be built with MSVC")
endif()

foreach(source_name UGREP PCRE2 ZLIB BZIP2 ZSTD BROTLI)
  if(NOT DEFINED KNOWLENS_${source_name}_SOURCE_DIR)
    message(FATAL_ERROR "Missing KNOWLENS_${source_name}_SOURCE_DIR")
  endif()
endforeach()

if(NOT DEFINED KNOWLENS_UGREP_OUTPUT_DIR)
  message(FATAL_ERROR "Missing KNOWLENS_UGREP_OUTPUT_DIR")
endif()

set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(BUILD_TESTING OFF CACHE BOOL "" FORCE)

# 随机构建目录不能进入最终 PE，否则同版本工具无法跨 CLI 复用同一份 runtime cache。
if(DEFINED KNOWLENS_BUILD_PATH)
  add_compile_options("/pathmap:${KNOWLENS_BUILD_PATH}=knowlens-native-search")
endif()

set(BUILD_STATIC_LIBS ON CACHE BOOL "" FORCE)
set(PCRE2_BUILD_PCRE2_8 ON CACHE BOOL "" FORCE)
set(PCRE2_BUILD_PCRE2_16 OFF CACHE BOOL "" FORCE)
set(PCRE2_BUILD_PCRE2_32 OFF CACHE BOOL "" FORCE)
set(PCRE2_BUILD_PCRE2GREP OFF CACHE BOOL "" FORCE)
set(PCRE2_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(PCRE2_SHOW_REPORT OFF CACHE BOOL "" FORCE)
set(PCRE2_STATIC_RUNTIME ON CACHE BOOL "" FORCE)
set(PCRE2_SUPPORT_JIT ON CACHE BOOL "" FORCE)
add_subdirectory("${KNOWLENS_PCRE2_SOURCE_DIR}" pcre2 EXCLUDE_FROM_ALL)

set(SKIP_INSTALL_ALL ON CACHE BOOL "" FORCE)
add_subdirectory("${KNOWLENS_ZLIB_SOURCE_DIR}" zlib EXCLUDE_FROM_ALL)

add_library(knowlens_bzip2 STATIC
  "${KNOWLENS_BZIP2_SOURCE_DIR}/blocksort.c"
  "${KNOWLENS_BZIP2_SOURCE_DIR}/huffman.c"
  "${KNOWLENS_BZIP2_SOURCE_DIR}/crctable.c"
  "${KNOWLENS_BZIP2_SOURCE_DIR}/randtable.c"
  "${KNOWLENS_BZIP2_SOURCE_DIR}/compress.c"
  "${KNOWLENS_BZIP2_SOURCE_DIR}/decompress.c"
  "${KNOWLENS_BZIP2_SOURCE_DIR}/bzlib.c"
)
target_compile_definitions(knowlens_bzip2 PRIVATE _CRT_SECURE_NO_WARNINGS)
target_include_directories(knowlens_bzip2 PUBLIC "${KNOWLENS_BZIP2_SOURCE_DIR}")

set(ZSTD_BUILD_CONTRIB OFF CACHE BOOL "" FORCE)
set(ZSTD_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
set(ZSTD_BUILD_SHARED OFF CACHE BOOL "" FORCE)
set(ZSTD_BUILD_STATIC ON CACHE BOOL "" FORCE)
set(ZSTD_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(ZSTD_USE_STATIC_RUNTIME ON CACHE BOOL "" FORCE)
add_subdirectory("${KNOWLENS_ZSTD_SOURCE_DIR}/build/cmake" zstd EXCLUDE_FROM_ALL)

set(BROTLI_BUNDLED_MODE ON CACHE BOOL "" FORCE)
add_subdirectory("${KNOWLENS_BROTLI_SOURCE_DIR}" brotli EXCLUDE_FROM_ALL)

set(KNOWLENS_VIIZ_SOURCE_DIR "${KNOWLENS_UGREP_SOURCE_DIR}/lzma/C")
add_library(knowlens_viiz STATIC
  "${KNOWLENS_VIIZ_SOURCE_DIR}/viizip.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zAlloc.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zArcIn.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zBuf.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zBuf2.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zCrc.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zCrcOpt.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zDec.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zFile.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/7zStream.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/Bcj2.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/Bra.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/Bra86.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/BraIA64.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/CpuArch.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/Delta.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/Lzma2Dec.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/LzmaDec.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/Ppmd7.c"
  "${KNOWLENS_VIIZ_SOURCE_DIR}/Ppmd7Dec.c"
)
target_compile_definitions(knowlens_viiz PRIVATE
  Z7_PPMD_SUPPORT
  Z7_EXTRACT_ONLY
  NDEBUG
  _CRT_SECURE_NO_WARNINGS
)
target_include_directories(knowlens_viiz PUBLIC "${KNOWLENS_VIIZ_SOURCE_DIR}")

set(KNOWLENS_REFLEX_SOURCES
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/block_scripts.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/composer.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/convert.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/debug.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/error.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/input.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/language_scripts.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/letter_case.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/letter_scripts.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/matcher.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/pattern.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/posix.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/simd.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/unicode.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/lib/utf8.cpp"
)

add_library(knowlens_reflex STATIC ${KNOWLENS_REFLEX_SOURCES})
target_compile_definitions(knowlens_reflex PRIVATE WITH_NO_CODEGEN)

add_executable(ugrep
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/ugrep.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/cnf.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/glob.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/output.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/query.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/screen.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/stats.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/vkey.cpp"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src/zopen.c"
)

add_library(knowlens_ugrep_contract INTERFACE)
target_compile_definitions(knowlens_ugrep_contract INTERFACE
  HAVE_LIBBROTLI
  HAVE_LIBBZ2
  HAVE_LIBZ
  HAVE_LIBZSTD
  HAVE_PCRE2
  NDEBUG
  PCRE2_STATIC
  WITH_COLOR
  WITH_NO_INDENT
  _CONSOLE
  _CRT_NONSTDC_NO_WARNINGS
  _CRT_SECURE_NO_WARNINGS
)
if(CMAKE_GENERATOR_PLATFORM STREQUAL "ARM64")
  target_compile_definitions(knowlens_ugrep_contract INTERFACE HAVE_NEON)
else()
  target_compile_definitions(knowlens_ugrep_contract INTERFACE HAVE_SSE2)
endif()
target_compile_features(knowlens_ugrep_contract INTERFACE cxx_std_17)
# ugrep 固定源码是无 BOM UTF-8；中文 Windows 按 CP936 解析时会触发 C4819/C1070，并改写 UTF-8 字符串字面量。
target_compile_options(knowlens_ugrep_contract INTERFACE
  /utf-8
  $<$<COMPILE_LANGUAGE:CXX>:/EHsc>
)
target_include_directories(knowlens_ugrep_contract INTERFACE
  "${KNOWLENS_UGREP_SOURCE_DIR}/include"
  "${KNOWLENS_UGREP_SOURCE_DIR}/src"
  "${KNOWLENS_VIIZ_SOURCE_DIR}"
)

target_link_libraries(knowlens_reflex PRIVATE knowlens_ugrep_contract pcre2-8-static)
target_link_libraries(ugrep PRIVATE
  knowlens_ugrep_contract
  knowlens_reflex
  knowlens_viiz
  pcre2-8-static
  zlibstatic
  knowlens_bzip2
  libzstd_static
  brotlienc
  brotlidec
  brotlicommon
)
target_link_options(ugrep PRIVATE /Brepro)
set_target_properties(ugrep PROPERTIES
  RUNTIME_OUTPUT_DIRECTORY "${KNOWLENS_UGREP_OUTPUT_DIR}"
  RUNTIME_OUTPUT_DIRECTORY_RELEASE "${KNOWLENS_UGREP_OUTPUT_DIR}"
)
