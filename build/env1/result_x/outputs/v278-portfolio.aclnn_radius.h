
/*
 * calution: this file was generated automaticlly donot change it.
*/

#ifndef ACLNN_RADIUS_H_
#define ACLNN_RADIUS_H_

#include "aclnn/acl_meta.h"

#ifdef __cplusplus
extern "C" {
#endif

/* funtion: aclnnRadiusGetWorkspaceSize
 * parameters :
 * x : required
 * y : required
 * ptrX : required
 * ptrY : required
 * r : optional
 * maxNumNeighbors : optional
 * ignoreSameIndex : optional
 * out : required
 * workspaceSize : size of workspace(output).
 * executor : executor context(output).
 */
__attribute__((visibility("default")))
aclnnStatus aclnnRadiusGetWorkspaceSize(
    const aclTensor *x,
    const aclTensor *y,
    const aclTensor *ptrX,
    const aclTensor *ptrY,
    double r,
    int64_t maxNumNeighbors,
    bool ignoreSameIndex,
    const aclTensor *out,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);

/* funtion: aclnnRadius
 * parameters :
 * workspace : workspace memory addr(input).
 * workspaceSize : size of workspace(input).
 * executor : executor context(input).
 * stream : acl stream.
 */
__attribute__((visibility("default")))
aclnnStatus aclnnRadius(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);

#ifdef __cplusplus
}
#endif

#endif
