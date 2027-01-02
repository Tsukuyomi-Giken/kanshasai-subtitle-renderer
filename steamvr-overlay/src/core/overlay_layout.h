// 页面和面板的大小、位置。
#pragma once

#include <array>

#include "input_mapper.h"

namespace ksub {

struct PageLayout {
    int css_width = 0;
    int css_height = 0;
    double scale = 1.0;
    float width_in_meters = 0.0F;

    SurfaceSize surface() const;  // CSS 尺寸乘以倍数并取整
};

PageLayout console_layout();

// 头显里的字幕页面。1280x720 是 ASS 特效排版时用的尺寸，再放大到 1920x1080 绘制，文字更清楚。
PageLayout subtitle_layout();

// 面板相对头显的位置，行优先的 3x4 矩阵：在前方 distance 米、比视线低 drop 米处，并倾斜到正对眼睛。
std::array<std::array<float, 4>, 3> headset_transform(float distance, float drop);

}  // namespace ksub
