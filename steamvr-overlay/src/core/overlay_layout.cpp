#include "overlay_layout.h"

#include <cmath>

namespace ksub {

SurfaceSize PageLayout::surface() const {
    const auto scaled = [this](int length) { return static_cast<int>(std::lround(length * scale)); };
    return {scaled(css_width), scaled(css_height)};
}

PageLayout console_layout() {
    return {480, 820, 2.0, 0.9F};
}

PageLayout subtitle_layout() {
    return {1280, 720, 1.5, 2.0F};
}

std::array<std::array<float, 4>, 3> headset_transform(float distance, float drop) {
    // OpenVR 的坐标轴：+x 向右，+y 向上，-z 向前。面板的正面朝 +z，所以它的 z 轴要从面板指向眼睛。
    const float length = std::hypot(distance, drop);
    const float cosine = distance / length;
    const float sine = drop / length;
    return {{
        {1.0F, 0.0F, 0.0F, 0.0F},
        {0.0F, cosine, sine, -drop},
        {0.0F, -sine, cosine, -distance},
    }};
}

}  // namespace ksub
