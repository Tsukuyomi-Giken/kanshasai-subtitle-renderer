#include "../src/core/desktop_overlay.h"

#include "check.h"

namespace {

using ksub::DesktopSession;
using ksub::GameWindowState;
using ksub::order_step;
using ksub::OrderStep;
using ksub::overlap;
using ksub::ScreenArea;
using ksub::subtitle_area;
using ksub::WindowAbove;
using std::chrono::milliseconds;
using std::chrono::seconds;

void test_area() {
    // 窗口在主屏左边的显示器上。
    const ScreenArea client{-1920, 40, 1600, 900};
    const GameWindowState game{true, false, false, client};
    CHECK(subtitle_area(game) == client);

    CHECK(!subtitle_area(GameWindowState{}));
    CHECK(!subtitle_area(GameWindowState{false, false, false, client}));
    CHECK(!subtitle_area(GameWindowState{true, true, false, client}));
    CHECK(!subtitle_area(GameWindowState{true, false, true, client}));
    CHECK(!subtitle_area(GameWindowState{true, false, false, {0, 0, 0, 900}}));
    CHECK(!subtitle_area(GameWindowState{true, false, false, {0, 0, 1600, 0}}));
    CHECK(!subtitle_area(GameWindowState{true, false, false, {0, 0, -1, -1}}));
}

void test_overlap() {
    const ScreenArea area{-100, 0, 200, 100};
    CHECK(overlap(area, area));
    CHECK(overlap(area, {99, 99, 5, 5}) && overlap({99, 99, 5, 5}, area));
    CHECK(overlap(area, {-20, 40, 5, 5}));
    // 只是挨着，没有重叠。
    CHECK(!overlap(area, {100, 0, 50, 100}) && !overlap(area, {-150, 0, 50, 100}));
    CHECK(!overlap(area, {-100, 100, 200, 9}) && !overlap(area, {-100, -9, 200, 9}));
    CHECK(!overlap(area, {0, 0, 0, 0}));
}

void test_order() {
    for (const bool refused : {false, true}) {
        CHECK(order_step(WindowAbove::subtitles, refused, false, false) == OrderStep::done);
        CHECK(order_step(WindowAbove::subtitles, refused, true, true) == OrderStep::done);
        // VRChat 不再置顶，字幕也要取消置顶，否则前面的窗口挡不住字幕。
        CHECK(order_step(WindowAbove::subtitles, refused, false, true) == OrderStep::not_topmost);

        CHECK(order_step(WindowAbove::none, refused, false, false) == OrderStep::top);
        CHECK(order_step(WindowAbove::none, refused, false, true) == OrderStep::not_topmost);
        CHECK(order_step(WindowAbove::none, refused, true, false) == OrderStep::topmost);
    }
    for (const bool subtitles_topmost : {false, true}) {
        for (const bool game_topmost : {false, true}) {
            CHECK(order_step(WindowAbove::topmost, false, game_topmost, subtitles_topmost) == OrderStep::below_window);
        }
        CHECK(order_step(WindowAbove::normal, false, false, subtitles_topmost) == OrderStep::below_window);
        CHECK(order_step(WindowAbove::normal, true, false, subtitles_topmost) == OrderStep::next_window);
        CHECK(order_step(WindowAbove::topmost, true, true, subtitles_topmost) == OrderStep::next_window);
    }
    // VRChat 上方只剩置顶窗口，不用再往上看。
    CHECK(order_step(WindowAbove::topmost, true, false, false) == OrderStep::top);
    CHECK(order_step(WindowAbove::topmost, true, false, true) == OrderStep::not_topmost);
}

void test_session() {
    const ksub::SteadyClock::time_point start{};
    DesktopSession session(start);
    CHECK(!session.over(false, false, start));
    CHECK(!session.over(false, false, start + milliseconds(9999)));
    CHECK(session.over(false, false, start + seconds(10)));

    // 从最后一次看到 VRChat 运行时算起。
    CHECK(!session.over(false, true, start + seconds(60)));
    CHECK(!session.over(false, false, start + seconds(69)));
    CHECK(!session.over(false, true, start + seconds(69)));
    CHECK(!session.over(false, false, start + seconds(78)));
    CHECK(session.over(false, false, start + seconds(79)));

    CHECK(DesktopSession(start).over(true, true, start));
}

}  // namespace

void test_desktop_overlay() {
    test_area();
    test_overlap();
    test_order();
    test_session();
}
