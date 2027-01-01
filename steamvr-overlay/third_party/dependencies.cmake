# 组件用到的第三方文件。它们不放进仓库，配置时从官方地址下载。
#
# 版本是固定的，下载内容要和这里的 SHA-256 一致，否则停止构建。这样每次构建用的都是同一份文件，
# 地址上的文件被替换时也会发现。换版本时，版本号和它的每个 SHA-256 要一起改。
# SDK 的版本决定最低能用哪个 SteamVR 或 WebView2 Runtime，所以够用就好，不必升到最新。

set(KSUB_OPENVR_VERSION "2.5.1")  # github.com/ValveSoftware/openvr 的发布版本
# headers/openvr.h
set(KSUB_OPENVR_HEADER_SHA256 "94e5545370159c85f87cd6e15dd3739f7c919fc7a6e869f5e4ed463533a07ed0")
# bin/win64/openvr_api.dll
set(KSUB_OPENVR_DLL_SHA256 "54ad7fe4cdb4d88fa818dbf8eb3d1f8ca2ae3b34d2ff115f87191d7d88e0a009")
# LICENSE
set(KSUB_OPENVR_LICENSE_SHA256 "f56ff606104d4ef18e617921a75c73ad73b5a1a1d70c69590c29de16919e04ad")

set(KSUB_WEBVIEW2_VERSION "1.0.3485.44")  # nuget.org 上 Microsoft.Web.WebView2 的版本
# .nupkg 文件
set(KSUB_WEBVIEW2_SHA256 "bc09150b179246ac90189649b13be8e6b11b3ac200e817e18df106e1f3cf489e")

# 不能联网时，用这两个文件夹里的文件构建。这些文件不核对 SHA-256。
set(KSUB_OPENVR_ROOT "$ENV{KSUB_OPENVR_ROOT}" CACHE PATH "Local copy of the OpenVR SDK repository")
set(KSUB_WEBVIEW2_ROOT "$ENV{KSUB_WEBVIEW2_ROOT}" CACHE PATH "Unpacked Microsoft.Web.WebView2 package")

function(ksub_download url sha256 target)
  message(STATUS "Downloading ${url}")
  file(DOWNLOAD "${url}" "${target}" EXPECTED_HASH "SHA256=${sha256}" TLS_VERIFY ON STATUS status)
  list(GET status 0 code)
  if(NOT code EQUAL 0)
    list(GET status 1 reason)
    file(REMOVE "${target}")
    message(FATAL_ERROR "Downloading ${url} failed: ${reason}")
  endif()
endfunction()

function(ksub_require_files name)
  foreach(path IN LISTS ARGN)
    if(NOT EXISTS "${path}")
      message(FATAL_ERROR "${name} is incomplete, missing: ${path}")
    endif()
  endforeach()
endfunction()

if(KSUB_OPENVR_ROOT)
  file(TO_CMAKE_PATH "${KSUB_OPENVR_ROOT}" openvr_root)
else()
  # 只下载用到的几个文件：整个仓库的压缩包很大，还包含所有平台。
  set(openvr_url "https://raw.githubusercontent.com/ValveSoftware/openvr/v${KSUB_OPENVR_VERSION}")
  set(openvr_root "${CMAKE_CURRENT_BINARY_DIR}/third_party/openvr-${KSUB_OPENVR_VERSION}")
  ksub_download("${openvr_url}/headers/openvr.h" "${KSUB_OPENVR_HEADER_SHA256}" "${openvr_root}/headers/openvr.h")
  ksub_download("${openvr_url}/bin/win64/openvr_api.dll" "${KSUB_OPENVR_DLL_SHA256}"
                "${openvr_root}/bin/win64/openvr_api.dll")
  ksub_download("${openvr_url}/LICENSE" "${KSUB_OPENVR_LICENSE_SHA256}" "${openvr_root}/LICENSE")
endif()
set(KSUB_OPENVR_DLL "${openvr_root}/bin/win64/openvr_api.dll")
ksub_require_files("OpenVR" "${openvr_root}/headers/openvr.h" "${KSUB_OPENVR_DLL}" "${openvr_root}/LICENSE")

if(KSUB_WEBVIEW2_ROOT)
  file(TO_CMAKE_PATH "${KSUB_WEBVIEW2_ROOT}" webview2_root)
else()
  set(webview2_root "${CMAKE_CURRENT_BINARY_DIR}/third_party/webview2-${KSUB_WEBVIEW2_VERSION}")
  set(webview2_package "${webview2_root}.nupkg")  # 就是 zip 压缩包
  ksub_download(
    "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/${KSUB_WEBVIEW2_VERSION}/microsoft.web.webview2.${KSUB_WEBVIEW2_VERSION}.nupkg"
    "${KSUB_WEBVIEW2_SHA256}" "${webview2_package}")
  file(ARCHIVE_EXTRACT INPUT "${webview2_package}" DESTINATION "${webview2_root}")
endif()
set(webview2_include "${webview2_root}/build/native/include")
set(webview2_loader "${webview2_root}/build/native/x64/WebView2LoaderStatic.lib")
ksub_require_files("WebView2" "${webview2_include}/WebView2.h" "${webview2_loader}" "${webview2_root}/LICENSE.txt")

# openvr_api.dll 由 src/win/openvr_runtime.cpp 在运行时载入，所以这里不链接导入库。
add_library(ksub_openvr INTERFACE)
target_include_directories(ksub_openvr SYSTEM INTERFACE "${openvr_root}/headers")
target_compile_definitions(ksub_openvr INTERFACE OPENVR_BUILD_STATIC)

# 静态链接 WebView2 的加载器，发布时就少带一个 DLL。
add_library(ksub_webview2 INTERFACE)
target_include_directories(ksub_webview2 SYSTEM INTERFACE "${webview2_include}")
target_link_libraries(ksub_webview2 INTERFACE "${webview2_loader}" version)

# 发布 openvr_api.dll 和 WebView2 加载器时必须附上的许可文本。
file(READ "${openvr_root}/LICENSE" openvr_license)
file(READ "${webview2_root}/LICENSE.txt" webview2_license)
set(KSUB_LICENSES "${CMAKE_CURRENT_BINARY_DIR}/generated/LICENSES.txt")
file(WRITE "${KSUB_LICENSES}"
  "OpenVR SDK (openvr_api.dll)\nhttps://github.com/ValveSoftware/openvr\n\n${openvr_license}\n\n"
  "Microsoft.Web.WebView2 (WebView2 loader)\nhttps://www.nuget.org/packages/Microsoft.Web.WebView2\n\n"
  "${webview2_license}\n")
