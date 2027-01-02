// 决定什么时候把页面的新画面交给 SteamVR，以及主循环多久看一次 SteamVR。
#pragma once

#include <chrono>

namespace ksub {

using SteadyClock = std::chrono::steady_clock;

// 面板看不见时不提交画面，也很少查看 SteamVR，免得在后台占用显卡和 CPU。
class FramePacer {
public:
    // takes_input：手柄可以点这个页面。
    explicit FramePacer(bool takes_input) : takes_input_(takes_input) {}

    // 变为可见时总要提交一次：页面没有变化就不会有新画面，面板会一直空着。
    void set_visible(bool visible);
    bool visible() const { return visible_; }

    void frame_arrived();

    // 返回 true 时应该立即提交，并且已经记作提交过。
    bool take_submission(SteadyClock::time_point now);

    // 主循环最多可以等多久。SteamVR 的手柄事件只能靠轮询得到，所以可以点的面板要看得勤。
    // 不能点的面板（字幕）平时用长间隔，新画面会提前结束等待。
    SteadyClock::duration poll_interval() const;

private:
    bool takes_input_;
    SteadyClock::time_point last_submission_{};
    bool visible_ = false;
    bool pending_ = false;
    bool submitted_once_ = false;
};

}  // namespace ksub
