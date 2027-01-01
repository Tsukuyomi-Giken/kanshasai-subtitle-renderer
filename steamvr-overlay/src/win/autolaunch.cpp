#include "autolaunch.h"

#include <array>
#include <string>

#include "common.h"
#include "openvr_runtime.h"

namespace ksub {

namespace {

// 和 kanshasai-subtitles.vrmanifest 里的相同。标识和登记文件的名字都和程序的名字不同：SteamVR 按标识保存
// 自动启动设置，另一个文件夹里的登记要按同一个文件名才找得到，改了它们，已有的设置就不再对应。
constexpr const char* application_key = "tsukuyomi.kanshasai_subtitles";

void require(vr::IVRApplications& applications, vr::EVRApplicationError error, const char* step) {
    if (error != vr::VRApplicationError_None) {
        throw Failure(Status::autolaunch_failed,
                      std::string(step) + ": " + applications.GetApplicationsErrorNameFromEnum(error));
    }
}

// SteamVR 可能还登记着另一个文件夹里的控制台，要取消那一份，免得 SteamVR 启动别处的程序。没有时返回空。
// SteamVR 只告诉程序的路径，登记文件就在程序旁边的 steamvr-overlay 文件夹里。
std::filesystem::path other_manifest(vr::IVRApplications& applications, const std::filesystem::path& manifest) {
    std::array<char, vr::k_unMaxPropertyStringSize> text{};
    vr::EVRApplicationError error = vr::VRApplicationError_None;
    applications.GetApplicationPropertyString(application_key, vr::VRApplicationProperty_BinaryPath_String, text.data(),
                                              static_cast<uint32_t>(text.size()), &error);
    const std::filesystem::path program = std::filesystem::path(to_wide(text.data())).lexically_normal();
    if (error != vr::VRApplicationError_None || !program.is_absolute()) {
        return {};
    }
    const std::filesystem::path other =
        program.parent_path() / manifest.parent_path().filename() / manifest.filename();
    std::error_code ignored;
    if (other == manifest.lexically_normal() || std::filesystem::equivalent(other, manifest, ignored)) {
        return {};
    }
    return other;
}

void unregister(vr::IVRApplications& applications, const std::filesystem::path& manifest) {
    const vr::EVRApplicationError error = applications.RemoveApplicationManifest(path_to_utf8(manifest).c_str());
    if (error != vr::VRApplicationError_None) {
        log_debug(std::string("RemoveApplicationManifest: ") + applications.GetApplicationsErrorNameFromEnum(error));
    }
}

void enable(vr::IVRApplications& applications, const std::filesystem::path& manifest) {
    if (!std::filesystem::is_regular_file(manifest)) {
        throw Failure(Status::autolaunch_failed, "the manifest does not exist");
    }
    if (applications.IsApplicationInstalled(application_key)) {
        if (const auto other = other_manifest(applications, manifest); !other.empty()) {
            unregister(applications, other);
        }
    }
    require(applications, applications.AddApplicationManifest(path_to_utf8(manifest).c_str(), false),
            "AddApplicationManifest");
    require(applications, applications.SetApplicationAutoLaunch(application_key, true), "SetApplicationAutoLaunch");
}

void disable(vr::IVRApplications& applications, const std::filesystem::path& manifest) {
    if (!applications.IsApplicationInstalled(application_key)) {
        return;
    }
    require(applications, applications.SetApplicationAutoLaunch(application_key, false), "SetApplicationAutoLaunch");
    const std::filesystem::path other = other_manifest(applications, manifest);
    unregister(applications, manifest);
    if (!other.empty()) {
        unregister(applications, other);
    }
}

}  // namespace

StatusReport run_autolaunch(Command command, const std::filesystem::path& manifest) {
    // 用 Background 类型，原因见 OpenVrSession::for_overlay()。
    const OpenVrSession session(vr::VRApplication_Background);
    vr::IVRApplications* const applications = vr::VRApplications();
    if (applications == nullptr) {
        throw Failure(Status::autolaunch_failed, "this SteamVR version does not offer IVRApplications");
    }
    if (command == Command::autolaunch_enable) {
        enable(*applications, manifest);
    } else if (command == Command::autolaunch_disable) {
        disable(*applications, manifest);
    }
    // 改完再读一次，以 SteamVR 实际保存的为准。
    const bool on = applications->IsApplicationInstalled(application_key) &&
                    applications->GetApplicationAutoLaunch(application_key);
    if (on != (command == Command::autolaunch_enable) && command != Command::autolaunch_query) {
        throw Failure(Status::autolaunch_failed, "SteamVR did not keep the setting");
    }
    StatusReport report;
    report.state = on ? state_autolaunch_on : state_autolaunch_off;
    return report;
}

}  // namespace ksub
