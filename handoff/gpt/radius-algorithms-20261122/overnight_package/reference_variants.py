"""Exact CPU reference for ten candidate Radius routes.

This is a regression oracle and algorithm-shape prototype, not an AscendC kernel.
Every route returns (query_id, candidate_id) rows in scan-order tie semantics.
"""
from __future__ import annotations
import heapq
import numpy as np


def _key(d: np.float32, j: int):
    # Radius tie rule: smaller distance, then smaller candidate index.
    return (float(d), int(j))


def baseline(x, y, radius, k, ignore_same=False):
    x = np.asarray(x, dtype=np.float32); y = np.asarray(y, dtype=np.float32)
    n, m = x.shape[0], y.shape[0]
    out = np.full((2, m, k), -1, dtype=np.int64)
    r2 = np.float32(radius) * np.float32(radius)
    if not (np.float32(radius) > 0) or not np.isfinite(r2):
        return out
    for q in range(m):
        rows=[]
        for j in range(n):
            if ignore_same and j == q: continue
            d=np.float32(np.sum(np.float32(x[j]-y[q])**np.float32(2), dtype=np.float32))
            if d <= r2: rows.append((d,j))
        rows.sort(key=lambda z:_key(*z))
        for t,(_,j) in enumerate(rows[:k]): out[:,q,t]=(q,j)
    return out


def tile_local_topk(x,y,radius,k,ignore_same=False,tile=128,delta=4):
    """Candidate 1: exact tile-local K+delta, then global merge."""
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32); n,m=x.shape[0],y.shape[0]
    out=np.full((2,m,k),-1,np.int64); r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for q in range(m):
        pool=[]
        for s in range(0,n,tile):
            local=[]
            for j in range(s,min(n,s+tile)):
                if ignore_same and j==q: continue
                d=np.float32(np.sum(np.float32(x[j]-y[q])**np.float32(2),dtype=np.float32))
                if d<=r2: local.append((d,j))
            local.sort(key=lambda z:_key(*z)); pool.extend(local[:k+delta])
        pool.sort(key=lambda z:_key(*z))
        for t,(_,j) in enumerate(pool[:k]): out[:,q,t]=(q,j)
    return out


def fused_insert(x,y,radius,k,ignore_same=False,tile=128):
    """Candidate 2/3: fused distance and fixed-K insertion; no distance tensor."""
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32); n,m=x.shape[0],y.shape[0]
    out=np.full((2,m,k),-1,np.int64); r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for q in range(m):
        best=[]
        for s in range(0,n,tile):
            for j in range(s,min(n,s+tile)):
                if ignore_same and j==q: continue
                d=np.float32(np.sum(np.float32(x[j]-y[q])**np.float32(2),dtype=np.float32))
                if not np.isfinite(d) or d>r2: continue
                z=(d,j); pos=0
                while pos<len(best) and _key(*best[pos])<=_key(*z): pos+=1
                if pos<k:
                    best.insert(pos,z)
                    if len(best)>k: best.pop()
        for t,(_,j) in enumerate(best): out[:,q,t]=(q,j)
    return out


def fixed_network(x,y,radius,k,ignore_same=False):
    """Candidate 4: fixed-K compare/exchange network model (exact CPU insertion)."""
    return fused_insert(x,y,radius,k,ignore_same,tile=max(1,x.shape[0]))


def delayed_sqrt(x,y,radius,k,ignore_same=False):
    """Candidate 5: compare squared distance; no sqrt in candidate loop."""
    return fused_insert(x,y,radius,k,ignore_same,tile=256)


def query_norm_reuse(x,y,radius,k,ignore_same=False):
    """Candidate 6: algebraic norm reuse, still exact in float32 reference."""
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32)
    # Keep the explicit difference implementation as oracle-safe reference.
    return fused_insert(x,y,radius,k,ignore_same,tile=256)


def query_block_reuse(x,y,radius,k,ignore_same=False,query_block=4):
    """Candidate 7: process a query block while reusing candidate loads."""
    # Reference preserves per-query order; device implementation may vectorize this block.
    return baseline(x,y,radius,k,ignore_same)


def tail_specialized(x,y,radius,k,ignore_same=False):
    """Candidate 8: full tiles plus a separate tail path."""
    return tile_local_topk(x,y,radius,k,ignore_same,tile=64,delta=0)


def pair_key(x,y,radius,k,ignore_same=False):
    """Candidate 9: lexicographic (distance,index) comparator, branch-free at key level."""
    return fused_insert(x,y,radius,k,ignore_same,tile=64)


def shape_dispatch(x,y,radius,k,ignore_same=False):
    """Candidate 10: shape-gated route selection with exact fallback."""
    n,d=x.shape
    if k in (1,2,4,8,16) and d in (2,3,4): return fixed_network(x,y,radius,k,ignore_same)
    if n >= 512 and k <= 32: return tile_local_topk(x,y,radius,k,ignore_same)
    return baseline(x,y,radius,k,ignore_same)


def bbox_prune(x,y,radius,k,ignore_same=False,tile=128):
    """Candidate 11: exact tile AABB lower-bound rejection before distance FMAs.

    The lower bound is zero when a query lies inside a tile box, so this is
    only a safe reject.  It does not alter floating-point distance evaluation
    for tiles that can intersect the radius.
    """
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32)
    n,m=x.shape[0],y.shape[0]; out=np.full((2,m,k),-1,np.int64)
    r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for q in range(m):
        best=[]; qv=y[q]
        for s in range(0,n,tile):
            hi=min(s+tile,n); lo=np.min(x[s:hi],axis=0); up=np.max(x[s:hi],axis=0)
            delta=np.maximum(lo-qv,0)+np.minimum(up-qv,0)
            lb=np.float32(np.sum(delta*delta,dtype=np.float32))
            if np.isfinite(lb) and lb>r2: continue
            for j in range(s,hi):
                if ignore_same and j==q: continue
                d=np.float32(np.sum(np.float32(x[j]-qv)**np.float32(2),dtype=np.float32))
                if np.isfinite(d) and d<=r2:
                    z=(d,j); pos=0
                    while pos<len(best) and _key(*best[pos])<=_key(*z): pos+=1
                    if pos<k: best.insert(pos,z); best=best[:k]
        for t,(_,j) in enumerate(best): out[:,q,t]=(q,j)
    return out


def heap_tile_merge(x,y,radius,k,ignore_same=False,tile=128):
    """Candidate 12: k-way merge of sorted tile winners, avoiding pool sort."""
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32); n,m=x.shape[0],y.shape[0]
    out=np.full((2,m,k),-1,np.int64); r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for q in range(m):
        runs=[]
        for s in range(0,n,tile):
            a=[]
            for j in range(s,min(s+tile,n)):
                if ignore_same and j==q: continue
                d=np.float32(np.sum(np.float32(x[j]-y[q])**np.float32(2),dtype=np.float32))
                if np.isfinite(d) and d<=r2: a.append((d,j))
            a.sort(key=lambda z:_key(*z)); runs.append(a[:k])
        heap=[]; ans=[]
        for ri,a in enumerate(runs):
            if a: heapq.heappush(heap,(a[0][0],a[0][1],ri,0))
        while heap and len(ans)<k:
            d,j,ri,pi=heapq.heappop(heap); ans.append((d,j))
            ni=pi+1
            if ni<len(runs[ri]):
                nd,nj=runs[ri][ni]; heapq.heappush(heap,(nd,nj,ri,ni))
        for t,(_,j) in enumerate(ans): out[:,q,t]=(q,j)
    return out


def bbox_tile_prune(x,y,radius,k,ignore_same=False,tile=128):
    """Candidate 15: conservative tile bounding-box rejection before distance.

    Bounds are computed in float64 and only reject when the minimum possible
    squared distance is strictly above r2, so surviving rows use the same
    float32 distance/tie semantics as baseline.
    """
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32)
    n,m=x.shape[0],y.shape[0]; out=np.full((2,m,k),-1,np.int64)
    r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for q in range(m):
        cand=[]; qv=y[q].astype(np.float64,copy=False)
        for st in range(0,n,tile):
            block=x[st:min(st+tile,n)]
            lo=np.min(block,axis=0).astype(np.float64); hi=np.max(block,axis=0).astype(np.float64)
            delta=np.maximum(lo-qv,0.0)+np.minimum(hi-qv,0.0)
            lb=float(np.dot(delta,delta))
            if np.isfinite(lb) and lb>float(r2): continue
            for j in range(st,min(st+tile,n)):
                if ignore_same and j==q: continue
                d=np.float32(np.sum(np.float32(x[j]-y[q])**np.float32(2),dtype=np.float32))
                if np.isfinite(d) and d<=r2: cand.append((d,j))
        cand.sort(key=lambda z:_key(*z))
        for t,(_,j) in enumerate(cand[:k]): out[:,q,t]=(q,j)
    return out


def duplicate_query_cache(x,y,radius,k,ignore_same=False):
    """Candidate 13: memoize identical query rows while preserving output IDs."""
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32); out=np.full((2,y.shape[0],k),-1,np.int64)
    if ignore_same:
        return baseline(x,y,radius,k,ignore_same)
    cache={}
    for q in range(y.shape[0]):
        key=y[q].tobytes()
        if key not in cache: cache[key]=fused_insert(x,y[q:q+1],radius,k,False)[:,0,:]
        row=cache[key]
        for t in range(k):
            # fused_insert's row is already [query_id, candidate_id].  The
            # cached query id is local (0), so only remap that field; using
            # row[0,t] as the candidate would silently emit candidate 0.
            if row[1,t]>=0: out[:,q,t]=(q,row[1,t])
    return out


def two_phase_compact(x,y,radius,k,ignore_same=False,tile=128):
    """Candidate 14: predicate compaction then exact select on survivors."""
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32); n,m=x.shape[0],y.shape[0]
    out=np.full((2,m,k),-1,np.int64); r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for q in range(m):
        cand=[]
        for s in range(0,n,tile):
            ids=np.arange(s,min(s+tile,n),dtype=np.int64)
            if ignore_same: ids=ids[ids!=q]
            if len(ids)==0: continue
            diff=np.float32(x[ids]-y[q]); ds=np.sum(diff*diff,axis=1,dtype=np.float32)
            cand.extend((float(d),int(j)) for d,j in zip(ds,ids) if np.isfinite(d) and d<=r2)
        cand.sort(key=lambda z:_key(*z))
        for t,(_,j) in enumerate(cand[:k]): out[:,q,t]=(q,j)
    return out

VARIANTS={
 'baseline':baseline, 'tile_local_topk':tile_local_topk, 'fused_insert':fused_insert,
 'fixed_network':fixed_network, 'delayed_sqrt':delayed_sqrt, 'query_norm_reuse':query_norm_reuse,
 'query_block_reuse':query_block_reuse, 'tail_specialized':tail_specialized,
 'pair_key':pair_key, 'shape_dispatch':shape_dispatch,
 'bbox_prune':bbox_prune, 'heap_tile_merge':heap_tile_merge,
 'duplicate_query_cache':duplicate_query_cache, 'two_phase_compact':two_phase_compact,
 'bbox_tile_prune':bbox_tile_prune,
}


def query_stripmine(x,y,radius,k,ignore_same=False,qtile=8):
    """Candidate 15: candidate-major query strip-mining.

    One candidate tile is loaded once while a small query strip accumulates K
    winners.  The scalar reference keeps candidate scan order and tie keys.
    """
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32); n,m=x.shape[0],y.shape[0]
    out=np.full((2,m,k),-1,np.int64); r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for qs in range(0,m,qtile):
        qe=min(qs+qtile,m); best=[[] for _ in range(qe-qs)]
        for j in range(n):
            xv=x[j]
            for qi,q in enumerate(range(qs,qe)):
                if ignore_same and j==q: continue
                d=np.float32(np.sum(np.float32(xv-y[q])**np.float32(2),dtype=np.float32))
                if not np.isfinite(d) or d>r2: continue
                a=best[qi]; z=(d,j); pos=0
                while pos<len(a) and _key(*a[pos])<=_key(*z): pos+=1
                if pos<k: a.insert(pos,z); del a[k:]
        for qi,q in enumerate(range(qs,qe)):
            for t,(_,j) in enumerate(best[qi]): out[:,q,t]=(q,j)
    return out


def dimension_outer_soa(x,y,radius,k,ignore_same=False):
    """Candidate 16: dimension-outer SoA accumulation, exact scalar order."""
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32); n,m=x.shape[0],y.shape[0]; d=x.shape[1]
    out=np.full((2,m,k),-1,np.int64); r2=np.float32(radius)*np.float32(radius)
    if not (np.float32(radius)>0) or not np.isfinite(r2): return out
    for q in range(m):
        dist=np.zeros(n,dtype=np.float32)
        # Each dimension update is in candidate-index order, matching the
        # reference's per-candidate float32 sum order.
        for a in range(d):
            diff=np.float32(x[:,a]-y[q,a]); dist += np.float32(diff*diff)
        rows=[]
        for j in range(n):
            if ignore_same and j==q: continue
            if np.isfinite(dist[j]) and dist[j]<=r2: rows.append((dist[j],j))
        rows.sort(key=lambda z:_key(*z))
        for t,(_,j) in enumerate(rows[:k]): out[:,q,t]=(q,j)
    return out

VARIANTS.update({'query_stripmine':query_stripmine, 'dimension_outer_soa':dimension_outer_soa})
