// 只负责报告失败的检查，不需要测试框架。
#pragma once

#include <iostream>

namespace ksub_test {

inline int failures = 0;

inline void check(bool passed, const char* expression, const char* file, int line) {
    if (!passed) {
        ++failures;
        std::cerr << file << ":" << line << ": failed: " << expression << "\n";
    }
}

}  // namespace ksub_test

// 使用可变参数，表达式的花括号里有逗号时也不用再加括号。
#define CHECK(...) ::ksub_test::check(static_cast<bool>(__VA_ARGS__), #__VA_ARGS__, __FILE__, __LINE__)
