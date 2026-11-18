#pragma once

#include <cstdint>

constexpr uint32_t RadiusCacheLineBytes = 64;
constexpr uint32_t RadiusSlotsPerCacheLine = RadiusCacheLineBytes / sizeof(int64_t);
constexpr uint32_t RadiusSlotsPerSplitBlock = 64;
constexpr uint32_t RadiusQueriesPerSplitBlock = 4;

struct RadiusTilingData {
    uint32_t referenceCount;
    uint32_t queryCount;
    uint32_t dimension;
    uint32_t neighbors;
    uint32_t referenceBatches;
    uint32_t queryBatches;
    uint32_t excludeDiagonal;
    uint32_t queriesPerGroup;
    float radius;
};
