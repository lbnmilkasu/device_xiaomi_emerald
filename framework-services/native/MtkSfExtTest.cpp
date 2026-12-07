// SPDX-License-Identifier: Apache-2.0
#include "MtkSfExt.h"

#include <binder/Parcel.h>
#include <gtest/gtest.h>
#include <unistd.h>

namespace android::emerald {
namespace {
constexpr char kDescriptor[] = "vendor.mediatek.framework.mtksf_ext.IMtkSF_ext";

class MtkSfExtTest : public testing::Test {
protected:
    void SetUp() override {
        if (getuid() != 0 && getuid() != 1000 && getuid() != 1003) {
            GTEST_SKIP() << "Run on a userdebug device after adb root (endpoint checks caller UID)";
        }
        endpoint = createMtkSfExt([this] { ++refreshes; });
        reset();
        refreshes = 0;
    }
    void TearDown() override { if (endpoint != nullptr) reset(); }
    void reset() {
        Parcel data, reply;
        data.writeInterfaceToken(String16(kDescriptor));
        data.writeInt64(0); data.writeInt64(0); data.writeInt64(0);
        EXPECT_EQ(OK, endpoint->transact(2, data, &reply));
    }
    sp<IBinder> endpoint;
    int refreshes = 0;
};

TEST_F(MtkSfExtTest, MetadataMatchesStockV7) {
    Parcel version, versionReply, hash, hashReply;
    version.writeInterfaceToken(String16(kDescriptor));
    ASSERT_EQ(OK, endpoint->transact(0x00ffffff, version, &versionReply));
    ASSERT_EQ(0, versionReply.readExceptionCode());
    EXPECT_EQ(7, versionReply.readInt32());
    hash.writeInterfaceToken(String16(kDescriptor));
    ASSERT_EQ(OK, endpoint->transact(0x00fffffe, hash, &hashReply));
    ASSERT_EQ(0, hashReply.readExceptionCode());
    EXPECT_EQ(String16("9d7ef11071cddf9ef54ea4e87c81326d15414593"), hashReply.readString16());
}

TEST_F(MtkSfExtTest, DurationChangesConfigurationAndClearRestoresBaseline) {
    Parcel data, reply;
    data.writeInterfaceToken(String16(kDescriptor));
    data.writeInt64(8000000); data.writeInt64(6000000); data.writeInt64(120);
    ASSERT_EQ(OK, endpoint->transact(2, data, &reply));
    ASSERT_EQ(0, reply.readExceptionCode());
    EXPECT_TRUE(reply.readBool());
    EXPECT_EQ(1, refreshes);
    scheduler::VsyncConfigSet baseline{};
    baseline.hwcMinWorkDuration = std::chrono::nanoseconds(100);
    const auto changed = applyDurationOverrides(baseline, 8333333);
    EXPECT_EQ(8000000, changed.late.appWorkDuration.count());
    EXPECT_EQ(6000000, changed.late.sfWorkDuration.count());
    EXPECT_EQ(2333333, changed.late.sfOffset);
    EXPECT_EQ(2666666, changed.late.appOffset);
    EXPECT_EQ(baseline.hwcMinWorkDuration, changed.hwcMinWorkDuration);
    EXPECT_EQ(baseline, applyDurationOverrides(baseline, 16666667));
    reset();
    EXPECT_EQ(baseline, applyDurationOverrides(baseline, 8333333));
}

TEST_F(MtkSfExtTest, InvalidAndTrailingInputsDoNotMutateState) {
    Parcel bad, badReply;
    bad.writeInterfaceToken(String16(kDescriptor));
    bad.writeInt64(-1); bad.writeInt64(100); bad.writeInt64(120);
    ASSERT_EQ(OK, endpoint->transact(2, bad, &badReply));
    ASSERT_EQ(0, badReply.readExceptionCode());
    EXPECT_FALSE(badReply.readBool());
    EXPECT_EQ(0, refreshes);
    Parcel trailing, trailingReply;
    trailing.writeInterfaceToken(String16(kDescriptor));
    trailing.writeInt64(100); trailing.writeInt64(100); trailing.writeInt64(120);
    trailing.writeInt32(42);
    EXPECT_EQ(BAD_VALUE, endpoint->transact(2, trailing, &trailingReply));
    EXPECT_EQ(0, refreshes);
}

TEST_F(MtkSfExtTest, StockUnsupportedFeaturesDoNotClaimSuccess) {
    Parcel pelt, peltReply, count, countReply;
    pelt.writeInterfaceToken(String16(kDescriptor)); pelt.writeInt64(1);
    ASSERT_EQ(OK, endpoint->transact(3, pelt, &peltReply));
    ASSERT_EQ(0, peltReply.readExceptionCode());
    EXPECT_FALSE(peltReply.readBool());
    count.writeInterfaceToken(String16(kDescriptor));
    ASSERT_EQ(OK, endpoint->transact(4, count, &countReply));
    ASSERT_EQ(0, countReply.readExceptionCode());
    EXPECT_EQ(0, countReply.readInt64());
    for (uint32_t code : {1u, 5u, 6u, 7u, 8u}) {
        Parcel data, reply;
        data.writeInterfaceToken(String16(kDescriptor));
        if (code == 1 || code == 5) {
            data.writeInt64(100); data.writeInt64(200);
        } else {
            data.writeInt32(1);
            if (code != 7) data.writeInt32(100);
        }
        ASSERT_EQ(OK, endpoint->transact(code, data, &reply));
        ASSERT_EQ(0, reply.readExceptionCode());
        EXPECT_FALSE(reply.readBool());
    }
    EXPECT_EQ(0, refreshes);
}
} // namespace
} // namespace android::emerald
