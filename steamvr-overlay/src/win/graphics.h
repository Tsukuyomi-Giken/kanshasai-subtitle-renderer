// 接收页面画面的 Direct3D 设备。
#pragma once

#include "common.h"

#include <d3d11.h>

#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>

namespace ksub {

struct Graphics {
    // 要先建立 OpenVrSession。
    Graphics();

    // 显卡驱动重启或显卡被移除后，抛出 Failure。
    void check_device() const;

    winrt::com_ptr<ID3D11Device> device;
    winrt::com_ptr<ID3D11DeviceContext> context;
    winrt::Windows::Graphics::DirectX::Direct3D11::IDirect3DDevice capture_device{nullptr};
};

}  // namespace ksub
