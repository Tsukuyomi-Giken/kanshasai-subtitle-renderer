// 连接正在运行的 SteamVR。
#pragma once

#include <openvr.h>

namespace ksub {

class OpenVrSession {
public:
    explicit OpenVrSession(vr::EVRApplicationType type);
    ~OpenVrSession();
    OpenVrSession(const OpenVrSession&) = delete;
    OpenVrSession& operator=(const OpenVrSession&) = delete;

    // 用来显示面板的连接。SteamVR 没有运行时失败，不会把它启动起来。
    static OpenVrSession for_overlay();
};

}  // namespace ksub
