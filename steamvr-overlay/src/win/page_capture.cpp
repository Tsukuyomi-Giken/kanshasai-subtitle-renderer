#include "page_capture.h"

#include <windows.graphics.directx.direct3d11.interop.h>

#include <utility>

namespace ksub {

namespace capture = winrt::Windows::Graphics::Capture;

PageCapture::PageCapture(const Graphics& graphics, const winrt::Windows::UI::Composition::Visual& visual,
                         SurfaceSize size, std::shared_ptr<winrt::handle> image_event)
    : graphics_(graphics) {
    try {
        frames_ = capture::Direct3D11CaptureFramePool::CreateFreeThreaded(
            graphics_.capture_device, winrt::Windows::Graphics::DirectX::DirectXPixelFormat::B8G8R8A8UIntNormalized, 2,
            {size.width, size.height});
        // 在 frame pool 的线程里运行，所以只设置事件，不能使用这个对象。
        frame_arrived_ = frames_.FrameArrived(
            winrt::auto_revoke, [event = std::move(image_event)](const auto&, const auto&) { SetEvent(event->get()); });
        capture_ = frames_.CreateCaptureSession(capture::GraphicsCaptureItem::CreateFromVisual(visual));
        capture_.StartCapture();
    } catch (const winrt::hresult_error&) {
        throw Failure(Status::overlay_failed, "capturing the page failed: " + current_exception_text());
    }
}

PageCapture::~PageCapture() {
    guarded([&] {
        frame_arrived_.revoke();
        capture_.Close();
        frames_.Close();
    });
}

bool PageCapture::take_image() {
    const auto frame = newest_frame();
    if (!frame) {
        return false;
    }
    const auto access = frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
    winrt::com_ptr<ID3D11Texture2D> source;
    winrt::check_hresult(access->GetInterface(IID_PPV_ARGS(source.put())));
    if (!image_) {
        D3D11_TEXTURE2D_DESC description{};
        source->GetDesc(&description);
        description.Usage = D3D11_USAGE_DEFAULT;
        description.BindFlags = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_RENDER_TARGET;
        description.CPUAccessFlags = 0;
        description.MiscFlags = 0;
        winrt::check_hresult(graphics_.device->CreateTexture2D(&description, nullptr, image_.put()));
    }
    graphics_.context->CopyResource(image_.get(), source.get());
    frame.Close();  // 把纹理还给 frame pool
    return true;
}

void PageCapture::discard_images() {
    if (const auto frame = newest_frame()) {
        frame.Close();
    }
}

capture::Direct3D11CaptureFrame PageCapture::newest_frame() {
    capture::Direct3D11CaptureFrame newest{nullptr};
    while (const auto frame = frames_.TryGetNextFrame()) {
        if (newest) {
            newest.Close();
        }
        newest = frame;
    }
    return newest;
}

}  // namespace ksub
