cmake_minimum_required(VERSION 3.20)
project(limbex C)
include(FetchContent)
set(CMAKE_C_STANDARD 11)
set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(BUILD_GAMES OFF CACHE BOOL "" FORCE)
# pinned upstream sources, fetched at configure time, never vendored (raylib: zlib, cJSON: MIT)
FetchContent_Declare(raylib GIT_REPOSITORY https://github.com/raysan5/raylib.git GIT_TAG 5.5 GIT_SHALLOW TRUE)
FetchContent_Declare(cjson GIT_REPOSITORY https://github.com/DaveGamble/cJSON.git GIT_TAG v1.7.18 GIT_SHALLOW TRUE
                     SOURCE_SUBDIR _no_cmake)  # we compile cJSON.c ourselves
FetchContent_MakeAvailable(raylib cjson)

set(SRC src/main.c src/app.c src/ipc.c src/fsutf8.c src/ui.c src/screen_main.c src/screen_first.c src/popup_export.c
        src/popup_settings.c src/popup_consent.c src/overlay_diag.c src/lines.c src/bench.c ${cjson_SOURCE_DIR}/cJSON.c)
if(WIN32)
  list(APPEND SRC src/proc_win.c src/dialog_win.c limbex.manifest)  # MSVC embeds .manifest sources
else()
  list(APPEND SRC src/proc_posix.c src/dialog_posix.c)
endif()
add_executable(limbex ${SRC})
target_include_directories(limbex PRIVATE ${cjson_SOURCE_DIR})
target_link_libraries(limbex raylib)
if(WIN32)
  target_link_libraries(limbex ole32 shell32 uuid)
  set_target_properties(limbex PROPERTIES WIN32_EXECUTABLE TRUE)  # no console window
  if(MSVC)
    target_link_options(limbex PRIVATE /ENTRY:mainCRTStartup)
    target_compile_options(limbex PRIVATE /utf-8)  # sources hold KR/JP string literals; default is the system codepage
  else()
    target_link_options(limbex PRIVATE -mwindows)
  endif()
else()
  find_package(Threads REQUIRED)
  target_link_libraries(limbex Threads::Threads m)
endif()

# fallback font until the game's own fonts are copied from the install (OFL 1.1, shipped unmodified with its licence)
set(FALLBACK ${CMAKE_BINARY_DIR}/assets/fallback)
file(DOWNLOAD https://raw.githubusercontent.com/orioncactus/pretendard/v1.3.9/packages/pretendard/dist/public/static/Pretendard-Regular.otf
     ${FALLBACK}/Pretendard-Regular.otf EXPECTED_HASH SHA256=3ffbacde6ab8411f1d2db54bb9b1f0b3ee2a738932033722cf0388c06aed1c93)
file(DOWNLOAD https://raw.githubusercontent.com/orioncactus/pretendard/v1.3.9/LICENSE
     ${FALLBACK}/Pretendard-LICENSE.txt EXPECTED_HASH SHA256=d31ddd9f2bed32fd7e302a205cf2380ba0de6529152d239ef99cfb6f261bfc04)
add_custom_command(TARGET limbex POST_BUILD COMMAND ${CMAKE_COMMAND} -E copy_directory ${CMAKE_BINARY_DIR}/assets $<TARGET_FILE_DIR:limbex>/assets)

enable_testing()
add_test(NAME selftest COMMAND limbex --selftest)
