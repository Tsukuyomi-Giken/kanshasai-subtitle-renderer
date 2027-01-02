#include "graphics.h"

#include <d3d11_4.h>
#include <dxgi1_4.h>
#include <openvr.h>
#include <windows.graphics.directx.direct3d11.interop.h>

#include <cstdint>
#include <cstring>

namespace ksub {

namespace {

// 电脑有多块显卡时，SteamVR 只接受它自己使用的那一块上的纹理。它没有告诉是哪一块时返回空。
winrt::com_ptr<IDXGIAdapter> steamvr_adapter() {
    winrt::com_ptr<IDXGIFactory4> factory;
    check(CreateDXGIFactory1(__uuidof(IDXGIFactory4), factory.put_void()), Status::overlay_failed, "CreateDXGIFactory1");
    vr::IVRSystem* const system = vr::VRSystem();
    winrt::com_ptr<IDXGIAdapter> adapter;
    if (system == nullptr) {
        return adapter;
    }

    std::uint64_t device = 0;
    system->GetOutputDevice(&device, vr::TextureType_DirectX);
    if (device != 0) {
        LUID luid{};
        static_assert(sizeof(luid) == sizeof(device));
        std::memcpy(&luid, &device, sizeof(luid));
        if (SUCCEEDED(factory->EnumAdapterByLuid(luid, __uuidof(IDXGIAdapter), adapter.put_void()))) {
            return adapter;
        }
    }
    std::int32_t index = -1;
    system->GetDXGIOutputInfo(&index);
    if (index >= 0 && FAILED(factory->EnumAdapters(static_cast<UINT>(index), adapter.put()))) {
        adapter = nullptr;
    }
    return adapter;
}

}  // namespace

Graphics::Graphics() {
    const winrt::com_ptr<IDXGIAdapter> adapter = steamvr_adapter();
    check(D3D11CreateDevice(adapter.get(), adapter ? D3D_DRIVER_TYPE_UNKNOWN : D3D_DRIVER_TYPE_HARDWARE, nullptr,
                            D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, device.put(), nullptr,
                            context.put()),
          Status::overlay_failed, "D3D11CreateDevice");

    // 截取画面的 frame pool 会在自己的线程里使用这个设备。
    winrt::com_ptr<ID3D11Multithread> multithread;
    check(context->QueryInterface(__uuidof(ID3D11Multithread), multithread.put_void()), Status::overlay_failed,
          "ID3D11Multithread");
    multithread->SetMultithreadProtected(TRUE);

    winrt::com_ptr<IDXGIDevice> dxgi_device;
    check(device->QueryInterface(__uuidof(IDXGIDevice), dxgi_device.put_void()), Status::overlay_failed, "IDXGIDevice");
    winrt::com_ptr<::IInspectable> inspectable;
    check(CreateDirect3D11DeviceFromDXGIDevice(dxgi_device.get(), inspectable.put()), Status::overlay_failed,
          "CreateDirect3D11DeviceFromDXGIDevice");
    capture_device = inspectable.as<winrt::Windows::Graphics::DirectX::Direct3D11::IDirect3DDevice>();
}

void Graphics::check_device() const {
    check(device->GetDeviceRemovedReason(), Status::overlay_failed, "the graphics device");
}

}  // namespace ksub
