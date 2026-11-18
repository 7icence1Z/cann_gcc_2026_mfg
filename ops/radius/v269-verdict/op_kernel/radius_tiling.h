#pragma once

#include <cstdint>

constexpr int64_t RadiusSplitSlotsPerBlock = 64;
constexpr int64_t RadiusSplitQueriesPerBlock = 4;

struct RadiusTilingData {
    float radius;
    uint32_t xPoints;
    uint32_t yPoints;
    uint32_t xBatches;
    uint32_t yBatches;
    uint32_t limit;
    uint32_t pointMode; // Dimension in bits 31:1, ignore_same_index in bit 0.
    uint32_t queryTile;
};
