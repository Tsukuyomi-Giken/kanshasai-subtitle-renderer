#include "../src/core/input_mapper.h"

#include <limits>

#include "check.h"

namespace {

using ksub::InputMapper;
using ksub::PointerButton;
using ksub::PointerEvent;
using ksub::PointerKind;
using Events = std::vector<PointerEvent>;

constexpr float not_a_number = std::numeric_limits<float>::quiet_NaN();
constexpr float infinite = std::numeric_limits<float>::infinity();

PointerEvent at(PointerKind kind, int x, int y, PointerButton button = PointerButton::none) {
    PointerEvent event;
    event.kind = kind;
    event.button = button;
    event.x = x;
    event.y = y;
    return event;
}

PointerEvent holding_left(PointerEvent event) {
    event.left_held = true;
    return event;
}

PointerEvent wheel(PointerKind kind, int delta, int x, int y) {
    PointerEvent event = at(kind, x, y);
    event.wheel_delta = delta;
    return event;
}

void test_move() {
    InputMapper mapper({960, 1640});
    CHECK(mapper.move(0.0F, 0.0F) == Events{at(PointerKind::move, 0, 1639)});
    CHECK(mapper.move(0.0F, 1640.0F) == Events{at(PointerKind::move, 0, 0)});
    CHECK(mapper.move(10.6F, 1639.5F) == Events{at(PointerKind::move, 10, 0)});
    CHECK(mapper.move(100.0F, 1540.0F) == Events{at(PointerKind::move, 100, 100)});
    // 还是同一个像素。
    CHECK(mapper.move(100.9F, 1540.0F).empty());
    CHECK(mapper.move(-5.0F, 5000.0F) == Events{at(PointerKind::move, 0, 0)});
    CHECK(mapper.move(5000.0F, -5.0F) == Events{at(PointerKind::move, 959, 1639)});
    CHECK(mapper.move(1e30F, -1e30F).empty());
}

void test_unusable_positions() {
    InputMapper mapper({100, 100});
    CHECK(mapper.move(not_a_number, 5.0F).empty());
    // 不知道位置时按下，可能点到任何东西。
    CHECK(mapper.button(PointerButton::left, true, not_a_number, not_a_number).empty());
    CHECK(mapper.leave().empty());

    mapper.move(10.0F, 90.0F);
    CHECK(mapper.move(5.0F, infinite).empty());
    CHECK(mapper.move(-infinite, 5.0F).empty());
    mapper.button(PointerButton::left, true, 10.0F, 90.0F);
    CHECK(mapper.button(PointerButton::left, false, not_a_number, infinite) ==
          Events{at(PointerKind::button_up, 10, 10, PointerButton::left)});
}

void test_buttons() {
    InputMapper mapper({100, 100});
    // 页面先收到移动，再收到按下。
    CHECK(mapper.button(PointerButton::left, true, 10.0F, 90.0F) ==
          Events{at(PointerKind::move, 10, 10),
                 holding_left(at(PointerKind::button_down, 10, 10, PointerButton::left))});
    CHECK(mapper.move(10.0F, 90.0F).empty());
    CHECK(mapper.button(PointerButton::left, true, 10.0F, 90.0F).empty());
    CHECK(mapper.move(20.0F, 90.0F) == Events{holding_left(at(PointerKind::move, 20, 10))});

    PointerEvent both = holding_left(at(PointerKind::button_down, 20, 10, PointerButton::right));
    both.right_held = true;
    CHECK(mapper.button(PointerButton::right, true, 20.0F, 90.0F) == Events{both});
    CHECK(mapper.button(PointerButton::right, false, 20.0F, 90.0F) ==
          Events{holding_left(at(PointerKind::button_up, 20, 10, PointerButton::right))});

    // 在面板外松开。
    CHECK(mapper.button(PointerButton::left, false, 500.0F, -30.0F) ==
          Events{holding_left(at(PointerKind::move, 99, 99)),
                 at(PointerKind::button_up, 99, 99, PointerButton::left)});
    CHECK(mapper.button(PointerButton::left, false, 500.0F, -30.0F).empty());
    CHECK(mapper.button(PointerButton::none, true, 1.0F, 1.0F).empty());
}

void test_leave() {
    InputMapper mapper({100, 100});
    CHECK(mapper.leave().empty());
    mapper.button(PointerButton::left, true, 10.0F, 90.0F);
    mapper.button(PointerButton::middle, true, 10.0F, 90.0F);
    PointerEvent left_up = at(PointerKind::button_up, 10, 10, PointerButton::left);
    left_up.middle_held = true;
    CHECK(mapper.leave() == Events{left_up, at(PointerKind::button_up, 10, 10, PointerButton::middle),
                                   at(PointerKind::leave, 10, 10)});
    CHECK(mapper.leave().empty());
    // 迟到的松开不能让指针重新出现。
    CHECK(mapper.button(PointerButton::left, false, 10.0F, 90.0F).empty());
    CHECK(mapper.scroll(0.0F, 1.0F).empty());
    CHECK(mapper.move(10.0F, 90.0F) == Events{at(PointerKind::move, 10, 10)});
}

void test_scroll() {
    InputMapper mapper({100, 100});
    CHECK(mapper.scroll(0.0F, 1.0F).empty());
    mapper.move(10.0F, 90.0F);
    CHECK(mapper.scroll(0.0F, 1.0F) == Events{wheel(PointerKind::wheel, 120, 10, 10)});
    CHECK(mapper.scroll(0.5F, -0.25F) == Events{wheel(PointerKind::wheel, -30, 10, 10),
                                                wheel(PointerKind::horizontal_wheel, 60, 10, 10)});
    CHECK(mapper.scroll(0.0F, 0.0F).empty());

    // 不足一个单位的滚动会累加起来。
    int total = 0;
    for (int step = 0; step < 1024; ++step) {
        for (const PointerEvent& event : mapper.scroll(0.0F, 1.0F / 1024.0F)) {
            CHECK(event.kind == PointerKind::wheel);
            total += event.wheel_delta;
        }
    }
    CHECK(total == 120);

    CHECK(mapper.scroll(not_a_number, infinite).empty());
    CHECK(mapper.scroll(0.0F, 1e30F) == Events{wheel(PointerKind::wheel, 12000, 10, 10)});
    CHECK(mapper.scroll(0.0F, 0.0F).empty());

    // 离开面板后，剩下的小数不保留。
    mapper.scroll(0.75F / 120.0F, 0.75F / 120.0F);
    mapper.leave();
    mapper.move(10.0F, 90.0F);
    CHECK(mapper.scroll(0.75F / 120.0F, 0.75F / 120.0F).empty());
}

}  // namespace

void test_input_mapper() {
    test_move();
    test_unusable_positions();
    test_buttons();
    test_leave();
    test_scroll();
}
