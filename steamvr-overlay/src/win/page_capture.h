// 把页面的画面复制到 Direct3D 纹理里，交给 SteamVR。页面画在一个 visual 上，不需要普通窗口，桌面上就
// 看不到多余的窗口。
#pragma once

#include "graphics.h"

#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.h>
#include <winrt/Windows.Graphics.h>
#include <winrt/Windows.UI.Composition.h>

#include <memory>

#include "core/input_mapper.h"

namespace ksub {

class PageCapture {
public:
    // 有新画面时设置 image_event。
    PageCapture(const Graphics& graphics, const winrt::Windows::UI::Composition::Visual& visual, SurfaceSize size,
                std::shared_ptr<winrt::handle> image_event);
    ~PageCapture();
    PageCapture(const PageCapture&) = delete;
    PageCapture& operator=(const PageCapture&) = delete;

    // 把最新的画面复制到 image()。没有新画面时返回 false。
    bool take_image();
    // 丢掉新画面。页面刚隐藏时，可能还会送来一张空白的，不能留到下次打开时显示。
    void discard_images();
    ID3D11Texture2D* image() const { return image_.get(); }

private:
    winrt::Windows::Graphics::Capture::Direct3D11CaptureFrame newest_frame();

    const Graphics& graphics_;
    winrt::Windows::Graphics::Capture::Direct3D11CaptureFramePool frames_{nullptr};
    winrt::Windows::Graphics::Capture::Direct3D11CaptureFramePool::FrameArrived_revoker frame_arrived_;
    winrt::Windows::Graphics::Capture::GraphicsCaptureSession capture_{nullptr};
    winrt::com_ptr<ID3D11Texture2D> image_;
};

}  // namespace ksub
