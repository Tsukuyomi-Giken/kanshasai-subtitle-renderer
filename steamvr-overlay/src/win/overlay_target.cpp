#include "overlay_target.h"

#include <string>

#include "common.h"

namespace ksub {

namespace {

// 面板的标识和 autolaunch.cpp 的应用标识相同，和程序的名字不同：SteamVR 按应用标识保存自动启动设置，
// 改了它设置就不再对应。
constexpr const char* dashboard_key = "tsukuyomi.kanshasai_subtitles";
constexpr const char* dashboard_name = "Kanshasai Subtitle Renderer";
constexpr const char* headset_key = "tsukuyomi.kanshasai_subtitles.headset";
constexpr const char* headset_name = "Kanshasai Subtitle Renderer (headset)";

constexpr float headset_distance = 2.0F;  // 米
constexpr float headset_drop = 0.3F;

constexpr int most_refused_images = 30;
constexpr uint32_t longest_keyboard_text = 256;  // 和 page_messages.cpp 的上限相同

vr::IVROverlay& overlays() {
    vr::IVROverlay* const pointer = vr::VROverlay();
    if (pointer == nullptr) {
        throw Failure(Status::overlay_failed, "this SteamVR version does not offer IVROverlay");
    }
    return *pointer;
}

std::string error_text(const char* step, vr::EVROverlayError error) {
    return std::string(step) + ": " + overlays().GetOverlayErrorNameFromEnum(error);
}

void require(vr::EVROverlayError error, const char* step) {
    if (error != vr::VROverlayError_None) {
        const bool taken = error == vr::VROverlayError_KeyInUse;
        throw Failure(taken ? Status::already_running : Status::overlay_failed, error_text(step, error));
    }
}

void set_up_image(vr::VROverlayHandle_t handle, const PageLayout& layout) {
    const vr::VRTextureBounds_t whole{0.0F, 0.0F, 1.0F, 1.0F};
    require(overlays().SetOverlayTextureBounds(handle, &whole), "SetOverlayTextureBounds");
    require(overlays().SetOverlayWidthInMeters(handle, layout.width_in_meters), "SetOverlayWidthInMeters");
}

}  // namespace

std::unique_ptr<OverlayTarget> OverlayTarget::dashboard(const std::filesystem::path& icon, const PageLayout& layout) {
    vr::VROverlayHandle_t panel = vr::k_ulOverlayHandleInvalid;
    vr::VROverlayHandle_t thumbnail = vr::k_ulOverlayHandleInvalid;
    require(overlays().CreateDashboardOverlay(dashboard_key, dashboard_name, &panel, &thumbnail),
            "CreateDashboardOverlay");
    std::unique_ptr<OverlayTarget> target(new OverlayTarget(panel));

    // 没有图标时，面板仍然能用。
    if (const auto error = overlays().SetOverlayFromFile(thumbnail, path_to_utf8(icon).c_str());
        error != vr::VROverlayError_None) {
        log_debug(error_text("SetOverlayFromFile", error));
    }
    set_up_image(panel, layout);
    const SurfaceSize size = layout.surface();
    const vr::HmdVector2_t mouse_scale{{static_cast<float>(size.width), static_cast<float>(size.height)}};
    require(overlays().SetOverlayMouseScale(panel, &mouse_scale), "SetOverlayMouseScale");
    require(overlays().SetOverlayInputMethod(panel, vr::VROverlayInputMethod_Mouse), "SetOverlayInputMethod");
    require(overlays().SetOverlayFlag(panel, vr::VROverlayFlags_SendVRSmoothScrollEvents, true), "SetOverlayFlag");
    return target;
}

std::unique_ptr<OverlayTarget> OverlayTarget::headset(const PageLayout& layout) {
    vr::VROverlayHandle_t panel = vr::k_ulOverlayHandleInvalid;
    require(overlays().CreateOverlay(headset_key, headset_name, &panel), "CreateOverlay");
    std::unique_ptr<OverlayTarget> target(new OverlayTarget(panel));

    set_up_image(panel, layout);
    // 截取的画面是预乘 alpha 的。不说明的话，半透明的边缘颜色不对。
    require(overlays().SetOverlayFlag(panel, vr::VROverlayFlags_IsPremultiplied, true), "SetOverlayFlag");
    require(overlays().SetOverlayInputMethod(panel, vr::VROverlayInputMethod_None), "SetOverlayInputMethod");
    const auto rows = headset_transform(headset_distance, headset_drop);
    vr::HmdMatrix34_t matrix{};
    for (std::size_t row = 0; row < rows.size(); ++row) {
        for (std::size_t column = 0; column < rows[row].size(); ++column) {
            matrix.m[row][column] = rows[row][column];
        }
    }
    require(overlays().SetOverlayTransformTrackedDeviceRelative(panel, vr::k_unTrackedDeviceIndex_Hmd, &matrix),
            "SetOverlayTransformTrackedDeviceRelative");
    require(overlays().ShowOverlay(panel), "ShowOverlay");
    return target;
}

OverlayTarget::~OverlayTarget() {
    if (vr::IVROverlay* const pointer = vr::VROverlay()) {
        pointer->DestroyOverlay(handle_);
    }
}

bool OverlayTarget::visible() const {
    return overlays().IsOverlayVisible(handle_);
}

void OverlayTarget::submit(ID3D11Texture2D* image) {
    // 页面用 sRGB 绘制，在 OpenVR 里叫 Gamma。
    const vr::Texture_t texture{image, vr::TextureType_DirectX, vr::ColorSpace_Gamma};
    const vr::EVROverlayError error = overlays().SetOverlayTexture(handle_, &texture);
    if (error == vr::VROverlayError_None) {
        refused_images_ = 0;
    } else if (++refused_images_ >= most_refused_images) {
        throw Failure(Status::overlay_failed, error_text("SetOverlayTexture", error));
    }
}

std::optional<vr::VREvent_t> OverlayTarget::next_event() {
    vr::VREvent_t event{};
    if (!overlays().PollNextOverlayEvent(handle_, &event, sizeof(event))) {
        return std::nullopt;
    }
    return event;
}

void OverlayTarget::show_keyboard(const PageMessage& field) {
    // Minimal 模式下，每次按键都是单独的事件，打出的字直接显示在页面的输入框里。
    const vr::EVROverlayError error = overlays().ShowKeyboardForOverlay(
        handle_, field.password ? vr::k_EGamepadTextInputModePassword : vr::k_EGamepadTextInputModeNormal,
        field.multiline ? vr::k_EGamepadTextInputLineModeMultipleLines : vr::k_EGamepadTextInputLineModeSingleLine,
        vr::KeyboardFlag_Minimal, dashboard_name, longest_keyboard_text, field.value.c_str(), 0);
    if (error != vr::VROverlayError_None && error != vr::VROverlayError_KeyboardAlreadyInUse) {
        log_debug(error_text("ShowKeyboardForOverlay", error));
    }
}

void OverlayTarget::hide_keyboard() {
    overlays().HideKeyboard();
}

}  // namespace ksub
