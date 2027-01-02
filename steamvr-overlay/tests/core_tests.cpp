// 运行 src/core 的全部测试。有检查失败时，退出代码是 1。
#include <iostream>

#include "check.h"

void test_options();
void test_input_mapper();
void test_frame_pacer();
void test_page_messages();
void test_retry_delay();
void test_status_report();
void test_overlay_layout();
void test_desktop_overlay();

int main() {
    test_options();
    test_input_mapper();
    test_frame_pacer();
    test_page_messages();
    test_retry_delay();
    test_status_report();
    test_overlay_layout();
    test_desktop_overlay();
    if (ksub_test::failures != 0) {
        std::cerr << ksub_test::failures << " checks failed\n";
        return 1;
    }
    std::cout << "All checks passed\n";
    return 0;
}
