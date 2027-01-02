// 显示页面画面的 SteamVR 面板。
#pragma once

#include <d3d11.h>
#include <openvr.h>

#include <filesystem>
#include <memory>
#include <optional>

#include "core/overlay_layout.h"
#include "core/page_messages.h"

namespace ksub {

// 存在期间必须一直有 OpenVrSession。
class OverlayTarget {
public:
    // 控制台面板，在 SteamVR 底部栏有自己的图标。手柄输入的坐标以页面画面的像素为单位。
    static std::unique_ptr<OverlayTarget> dashboard(const std::filesystem::path& icon, const PageLayout& layout);
    // 字幕面板：透明，一直跟在眼睛前面，不接受输入。
    static std::unique_ptr<OverlayTarget> headset(const PageLayout& layout);

    ~OverlayTarget();
    OverlayTarget(const OverlayTarget&) = delete;
    OverlayTarget& operator=(const OverlayTarget&) = delete;

    bool visible() const;
    // SteamVR 连续多次不接受画面时，抛出 Failure。偶尔一次不算错误。
    void submit(ID3D11Texture2D* image);
    std::optional<vr::VREvent_t> next_event();

    void show_keyboard(const PageMessage& field);
    void hide_keyboard();

private:
    explicit OverlayTarget(vr::VROverlayHandle_t handle) : handle_(handle) {}

    vr::VROverlayHandle_t handle_;
    int refused_images_ = 0;
};

}  // namespace ksub
