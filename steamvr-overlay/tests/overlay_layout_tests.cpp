#include "../src/core/overlay_layout.h"

#include <cmath>
#include <cstddef>

#include "check.h"

namespace {

using ksub::headset_transform;
using ksub::PageLayout;
using ksub::SurfaceSize;

bool close(float left, float right) {
    return std::abs(left - right) < 1e-5F;
}

void test_sizes() {
    CHECK(ksub::console_layout().surface() == SurfaceSize{960, 1640});
    CHECK(ksub::console_layout().width_in_meters > 0.0F);
    CHECK(ksub::subtitle_layout().surface() == SurfaceSize{1920, 1080});
    CHECK(ksub::subtitle_layout().width_in_meters > 0.0F);

    CHECK(PageLayout{3, 5, 1.5, 1.0F}.surface() == SurfaceSize{5, 8});
}

void test_transform() {
    const auto ahead = headset_transform(2.0F, 0.0F);
    for (std::size_t row = 0; row < 3; ++row) {
        for (std::size_t column = 0; column < 3; ++column) {
            CHECK(close(ahead[row][column], row == column ? 1.0F : 0.0F));
        }
    }
    CHECK(close(ahead[0][3], 0.0F) && close(ahead[1][3], 0.0F) && close(ahead[2][3], -2.0F));

    const auto lower = headset_transform(4.0F, 3.0F);
    CHECK(close(lower[1][3], -3.0F) && close(lower[2][3], -4.0F));
    // z 轴（第三列）从面板指向五米外的眼睛。
    for (std::size_t row = 0; row < 3; ++row) {
        CHECK(close(lower[row][3] + 5.0F * lower[row][2], 0.0F));
    }
    // y 轴仍然向上，各轴互相垂直，画面没有左右颠倒。
    CHECK(lower[1][1] > 0.0F);
    CHECK(close(lower[1][1] * lower[1][2] + lower[2][1] * lower[2][2], 0.0F));
    CHECK(close(lower[1][1] * lower[2][2] - lower[1][2] * lower[2][1], 1.0F));
}

}  // namespace

void test_overlay_layout() {
    test_sizes();
    test_transform();
}
