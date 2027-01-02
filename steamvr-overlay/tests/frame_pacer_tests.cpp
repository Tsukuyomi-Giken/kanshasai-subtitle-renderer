#include "../src/core/frame_pacer.h"

#include "check.h"

using std::chrono::milliseconds;

void test_frame_pacer() {
    const ksub::SteadyClock::time_point start{};
    ksub::FramePacer pacer(true);

    // 看不见时，不管页面有没有变化都不提交。
    CHECK(!pacer.visible());
    CHECK(!pacer.take_submission(start));
    pacer.frame_arrived();
    CHECK(!pacer.take_submission(start));

    // 看得见时先提交一张，之后只提交新画面，每个间隔最多一张。
    pacer.set_visible(true);
    CHECK(pacer.visible());
    CHECK(pacer.take_submission(start));
    CHECK(!pacer.take_submission(start + milliseconds(100)));
    pacer.frame_arrived();
    CHECK(pacer.take_submission(start + milliseconds(100)));
    pacer.frame_arrived();
    CHECK(!pacer.take_submission(start + milliseconds(115)));
    CHECK(pacer.take_submission(start + milliseconds(116)));
    pacer.set_visible(true);
    CHECK(!pacer.take_submission(start + milliseconds(200)));

    // 再次显示时，没有新画面也提交一次。
    pacer.set_visible(false);
    CHECK(!pacer.take_submission(start + milliseconds(300)));
    pacer.set_visible(true);
    CHECK(pacer.take_submission(start + milliseconds(300)));

    CHECK(pacer.poll_interval() == milliseconds(8));
    pacer.set_visible(false);
    CHECK(pacer.poll_interval() == milliseconds(100));

    // 不接受输入的面板，只在有画面等着提交时才用短间隔。
    ksub::FramePacer still(false);
    still.set_visible(true);
    CHECK(still.poll_interval() == milliseconds(8));
    CHECK(still.take_submission(start));
    CHECK(still.poll_interval() == milliseconds(100));
    still.frame_arrived();
    CHECK(!still.take_submission(start + milliseconds(10)));
    CHECK(still.poll_interval() == milliseconds(8));
    CHECK(still.take_submission(start + milliseconds(18)));
    CHECK(still.poll_interval() == milliseconds(100));
    still.frame_arrived();
    still.set_visible(false);
    CHECK(still.poll_interval() == milliseconds(100));
}
