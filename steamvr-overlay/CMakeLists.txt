# kanshasai-subtitle-renderer-steamvr-overlay.exe：在 SteamVR 面板里显示控制台，或在桌面的 VRChat 窗口上显示字幕。
# Windows 上构建全部内容，其他系统只构建 src/core 和它的测试。
cmake_minimum_required(VERSION 3.24)

# 组件和控制台用同一个版本号，只取数字部分：Windows 的文件版本放不下 -alpha.1 这样的后缀。
file(STRINGS "${CMAKE_CURRENT_LIST_DIR}/../pyproject.toml" version_line
     REGEX "^version = \"[0-9]+\\.[0-9]+\\.[0-9]+" LIMIT_COUNT 1)
string(REGEX MATCH "[0-9]+\\.[0-9]+\\.[0-9]+" package_version "${version_line}")
if(package_version STREQUAL "")
  message(FATAL_ERROR "No version found in pyproject.toml.")
endif()

project(kanshasai-subtitle-renderer-steamvr-overlay VERSION "${package_version}" LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
# 静态链接 C++ 运行库，玩家不用另外安装。
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

# 自己的代码有警告就停止构建。用 <> 引入的头文件算外部代码，不检查。
# 没有 /utf-8 时，MSVC 按系统代码页读源码，中文注释会出错。这个选项对 rc.exe 无效，所以 overlay.rc 和
# ksub_version.h.in 只写 ASCII。
add_library(ksub_warnings INTERFACE)
if(MSVC)
  target_compile_options(ksub_warnings INTERFACE
    "$<$<COMPILE_LANGUAGE:CXX>:/W4;/WX;/permissive-;/utf-8;/external:anglebrackets;/external:W0>")
else()
  target_compile_options(ksub_warnings INTERFACE -Wall -Wextra -Wpedantic -Werror)
endif()

# 不用调用 Windows 就能决定的规则都放在 src/core，这样 Linux 和 macOS 上也能测试。
# 这里不能引入 Windows 头文件。
add_library(ksub_core STATIC
  src/core/desktop_overlay.cpp
  src/core/frame_pacer.cpp
  src/core/input_mapper.cpp
  src/core/options.cpp
  src/core/overlay_layout.cpp
  src/core/page_messages.cpp
  src/core/status_report.cpp
)
target_include_directories(ksub_core PUBLIC src)
target_link_libraries(ksub_core PRIVATE ksub_warnings)

option(BUILD_TESTING "Build the tests of src/core" ON)
if(BUILD_TESTING)
  enable_testing()
  add_executable(core_tests
    tests/core_tests.cpp
    tests/desktop_overlay_tests.cpp
    tests/frame_pacer_tests.cpp
    tests/input_mapper_tests.cpp
    tests/options_tests.cpp
    tests/overlay_layout_tests.cpp
    tests/page_messages_tests.cpp
    tests/retry_delay_tests.cpp
    tests/status_report_tests.cpp
  )
  target_link_libraries(core_tests PRIVATE ksub_core ksub_warnings)
  add_test(NAME core COMMAND core_tests)

  find_program(KSUB_NODE node)
  if(KSUB_NODE)
    add_test(NAME focus_script
             COMMAND "${KSUB_NODE}" --test "${CMAKE_CURRENT_SOURCE_DIR}/tests/focus_script.test.js")
  endif()
endif()

if(NOT WIN32)
  return()
endif()

# third_party 里的 openvr_api.dll 和 WebView2 静态库都是 x64 版本。
if(NOT MSVC OR NOT CMAKE_CXX_COMPILER_ARCHITECTURE_ID STREQUAL "x64")
  message(FATAL_ERROR "The overlay needs the 64-bit Microsoft compiler: cmake -A x64.")
endif()
enable_language(RC)
include(third_party/dependencies.cmake)

configure_file(src/win/ksub_version.h.in generated/ksub_version.h @ONLY)

add_executable(kanshasai-subtitle-renderer-steamvr-overlay WIN32
  src/win/app.cpp
  src/win/autolaunch.cpp
  src/win/common.cpp
  src/win/desktop_app.cpp
  src/win/desktop_window.cpp
  src/win/game_window.cpp
  src/win/graphics.cpp
  src/win/main.cpp
  src/win/openvr_runtime.cpp
  src/win/overlay.rc
  src/win/overlay_target.cpp
  src/win/page_capture.cpp
  src/win/page_host.cpp
  src/win/process_watch.cpp
  src/win/web_surface.cpp
)
# overlay.rc 会嵌入 app_manifest.xml，清单改动后资源也要重新编译。
set_source_files_properties(src/win/overlay.rc PROPERTIES
  OBJECT_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/win/app_manifest.xml")
target_include_directories(kanshasai-subtitle-renderer-steamvr-overlay PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/generated")
target_compile_definitions(kanshasai-subtitle-renderer-steamvr-overlay PRIVATE
  NOMINMAX UNICODE _UNICODE WIN32_LEAN_AND_MEAN WINVER=0x0A00 _WIN32_WINNT=0x0A00)
target_link_libraries(kanshasai-subtitle-renderer-steamvr-overlay PRIVATE
  ksub_core ksub_warnings ksub_openvr ksub_webview2 CoreMessaging d3d11 dwmapi dxgi runtimeobject)
target_link_options(kanshasai-subtitle-renderer-steamvr-overlay PRIVATE
  /MANIFEST:NO              # 清单由 overlay.rc 嵌入，链接器不再生成一份
  /DEPENDENTLOADFLAG:0x800  # 系统 DLL 只从 System32 载入，不会载入程序文件夹里的同名文件
)

# 增减文件时，同步修改 packaging/build_overlay.py 里的 OVERLAY_FILES。icon.png 由那个脚本生成。
install(TARGETS kanshasai-subtitle-renderer-steamvr-overlay RUNTIME DESTINATION .)
install(FILES kanshasai-subtitles.vrmanifest "${KSUB_OPENVR_DLL}" "${KSUB_LICENSES}" DESTINATION .)
