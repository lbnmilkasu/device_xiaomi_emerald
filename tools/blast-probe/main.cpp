#include <gui/BLASTBufferQueue.h>
#include <binder/ProcessState.h>
#include <cstdio>
int main() {
    android::ProcessState::self()->startThreadPool();
    std::fprintf(stderr, "Creating BLASTBufferQueue...\n");
    auto queue = android::sp<android::BLASTBufferQueue>::make("emerald-deadlock-probe", false);
    std::fprintf(stderr, "BLASTBufferQueue initialized successfully.\n");
    return 0;
}
