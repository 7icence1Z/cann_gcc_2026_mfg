/*
 * v570-scratch-grid — tiling-key template declaration.
 *
 * ONE compiled instance on purpose.
 *   - v385-onekey (AGENTS.md, 8/8 Pass) proved the instance count is not the
 *     launch-cost driver, and that a single-value UINT DECL/SEL is legal.
 *   - build/research/specialize/REPORT.md forbids new TilingKeys for per-case
 *     tuning and asks for a run-time `if` instead.
 * The 8 specialisation paths therefore live in `RadiusTilingData::path` and are
 * dispatched at kernel entry to the four <D,dtype> engine bodies (NOTES §3).
 */
#ifndef RADIUS_TILING_KEY_H
#define RADIUS_TILING_KEY_H

#include "ascendc/host_api/tiling/template_argument.h"

#define RADIUS_TPL_SCH_MODE_0 0

ASCENDC_TPL_ARGS_DECL(
    Radius,
    ASCENDC_TPL_UINT_DECL(schMode, 4, ASCENDC_TPL_UI_LIST, RADIUS_TPL_SCH_MODE_0));

ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(
    ASCENDC_TPL_UINT_SEL(schMode, ASCENDC_TPL_UI_LIST, RADIUS_TPL_SCH_MODE_0)));

#endif
