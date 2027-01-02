#include "openvr_runtime.h"

#include <string>

#include "common.h"

namespace {

// openvr.h 会用到的 openvr_api.dll 函数。
struct OpenVrApi {
    decltype(&vr::VR_InitInternal2) init = nullptr;
    decltype(&vr::VR_ShutdownInternal) shutdown = nullptr;
    decltype(&vr::VR_IsInterfaceVersionValid) is_interface_version_valid = nullptr;
    decltype(&vr::VR_GetGenericInterface) get_generic_interface = nullptr;
    decltype(&vr::VR_GetInitToken) get_init_token = nullptr;
    decltype(&vr::VR_GetVRInitErrorAsSymbol) error_symbol = nullptr;
};

OpenVrApi api;

template <typename Function>
void find(HMODULE library, const char* name, Function& function) {
    function = reinterpret_cast<Function>(GetProcAddress(library, name));
    if (function == nullptr) {
        throw ksub::Failure(ksub::Status::openvr_unavailable, std::string("openvr_api.dll has no ") + name);
    }
}

// 运行时才载入 openvr_api.dll，所以桌面字幕用不到它，它缺失或损坏时也能报告给控制台。如果链接导入库，
// 缺少它时程序根本启动不了。载入后一直保留到程序结束。
void load_openvr() {
    if (api.init != nullptr) {
        return;
    }
    const std::filesystem::path path = ksub::beside_program(L"openvr_api.dll");
    const HMODULE library =
        LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (library == nullptr) {
        throw ksub::Failure(ksub::Status::openvr_unavailable,
                            ksub::failure_text("loading openvr_api.dll", HRESULT_FROM_WIN32(GetLastError())));
    }
    find(library, "VR_InitInternal2", api.init);
    find(library, "VR_ShutdownInternal", api.shutdown);
    find(library, "VR_IsInterfaceVersionValid", api.is_interface_version_valid);
    find(library, "VR_GetGenericInterface", api.get_generic_interface);
    find(library, "VR_GetInitToken", api.get_init_token);
    find(library, "VR_GetVRInitErrorAsSymbol", api.error_symbol);
}

}  // namespace

// 定义了 OPENVR_BUILD_STATIC 后，openvr.h 把这些函数声明成普通函数。在这里实现它们，就不需要导入库。
namespace vr {

uint32_t VR_InitInternal2(EVRInitError* error, EVRApplicationType type, const char* startup_info) {
    return api.init(error, type, startup_info);
}

void VR_ShutdownInternal() {
    api.shutdown();
}

bool VR_IsInterfaceVersionValid(const char* version) {
    return api.is_interface_version_valid(version);
}

void* VR_GetGenericInterface(const char* version, EVRInitError* error) {
    return api.get_generic_interface(version, error);
}

uint32_t VR_GetInitToken() {
    return api.get_init_token();
}

const char* VR_GetVRInitErrorAsSymbol(EVRInitError error) {
    return api.error_symbol(error);
}

}  // namespace vr

namespace ksub {

OpenVrSession::OpenVrSession(vr::EVRApplicationType type) {
    load_openvr();
    vr::EVRInitError error = vr::VRInitError_None;
    vr::VR_Init(&error, type);
    if (error != vr::VRInitError_None) {
        throw Failure(Status::openvr_unavailable, std::string("VR_Init: ") + vr::VR_GetVRInitErrorAsSymbol(error));
    }
}

OpenVrSession::~OpenVrSession() {
    vr::VR_Shutdown();
}

OpenVrSession OpenVrSession::for_overlay() {
    // SteamVR 没有运行时，只有 Background 类型会失败，其他类型会把它启动起来。所以先用它试一次。
    { const OpenVrSession probe(vr::VRApplication_Background); }
    return OpenVrSession(vr::VRApplication_Overlay);
}

}  // namespace ksub
